"""All queue, administration, monitoring and execution routes require one scope."""

from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.app.core.config import Settings, get_settings
from backend.app.db.session import get_db
from backend.app.models.automation import AutomationEvent, AutomationJob
from backend.app.models.document import Document
from backend.app.schemas.automation import (
    AutomationEventRead,
    AutomationHistory,
    ClaimRequest,
    FailureRequest,
    JobList,
    JobPage,
    JobRead,
    LeaseRequest,
    QueueRead,
    WorkerRead,
)
from backend.app.services import automation
from backend.app.services.automation_auth import require_automation_auth
from backend.app.services.reviews import locked_document

router = APIRouter(
    prefix="/api/automation",
    tags=["Local automation"],
    dependencies=[Depends(require_automation_auth)],
)
Database = Annotated[Session, Depends(get_db)]
Configuration = Annotated[Settings, Depends(get_settings)]


@router.get("/document-statuses")
def document_statuses(
    db: Database,
    document_ids: Annotated[list[UUID], Query(min_length=1, max_length=100)],
) -> dict:
    """One scoped metadata query for a bounded library page."""
    latest = (
        select(AutomationJob.status)
        .where(AutomationJob.document_id == Document.id)
        .order_by(AutomationJob.created_at.desc(), AutomationJob.id.desc())
        .limit(1)
        .correlate(Document)
        .scalar_subquery()
    )
    rows = db.execute(
        select(Document.id, latest.label("status")).where(Document.id.in_(document_ids))
    )
    return {"statuses": {str(identifier): status for identifier, status in rows}}


@router.get("/summary")
def summary(db: Database) -> dict:
    counts = dict(
        db.execute(select(AutomationJob.status, func.count()).group_by(AutomationJob.status)).all()
    )
    return {"total": sum(counts.values()), "statuses": counts}


@router.get("/jobs", response_model=JobList)
def all_jobs(
    db: Database,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
    status: Literal[
        "pending", "processing", "retry_pending", "failed", "ready_for_review", "needs_review"
    ]
    | None = None,
) -> JobList:
    conditions = [AutomationJob.status == status] if status else []
    total = db.scalar(select(func.count()).select_from(AutomationJob).where(*conditions)) or 0
    rows = db.execute(
        select(AutomationJob, Document)
        .join(Document, Document.id == AutomationJob.document_id)
        .where(*conditions)
        .order_by(AutomationJob.created_at.desc(), AutomationJob.id.desc())
        .offset(offset)
        .limit(limit)
    )
    return JobList(
        jobs=[automation.public_job(job, doc) for job, doc in rows],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.post("/documents/{document_id}/queue", response_model=QueueRead)
def queue(document_id: UUID, db: Database, settings: Configuration) -> QueueRead:
    return automation.queue_document(db, document_id, settings)


@router.get("/documents/{document_id}/jobs", response_model=JobPage)
def document_jobs(document_id: UUID, db: Database) -> JobPage:
    document = locked_document(document_id, db)
    jobs = db.scalars(
        select(AutomationJob)
        .where(AutomationJob.document_id == document_id)
        .order_by(AutomationJob.created_at.desc())
        .limit(20)
    ).all()
    return JobPage(jobs=[automation.public_job(job, document) for job in jobs])


@router.get("/jobs/pending", response_model=JobPage)
def pending(db: Database, limit: Annotated[int, Query(ge=1, le=20)] = 5) -> JobPage:
    return JobPage(jobs=automation.available_jobs(db, limit))


@router.get("/jobs/{job_id}", response_model=JobRead)
def status(job_id: UUID, db: Database) -> JobRead:
    return automation.public_job(*automation.get_job(db, job_id))


@router.get("/jobs/{job_id}/history", response_model=AutomationHistory)
def history(job_id: UUID, db: Database) -> AutomationHistory:
    automation.get_job(db, job_id)
    rows = db.scalars(
        select(AutomationEvent)
        .where(AutomationEvent.job_id == job_id)
        .order_by(AutomationEvent.id.desc())
        .limit(100)
    ).all()
    return AutomationHistory(items=[AutomationEventRead.model_validate(row) for row in rows])


@router.post("/jobs/{job_id}/claim", response_model=WorkerRead)
def claim(job_id: UUID, request: ClaimRequest, db: Database, settings: Configuration) -> WorkerRead:
    return automation.claim_job(db, job_id, request.worker_id, settings)


@router.post("/jobs/{job_id}/steps/{step}", response_model=WorkerRead)
def step(
    job_id: UUID,
    step: Literal["extract", "classify", "fields", "complete"],
    request: LeaseRequest,
    db: Database,
    settings: Configuration,
) -> WorkerRead:
    return automation.execute_step(db, job_id, step, request.lease_token, settings)


@router.post("/jobs/{job_id}/failure", response_model=WorkerRead)
def failure(
    job_id: UUID, request: FailureRequest, db: Database, settings: Configuration
) -> WorkerRead:
    return automation.report_failure(db, job_id, request.lease_token, request.error_code, settings)


@router.post("/jobs/{job_id}/retry", response_model=JobRead)
def retry(job_id: UUID, db: Database) -> JobRead:
    return automation.retry_job(db, job_id)
