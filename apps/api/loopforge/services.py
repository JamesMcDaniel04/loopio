import csv
import hashlib
import io
import json
import math
import re
from datetime import datetime, timezone

from openai import OpenAI
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from .config import get_settings
from .models import (
    Correction,
    CorrectionStatus,
    DatasetExample,
    DatasetStatus,
    EvalBucket,
    EvalResult,
    EvalRun,
    JobStatus,
    ProviderCredential,
    Recommendation,
    Trace,
    TrainingDataset,
    TrainingJob,
)
from .providers import examples_to_jsonl, get_provider
from .schemas import EvalCreate, ImportRow
from .security import decrypt_secret, sanitize_provider_error

ALLOWED_TAGS = {
    "wrong_facts",
    "bad_tone",
    "hallucination",
    "missing_step",
    "formatting",
    "refusal",
    "incomplete",
}


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def validate_provider_credential(provider: str, api_key: str) -> None:
    if provider == "together":
        get_provider(provider, api_key).validate_credential()
        return
    if provider == "openai":
        OpenAI(api_key=api_key).models.list()
        return
    raise ValueError(f"Unsupported credential provider: {provider}")


def normalized(value: str) -> str:
    return re.sub(r"\s+", " ", value.strip().lower())


def parse_upload(content: bytes, filename: str) -> list[dict]:
    text = content.decode("utf-8-sig")
    if filename.lower().endswith(".jsonl"):
        rows = [json.loads(line) for line in text.splitlines() if line.strip()]
    elif filename.lower().endswith(".csv"):
        rows = list(csv.DictReader(io.StringIO(text)))
    else:
        raise ValueError("Only CSV and JSONL files are supported")
    if not rows:
        raise ValueError("The uploaded file contains no rows")
    return rows


def commit_import(session: Session, rows: list[ImportRow], feedback_source: str) -> int:
    count = 0
    for row in rows:
        if not row.input.strip() or not row.output.strip():
            raise ValueError("Every imported row requires input and output")
        trace = Trace(
            input=row.input.strip(),
            output=row.output.strip(),
            user_feedback=row.feedback.strip(),
            model=row.model.strip() or "unknown",
            feedback_source=feedback_source,
            trace_metadata=row.metadata,
            created_at=row.created_at or utcnow(),
        )
        trace.correction = Correction(status=CorrectionStatus.pending.value, tags=[])
        session.add(trace)
        count += 1
    session.commit()
    return count


def compile_dataset(session: Session) -> TrainingDataset:
    corrections = session.scalars(
        select(Correction)
        .options(selectinload(Correction.trace))
        .where(Correction.status == CorrectionStatus.approved.value)
    ).all()
    if not corrections:
        raise ValueError("Approve at least one correction before compiling")

    seen: set[str] = set()
    valid: list[Correction] = []
    for correction in corrections:
        output = (correction.corrected_output or "").strip()
        input_key = normalized(correction.trace.input)
        if not output:
            raise ValueError("Approved corrections cannot be empty")
        if len(output) < 3:
            raise ValueError("Approved corrections must contain at least 3 characters")
        if input_key in seen:
            raise ValueError(f"Duplicate input found: {correction.trace.input[:80]}")
        seen.add(input_key)
        valid.append(correction)

    hashes = sorted(
        valid, key=lambda c: hashlib.sha256(normalized(c.trace.input).encode()).hexdigest()
    )
    holdout_count = max(1, math.ceil(len(hashes) * 0.2)) if len(hashes) > 1 else 0
    holdout_ids = {item.id for item in hashes[:holdout_count]}
    version = (session.scalar(select(func.max(TrainingDataset.version))) or 0) + 1
    dataset = TrainingDataset(
        version=version,
        example_count=len(valid),
        training_count=len(valid) - holdout_count,
        eval_count=holdout_count,
        status=DatasetStatus.ready.value,
    )
    for correction in valid:
        dataset.examples.append(
            DatasetExample(
                correction=correction,
                split="eval" if correction.id in holdout_ids else "train",
                messages=[
                    {"role": "user", "content": correction.trace.input},
                    {"role": "assistant", "content": correction.corrected_output},
                ],
            )
        )
    session.add(dataset)
    session.commit()
    session.refresh(dataset)
    return dataset


def dataset_jsonl(dataset: TrainingDataset, split: str = "train") -> str:
    return examples_to_jsonl(
        [example.messages for example in dataset.examples if example.split == split]
    )


def credential_key(session: Session, provider: str) -> str:
    credential = session.scalar(
        select(ProviderCredential).where(ProviderCredential.provider == provider)
    )
    if not credential:
        raise ValueError(f"Configure a {provider} credential first")
    credential.last_used_at = utcnow()
    session.commit()
    return decrypt_secret(credential.encrypted_key)


