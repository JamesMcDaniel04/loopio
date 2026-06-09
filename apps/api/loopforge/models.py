import enum
import uuid
from datetime import datetime, timezone

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .database import Base


def now() -> datetime:
    return datetime.now(timezone.utc)


def uid() -> str:
    return str(uuid.uuid4())


class CorrectionStatus(str, enum.Enum):
    pending = "pending"
    approved = "approved"
    rejected = "rejected"


class DatasetStatus(str, enum.Enum):
    draft = "draft"
    ready = "ready"
    exported = "exported"


class JobStatus(str, enum.Enum):
    queued = "queued"
    training = "training"
    complete = "complete"
    failed = "failed"


class EvalBucket(str, enum.Enum):
    likely_improved = "likely_improved"
    needs_review = "needs_review"
    likely_regression = "likely_regression"


class Recommendation(str, enum.Enum):
    passed_gate = "passed_gate"
    failed_gate = "failed_gate"
    needs_more_data = "needs_more_data"
    manual_review = "manual_review"


class Trace(Base):
    __tablename__ = "traces"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    input: Mapped[str] = mapped_column(Text)
    output: Mapped[str] = mapped_column(Text)
    model: Mapped[str] = mapped_column(String(255), default="unknown")
    user_feedback: Mapped[str] = mapped_column(Text, default="")
    feedback_source: Mapped[str] = mapped_column(String(50), default="csv_import")
    trace_metadata: Mapped[dict] = mapped_column("metadata", JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    correction: Mapped["Correction"] = relationship(back_populates="trace", uselist=False)


class Correction(Base):
    __tablename__ = "corrections"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    trace_id: Mapped[str] = mapped_column(ForeignKey("traces.id"), unique=True)
    corrected_output: Mapped[str | None] = mapped_column(Text, nullable=True)
    reviewer: Mapped[str | None] = mapped_column(String(255), nullable=True)
    status: Mapped[str] = mapped_column(String(30), default=CorrectionStatus.pending.value)
    tags: Mapped[list] = mapped_column(JSON, default=list)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    trace: Mapped[Trace] = relationship(back_populates="correction")
    examples: Mapped[list["DatasetExample"]] = relationship(back_populates="correction")


class TrainingDataset(Base):
    __tablename__ = "training_datasets"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    version: Mapped[int] = mapped_column(Integer, unique=True)
    example_count: Mapped[int] = mapped_column(Integer, default=0)
    training_count: Mapped[int] = mapped_column(Integer, default=0)
    eval_count: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[str] = mapped_column(String(30), default=DatasetStatus.ready.value)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    examples: Mapped[list["DatasetExample"]] = relationship(
        back_populates="dataset", cascade="all, delete-orphan"
    )
    jobs: Mapped[list["TrainingJob"]] = relationship(back_populates="dataset")


class DatasetExample(Base):
    __tablename__ = "dataset_examples"
    __table_args__ = (UniqueConstraint("dataset_id", "correction_id"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    dataset_id: Mapped[str] = mapped_column(ForeignKey("training_datasets.id"))
    correction_id: Mapped[str] = mapped_column(ForeignKey("corrections.id"))
    split: Mapped[str] = mapped_column(String(20))
    messages: Mapped[list] = mapped_column(JSON)
    dataset: Mapped[TrainingDataset] = relationship(back_populates="examples")
    correction: Mapped[Correction] = relationship(back_populates="examples")


class TrainingJob(Base):
    __tablename__ = "training_jobs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    dataset_id: Mapped[str] = mapped_column(ForeignKey("training_datasets.id"))
    provider: Mapped[str] = mapped_column(String(50))
    provider_job_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    provider_file_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    raw_status: Mapped[str | None] = mapped_column(String(100), nullable=True)
    status: Mapped[str] = mapped_column(String(30), default=JobStatus.queued.value)
    base_model: Mapped[str] = mapped_column(String(255))
    candidate_model_id: Mapped[str | None] = mapped_column(String(500), nullable=True)
    sanitized_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    simulated: Mapped[bool] = mapped_column(Boolean, default=False)
    retry_of_id: Mapped[str | None] = mapped_column(ForeignKey("training_jobs.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now)
    dataset: Mapped[TrainingDataset] = relationship(back_populates="jobs")
    eval_runs: Mapped[list["EvalRun"]] = relationship(back_populates="job")


class EvalRun(Base):
    __tablename__ = "eval_runs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    job_id: Mapped[str] = mapped_column(ForeignKey("training_jobs.id"))
    baseline_model: Mapped[str] = mapped_column(String(255))
    candidate_model: Mapped[str] = mapped_column(String(500))
    scorer: Mapped[str] = mapped_column(String(30), default="similarity")
    likely_improved: Mapped[int] = mapped_column(Integer, default=0)
    needs_review: Mapped[int] = mapped_column(Integer, default=0)
    likely_regression: Mapped[int] = mapped_column(Integer, default=0)
    eval_count: Mapped[int] = mapped_column(Integer, default=0)
    improve_delta: Mapped[float] = mapped_column(Float, default=0.05)
    regress_delta: Mapped[float] = mapped_column(Float, default=-0.05)
    promote_threshold: Mapped[float] = mapped_column(Float, default=0.65)
    regress_threshold: Mapped[float] = mapped_column(Float, default=0.10)
    min_examples: Mapped[int] = mapped_column(Integer, default=20)
    recommendation: Mapped[str] = mapped_column(String(50))
    recommendation_reason: Mapped[str] = mapped_column(Text)
    simulated: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    job: Mapped[TrainingJob] = relationship(back_populates="eval_runs")
    results: Mapped[list["EvalResult"]] = relationship(
        back_populates="eval_run", cascade="all, delete-orphan"
    )


class EvalResult(Base):
    __tablename__ = "eval_results"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    eval_run_id: Mapped[str] = mapped_column(ForeignKey("eval_runs.id"))
    dataset_example_id: Mapped[str] = mapped_column(ForeignKey("dataset_examples.id"))
    input: Mapped[str] = mapped_column(Text)
    reference_output: Mapped[str] = mapped_column(Text)
    baseline_output: Mapped[str] = mapped_column(Text)
    candidate_output: Mapped[str] = mapped_column(Text)
    baseline_similarity: Mapped[float] = mapped_column(Float)
    candidate_similarity: Mapped[float] = mapped_column(Float)
    delta: Mapped[float] = mapped_column(Float)
    bucket: Mapped[str] = mapped_column(String(30))
    eval_run: Mapped[EvalRun] = relationship(back_populates="results")


class ProviderCredential(Base):
    __tablename__ = "provider_credentials"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    provider: Mapped[str] = mapped_column(String(50), unique=True)
    encrypted_key: Mapped[str] = mapped_column(Text)
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now)
