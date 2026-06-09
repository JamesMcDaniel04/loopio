from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

CorrectionAction = Literal["approve_as_is", "approve", "reject", "pending"]


class CredentialUpsert(BaseModel):
    provider: Literal["together", "openai"]
    api_key: str = Field(min_length=8)


class CorrectionUpdate(BaseModel):
    action: CorrectionAction
    corrected_output: str | None = None
    reviewer: str = "workspace-reviewer"
    tags: list[str] = []


class ImportRow(BaseModel):
    input: str
    output: str
    feedback: str = ""
    model: str = "unknown"
    created_at: datetime | None = None
    metadata: dict[str, Any] = {}


class ImportCommit(BaseModel):
    rows: list[ImportRow]
    feedback_source: Literal["csv_import", "api"] = "csv_import"


class JobCreate(BaseModel):
    dataset_id: str
    provider: Literal["mock", "together"] = "mock"
    base_model: str = "Qwen/Qwen3.5-4B"
    pii_acknowledged: bool


class EvalCreate(BaseModel):
    baseline_model: str
    pii_acknowledged: bool
    improve_delta: float = 0.05
    regress_delta: float = -0.05
    promote_threshold: float = 0.65
    regress_threshold: float = 0.10
    min_examples: int = 20


class ProviderState(BaseModel):
    status: Literal["queued", "training", "complete", "failed"]
    raw_status: str
    candidate_model_id: str | None = None
    error: str | None = None