def submit_training_job(session: Session, job_id: str) -> None:
    job = session.scalar(
        select(TrainingJob)
        .options(selectinload(TrainingJob.dataset).selectinload(TrainingDataset.examples))
        .where(TrainingJob.id == job_id)
    )
    if not job:
        return
    try:
        key = "" if job.provider == "mock" else credential_key(session, job.provider)
        provider = get_provider(job.provider, key)
        jsonl = dataset_jsonl(job.dataset)
        file_id = provider.upload_training_file(jsonl)
        external_id = provider.create_job(file_id, job.base_model)
        job.provider_file_id = file_id
        job.provider_job_id = external_id
        job.status = JobStatus.training.value
        job.raw_status = "submitted"
        session.commit()
        if job.provider == "mock":
            poll_training_job(session, job.id)
    except Exception as error:
        job.status = JobStatus.failed.value
        job.sanitized_error = sanitize_provider_error(error)
        session.commit()


def poll_training_job(session: Session, job_id: str) -> None:
    job = session.get(TrainingJob, job_id)
    if not job or not job.provider_job_id or job.status not in {"queued", "training"}:
        return
    try:
        key = "" if job.provider == "mock" else credential_key(session, job.provider)
        state = get_provider(job.provider, key).retrieve_job(job.provider_job_id)
        job.status = state.status
        job.raw_status = state.raw_status
        job.candidate_model_id = state.candidate_model_id
        job.sanitized_error = state.error
        session.commit()
    except Exception as error:
        job.raw_status = "poll_error"
        job.sanitized_error = sanitize_provider_error(error)
        session.commit()


def cosine(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b, strict=False))
    norm_a = math.sqrt(sum(x * x for x in a))
    norm_b = math.sqrt(sum(y * y for y in b))
    return dot / (norm_a * norm_b) if norm_a and norm_b else 0.0


def mock_embedding(text: str) -> list[float]:
    digest = hashlib.sha256(text.encode()).digest()
    return [(byte - 127.5) / 127.5 for byte in digest]


def recommendation(
    count: int, improved: int, regressions: int, config: EvalCreate
) -> tuple[str, str]:
    if count < config.min_examples:
        result = Recommendation.needs_more_data.value
    else:
        improved_rate = improved / count
        regression_rate = regressions / count
        if (
            improved_rate >= config.promote_threshold
            and regression_rate <= config.regress_threshold
        ):
            result = Recommendation.passed_gate.value
        elif (
            improved_rate < config.promote_threshold and regression_rate > config.regress_threshold
        ):
            result = Recommendation.failed_gate.value
        else:
            result = Recommendation.manual_review.value
    reason = (
        f"{improved} of {count} examples are likely improved. "
        f"{regressions} likely regressions ({(regressions / count * 100) if count else 0:.0f}%). "
        f"The gate requires {config.promote_threshold * 100:.0f}% improved, no more than "
        f"{config.regress_threshold * 100:.0f}% regressions, and {config.min_examples} examples."
    )
    return result, reason


def run_eval(session: Session, job_id: str, config: EvalCreate) -> EvalRun:
    job = session.scalar(
        select(TrainingJob)
        .options(selectinload(TrainingJob.dataset).selectinload(TrainingDataset.examples))
        .where(TrainingJob.id == job_id)
    )
    if not job or job.status != JobStatus.complete.value or not job.candidate_model_id:
        raise ValueError("The candidate job must be complete before evaluation")

    training_key = "" if job.provider == "mock" else credential_key(session, job.provider)
    provider = get_provider(job.provider, training_key)
    openai_key = None
    try:
        openai_key = credential_key(session, "openai")
    except ValueError:
        pass
    openai_client = OpenAI(api_key=openai_key) if openai_key else None
    results: list[EvalResult] = []
    for example in [item for item in job.dataset.examples if item.split == "eval"]:
        prompt = example.messages[0]["content"]
        reference = example.messages[1]["content"]
        baseline = provider.inference(config.baseline_model, prompt)
        candidate = provider.inference(job.candidate_model_id, prompt)
        texts = [reference, baseline, candidate]
        if openai_client:
            vectors = [
                item.embedding
                for item in openai_client.embeddings.create(
                    model=get_settings().openai_embedding_model, input=texts
                ).data
            ]
        else:
            vectors = [mock_embedding(text) for text in texts]
        baseline_score = cosine(vectors[0], vectors[1])
        candidate_score = cosine(vectors[0], vectors[2])
        delta = candidate_score - baseline_score
        if delta >= config.improve_delta:
            bucket = EvalBucket.likely_improved.value
        elif delta <= config.regress_delta:
            bucket = EvalBucket.likely_regression.value
        else:
            bucket = EvalBucket.needs_review.value
        results.append(
            EvalResult(
                dataset_example_id=example.id,
                input=prompt,
                reference_output=reference,
                baseline_output=baseline,
                candidate_output=candidate,
                baseline_similarity=baseline_score,
                candidate_similarity=candidate_score,
                delta=delta,
                bucket=bucket,
            )
        )
    improved = sum(result.bucket == EvalBucket.likely_improved.value for result in results)
    regressions = sum(result.bucket == EvalBucket.likely_regression.value for result in results)
    review = len(results) - improved - regressions
    label, reason = recommendation(len(results), improved, regressions, config)
    eval_run = EvalRun(
        job=job,
        baseline_model=config.baseline_model,
        candidate_model=job.candidate_model_id,
        likely_improved=improved,
        needs_review=review,
        likely_regression=regressions,
        eval_count=len(results),
        improve_delta=config.improve_delta,
        regress_delta=config.regress_delta,
        promote_threshold=config.promote_threshold,
        regress_threshold=config.regress_threshold,
        min_examples=config.min_examples,
        recommendation=label,
        recommendation_reason=reason,
        simulated=job.provider == "mock" or not openai_key,
        results=results,
    )
    session.add(eval_run)
    session.commit()
    session.refresh(eval_run)
    return eval_run


