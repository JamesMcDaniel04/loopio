from contextlib import asynccontextmanager
from typing import Any

from fastapi import Depends, FastAPI, File, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import PlainTextResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from .database import get_db
from .models import (
    Correction,
    DatasetStatus,
    EvalRun,
    JobStatus,
    ProviderCredential,
    Trace,
    TrainingDataset,
    TrainingJob,
)
from .schemas import CorrectionUpdate, CredentialUpsert, EvalCreate, ImportCommit, JobCreate
from .security import encrypt_secret, sanitize_provider_error
from .services import (
    ALLOWED_TAGS,
    commit_import,
    compile_dataset,
    dataset_jsonl,
    parse_upload,
    run_eval,
    seed_demo_workspace,
    utcnow,
    validate_provider_credential,
)
from .worker import submit_training_job_task


@asynccontextmanager
async def lifespan(_: FastAPI):
    yield


app = FastAPI(title="LoopForge API", version="0.1.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def fail(error: Exception, status: int = 400) -> HTTPException:
    return HTTPException(status_code=status, detail=str(error))


def correction_view(correction: Correction) -> dict[str, Any]:
    trace = correction.trace
    return {
        "id": correction.id,
        "trace_id": trace.id,
        "input": trace.input,
        "output": trace.output,
        "feedback": trace.user_feedback,
        "model": trace.model,
        "created_at": trace.created_at,
        "corrected_output": correction.corrected_output,
        "reviewer": correction.reviewer,
        "status": correction.status,
        "tags": correction.tags,
        "approved_at": correction.approved_at,
    }


def dataset_view(dataset: TrainingDataset, details: bool = False) -> dict[str, Any]:
    result = {
        "id": dataset.id,
        "version": dataset.version,
        "example_count": dataset.example_count,
        "training_count": dataset.training_count,
        "eval_count": dataset.eval_count,
        "status": dataset.status,
        "created_at": dataset.created_at,
    }
    if details:
        result["examples"] = [
            {"id": example.id, "split": example.split, "messages": example.messages}
            for example in dataset.examples
        ]
    return result


def job_view(job: TrainingJob) -> dict[str, Any]:
    return {
        "id": job.id,
        "dataset_id": job.dataset_id,
        "dataset_version": job.dataset.version if job.dataset else None,
        "provider": job.provider,
        "provider_job_id": job.provider_job_id,
        "raw_status": job.raw_status,
        "status": job.status,
        "base_model": job.base_model,
        "candidate_model_id": job.candidate_model_id,
        "sanitized_error": job.sanitized_error,
        "simulated": job.simulated,
        "retry_of_id": job.retry_of_id,
        "created_at": job.created_at,
        "updated_at": job.updated_at,
    }


def eval_view(run: EvalRun, details: bool = False) -> dict[str, Any]:
    result = {
        "id": run.id,
        "job_id": run.job_id,
        "baseline_model": run.baseline_model,
        "candidate_model": run.candidate_model,
        "likely_improved": run.likely_improved,
        "needs_review": run.needs_review,
        "likely_regression": run.likely_regression,
        "eval_count": run.eval_count,
        "promote_threshold": run.promote_threshold,
        "regress_threshold": run.regress_threshold,
        "min_examples": run.min_examples,
        "recommendation": run.recommendation,
        "recommendation_reason": run.recommendation_reason,
        "simulated": run.simulated,
        "created_at": run.created_at,
    }
    if details:
        result["results"] = [
            {
                "id": item.id,
                "input": item.input,
                "reference_output": item.reference_output,
                "baseline_output": item.baseline_output,
                "candidate_output": item.candidate_output,
                "baseline_similarity": item.baseline_similarity,
                "candidate_similarity": item.candidate_similarity,
                "delta": item.delta,
                "bucket": item.bucket,
            }
            for item in run.results
        ]
    return result


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/dashboard")
def dashboard(session: Session = Depends(get_db)) -> dict[str, Any]:
    latest_job = session.scalar(
        select(TrainingJob)
        .options(selectinload(TrainingJob.dataset))
        .order_by(TrainingJob.created_at.desc())
    )
    return {
        "traces": session.scalar(select(func.count(Trace.id))) or 0,
        "pending": session.scalar(
            select(func.count(Correction.id)).where(Correction.status == "pending")
        )
        or 0,
        "approved": session.scalar(
            select(func.count(Correction.id)).where(Correction.status == "approved")
        )
        or 0,
        "datasets": session.scalar(select(func.count(TrainingDataset.id))) or 0,
        "jobs": session.scalar(select(func.count(TrainingJob.id))) or 0,
        "latest_job": job_view(latest_job) if latest_job else None,
    }


@app.get("/credentials")
def list_credentials(session: Session = Depends(get_db)) -> list[dict[str, Any]]:
    credentials = session.scalars(
        select(ProviderCredential).order_by(ProviderCredential.provider)
    ).all()
    return [
        {
            "provider": item.provider,
            "configured": True,
            "last_used_at": item.last_used_at,
            "updated_at": item.updated_at,
        }
        for item in credentials
    ]


@app.put("/credentials/{provider}")
def upsert_credential(
    provider: str, body: CredentialUpsert, session: Session = Depends(get_db)
) -> dict[str, Any]:
    if provider != body.provider:
        raise HTTPException(status_code=400, detail="Provider path and body must match")
    try:
        validate_provider_credential(provider, body.api_key)
    except Exception as error:
        detail = sanitize_provider_error(error).replace(body.api_key, "[redacted]")
        raise HTTPException(status_code=400, detail=detail) from error
    credential = session.scalar(
        select(ProviderCredential).where(ProviderCredential.provider == provider)
    )
    if credential:
        credential.encrypted_key = encrypt_secret(body.api_key)
        credential.updated_at = utcnow()
    else:
        credential = ProviderCredential(
            provider=provider, encrypted_key=encrypt_secret(body.api_key)
        )
        session.add(credential)
    session.commit()
    return {"provider": provider, "configured": True, "updated_at": credential.updated_at}


@app.post("/demo/seed")
def seed_demo(session: Session = Depends(get_db)) -> dict[str, str | int | bool]:
    try:
        return seed_demo_workspace(session)
    except Exception as error:
        session.rollback()
        raise fail(error) from error


@app.delete("/credentials/{provider}", status_code=204)
def delete_credential(provider: str, session: Session = Depends(get_db)) -> None:
    active = session.scalar(
        select(func.count(TrainingJob.id)).where(
            TrainingJob.provider == provider, TrainingJob.status.in_(["queued", "training"])
        )
    )
    if active:
        raise HTTPException(
            status_code=409, detail="Cannot delete a credential used by active jobs"
        )
    credential = session.scalar(
        select(ProviderCredential).where(ProviderCredential.provider == provider)
    )
    if credential:
        session.delete(credential)
        session.commit()


@app.post("/imports/preview")
async def preview_import(file: UploadFile = File(...)) -> dict[str, Any]:
    try:
        rows = parse_upload(await file.read(), file.filename or "")
        return {"columns": list(rows[0].keys()), "count": len(rows), "preview": rows[:5]}
    except Exception as error:
        raise fail(error) from error


@app.post("/imports")
def import_rows(body: ImportCommit, session: Session = Depends(get_db)) -> dict[str, int]:
    try:
        return {"imported": commit_import(session, body.rows, body.feedback_source)}
    except Exception as error:
        session.rollback()
        raise fail(error) from error


@app.get("/corrections")
def list_corrections(
    status: str = Query(default="all"), session: Session = Depends(get_db)
) -> list[dict[str, Any]]:
    query = (
        select(Correction)
        .join(Correction.trace)
        .options(selectinload(Correction.trace))
        .order_by(Trace.created_at.desc())
    )
    if status != "all":
        query = query.where(Correction.status == status)
    return [correction_view(item) for item in session.scalars(query).all()]


@app.patch("/corrections/{correction_id}")
def update_correction(
    correction_id: str, body: CorrectionUpdate, session: Session = Depends(get_db)
) -> dict[str, Any]:
    correction = session.scalar(
        select(Correction)
        .options(selectinload(Correction.trace))
        .where(Correction.id == correction_id)
    )
    if not correction:
        raise HTTPException(status_code=404, detail="Correction not found")
    invalid_tags = set(body.tags) - ALLOWED_TAGS
    if invalid_tags:
        raise HTTPException(status_code=400, detail=f"Unsupported tags: {sorted(invalid_tags)}")
    if body.action == "approve_as_is":
        correction.corrected_output = correction.trace.output
        correction.status = "approved"
    elif body.action == "approve":
        if not body.corrected_output or not body.corrected_output.strip():
            raise HTTPException(status_code=400, detail="Corrected output is required")
        correction.corrected_output = body.corrected_output.strip()
        correction.status = "approved"
    else:
        correction.status = body.action
        if body.corrected_output is not None:
            correction.corrected_output = body.corrected_output.strip()
    correction.tags = body.tags
    correction.reviewer = body.reviewer
    correction.approved_at = utcnow() if correction.status == "approved" else None
    session.commit()
    return correction_view(correction)


@app.post("/datasets")
def create_dataset(session: Session = Depends(get_db)) -> dict[str, Any]:
    try:
        return dataset_view(compile_dataset(session), details=True)
    except Exception as error:
        session.rollback()
        raise fail(error) from error


@app.get("/datasets")
def list_datasets(session: Session = Depends(get_db)) -> list[dict[str, Any]]:
    datasets = session.scalars(
        select(TrainingDataset).order_by(TrainingDataset.version.desc())
    ).all()
    return [dataset_view(item) for item in datasets]


@app.get("/datasets/{dataset_id}")
def get_dataset(dataset_id: str, session: Session = Depends(get_db)) -> dict[str, Any]:
    dataset = session.scalar(
        select(TrainingDataset)
        .options(selectinload(TrainingDataset.examples))
        .where(TrainingDataset.id == dataset_id)
    )
    if not dataset:
        raise HTTPException(status_code=404, detail="Dataset not found")
    return dataset_view(dataset, details=True)


@app.get("/datasets/{dataset_id}/export", response_class=PlainTextResponse)
def export_dataset(
    dataset_id: str,
    pii_acknowledged: bool = Query(default=False),
    session: Session = Depends(get_db),
) -> str:
    if not pii_acknowledged:
        raise HTTPException(
            status_code=400, detail="PII responsibility acknowledgement is required"
        )
    dataset = session.scalar(
        select(TrainingDataset)
        .options(selectinload(TrainingDataset.examples))
        .where(TrainingDataset.id == dataset_id)
    )
    if not dataset:
        raise HTTPException(status_code=404, detail="Dataset not found")
    dataset.status = DatasetStatus.exported.value
    session.commit()
    return dataset_jsonl(dataset)


@app.post("/jobs")
def create_job(body: JobCreate, session: Session = Depends(get_db)) -> dict[str, Any]:
    if not body.pii_acknowledged:
        raise HTTPException(
            status_code=400, detail="PII responsibility acknowledgement is required"
        )
    dataset = session.get(TrainingDataset, body.dataset_id)
    if not dataset:
        raise HTTPException(status_code=404, detail="Dataset not found")
    if dataset.training_count < 10:
        raise HTTPException(
            status_code=400, detail="Training requires at least 10 training examples"
        )
    if body.provider != "mock" and not session.scalar(
        select(ProviderCredential).where(ProviderCredential.provider == body.provider)
    ):
        raise HTTPException(status_code=400, detail=f"Configure a {body.provider} credential first")
    job = TrainingJob(
        dataset=dataset,
        provider=body.provider,
        base_model=body.base_model,
        status=JobStatus.queued.value,
        raw_status="queued",
        simulated=body.provider == "mock",
    )
    session.add(job)
    session.commit()
    submit_training_job_task.delay(job.id)
    return job_view(job)


@app.post("/jobs/{job_id}/retry")
def retry_job(job_id: str, session: Session = Depends(get_db)) -> dict[str, Any]:
    original = session.get(TrainingJob, job_id)
    if not original:
        raise HTTPException(status_code=404, detail="Job not found")
    if original.status != JobStatus.failed.value:
        raise HTTPException(status_code=400, detail="Only failed jobs can be retried")
    retry = TrainingJob(
        dataset_id=original.dataset_id,
        provider=original.provider,
        base_model=original.base_model,
        retry_of_id=original.id,
        simulated=original.simulated,
        raw_status="queued",
    )
    session.add(retry)
    session.commit()
    submit_training_job_task.delay(retry.id)
    return job_view(retry)


@app.get("/jobs")
def list_jobs(session: Session = Depends(get_db)) -> list[dict[str, Any]]:
    jobs = session.scalars(
        select(TrainingJob)
        .options(selectinload(TrainingJob.dataset))
        .order_by(TrainingJob.created_at.desc())
    ).all()
    return [job_view(item) for item in jobs]


@app.get("/jobs/{job_id}")
def get_job(job_id: str, session: Session = Depends(get_db)) -> dict[str, Any]:
    job = session.scalar(
        select(TrainingJob)
        .options(selectinload(TrainingJob.dataset))
        .where(TrainingJob.id == job_id)
    )
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    return job_view(job)


@app.post("/jobs/{job_id}/evals")
def create_eval(
    job_id: str, body: EvalCreate, session: Session = Depends(get_db)
) -> dict[str, Any]:
    if not body.pii_acknowledged:
        raise HTTPException(
            status_code=400, detail="PII responsibility acknowledgement is required"
        )
    try:
        return eval_view(run_eval(session, job_id, body), details=True)
    except Exception as error:
        session.rollback()
        raise fail(error) from error


@app.get("/evals/{eval_id}")
def get_eval(eval_id: str, session: Session = Depends(get_db)) -> dict[str, Any]:
    run = session.scalar(
        select(EvalRun).options(selectinload(EvalRun.results)).where(EvalRun.id == eval_id)
    )
    if not run:
        raise HTTPException(status_code=404, detail="Eval run not found")
    return eval_view(run, details=True)


@app.get("/jobs/{job_id}/report")
def candidate_report(job_id: str, session: Session = Depends(get_db)) -> dict[str, Any]:
    job = session.scalar(
        select(TrainingJob)
        .options(
            selectinload(TrainingJob.dataset),
            selectinload(TrainingJob.eval_runs).selectinload(EvalRun.results),
        )
        .where(TrainingJob.id == job_id)
    )
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    latest_eval = max(job.eval_runs, key=lambda item: item.created_at) if job.eval_runs else None
    return {
        "job": job_view(job),
        "dataset": dataset_view(job.dataset),
        "eval": eval_view(latest_eval, details=True) if latest_eval else None,
    }
