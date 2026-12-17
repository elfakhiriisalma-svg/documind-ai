"""Metadata-only automation contracts. Secrets never appear in polling results."""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class JobRead(BaseModel):
    id: UUID
    document_id: UUID
    filename: str
    status: Literal[
        "pending", "processing", "retry_pending", "failed", "ready_for_review", "needs_review"
    ]
    current_step: str
    completed_steps: list[str]
    attempts: int
    max_attempts: int
    last_error: str | None
    error_code: str | None
    created_at: datetime
    updated_at: datetime
    started_at: datetime | None
    completed_at: datetime | None
    next_attempt_at: datetime | None
    lease_expires_at: datetime | None
    retry_available: bool


class JobPage(BaseModel):
    jobs: list[JobRead]


class JobList(JobPage):
    total: int
    limit: int
    offset: int


class QueueRead(BaseModel):
    job: JobRead
    created: bool


class ClaimRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    worker_id: str = Field(
        default="n8n-local", min_length=1, max_length=64, pattern=r"^[a-zA-Z0-9_-]+$"
    )


class LeaseRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    lease_token: str = Field(min_length=32, max_length=200)


class FailureRequest(LeaseRequest):
    error_code: Literal["worker_request_failed", "worker_interrupted", "api_unavailable"] = (
        "worker_request_failed"
    )


class WorkerRead(BaseModel):
    job: JobRead
    claimed: bool = True
    ok: bool = True
    lease_token: str | None = None
    allow_fields: bool = False


class AutomationEventRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    attempt: int
    status: str
    step: str
    code: str | None
    created_at: datetime


class AutomationHistory(BaseModel):
    items: list[AutomationEventRead]