DEMO_CASES = [
    (
        "How do I reset a teammate's password?",
        "Tell them to create a new account.",
        "Admins cannot reset member passwords.",
        "Ask the teammate to use Forgot password on the sign-in page. For security, workspace "
        "admins cannot set or view another member's password.",
        "wrong_facts",
    ),
    (
        "Why was my card charged twice?",
        "Both charges are final.",
        "One charge is usually a temporary authorization.",
        "Check whether one entry is pending. A pending authorization normally disappears within "
        "3-5 business days; contact billing support if both charges settle.",
        "missing_step",
    ),
    (
        "Can I export all project responses?",
        "No, exports are unavailable.",
        "The workspace owner can export them.",
        "A workspace owner can export project responses from Project settings > Export. Choose "
        "CSV or JSON, then confirm the PII responsibility notice.",
        "wrong_facts",
    ),
    (
        "The integration stopped syncing. What should I check?",
        "Reinstall the entire application.",
        "Check connection status before reinstalling.",
        "Open Integrations and check the connection status and last sync error. Reauthorize the "
        "connection first; reinstall only if reauthorization fails.",
        "missing_step",
    ),
    (
        "How long do deleted projects remain recoverable?",
        "Deleted projects are always recoverable.",
        "They are recoverable for 30 days.",
        "Deleted projects remain in the workspace trash for 30 days. After that period they are "
        "permanently removed and cannot be restored.",
        "wrong_facts",
    ),
    (
        "Why can't an editor invite new members?",
        "The editor's browser is broken.",
        "Only admins and owners can invite members.",
        "Editors do not have permission to invite members. Ask a workspace admin or owner to send "
        "the invitation from Workspace settings > Members.",
        "wrong_facts",
    ),
    (
        "My CSV import says invalid timestamp.",
        "Remove the timestamp column.",
        "Explain the accepted ISO-8601 format.",
        "Format timestamps as ISO-8601, for example 2026-06-08T15:30:00Z. Keep the column mapped "
        "after correcting invalid values, then preview the import again.",
        "formatting",
    ),
    (
        "Can I cancel a training job after it starts?",
        "Yes, it always stops immediately.",
        "Cancellation depends on provider state.",
        "Cancellation is available only while the provider still accepts it. Open the job, request "
        "cancellation, and verify the provider status before assuming charges have stopped.",
        "wrong_facts",
    ),
    (
        "Where can I see who approved a correction?",
        "That information is not tracked.",
        "The reviewer is shown in correction history.",
        "Open the approved correction and view its history. LoopForge records the reviewer and "
        "approval timestamp alongside the correction.",
        "wrong_facts",
    ),
    (
        "What does Passed eval gate mean?",
        "The candidate is safe to deploy automatically.",
        "It is evidence for further manual testing.",
        "Passed eval gate means the candidate met the configured similarity thresholds. It is a "
        "signal for further testing, not an automatic deployment decision.",
        "hallucination",
    ),
]


def seed_demo_workspace(session: Session) -> dict[str, str | int | bool]:
    if session.scalar(select(func.count(Trace.id))):
        raise ValueError("Demo seeding requires an empty workspace")

    for group in range(4):
        for index, (question, output, feedback, correction, tag) in enumerate(DEMO_CASES):
            trace = Trace(
                input=f"[DEMO {group + 1}.{index + 1}] {question}",
                output=output,
                model="support-agent-baseline-v2",
                user_feedback=feedback,
                feedback_source="api",
                trace_metadata={
                    "demo": True,
                    "segment": ["billing", "admin", "support", "ops"][group],
                },
            )
            trace.correction = Correction(
                corrected_output=correction,
                reviewer="demo-reviewer",
                status=CorrectionStatus.approved.value,
                tags=[tag],
                approved_at=utcnow(),
            )
            session.add(trace)
    session.commit()

    dataset = compile_dataset(session)
    job = TrainingJob(
        dataset=dataset,
        provider="mock",
        base_model="support-agent-baseline-v2",
        status=JobStatus.queued.value,
        raw_status="queued",
        simulated=True,
    )
    session.add(job)
    session.commit()
    submit_training_job(session, job.id)
    eval_run = run_eval(
        session,
        job.id,
        EvalCreate(baseline_model=job.base_model, pii_acknowledged=True),
    )
    return {
        "seeded": True,
        "traces": 40,
        "dataset_id": dataset.id,
        "dataset_version": dataset.version,
        "job_id": job.id,
        "eval_id": eval_run.id,
    }
