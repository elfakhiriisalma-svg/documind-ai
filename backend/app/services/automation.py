"""Durable jobs orchestrate existing services and never mutate human reviews."""

import hmac
import json
import secrets
from datetime import datetime, timedelta, timezone
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import or_, select
from sqlalchemy.exc import OperationalError, SQLAlchemyError
from sqlalchemy.orm import Session

from backend.app.core.config import Settings
from backend.app.models.automation import AutomationEvent, AutomationJob
from backend.app.models.document import Document
from backend.app.schemas.automation import JobRead, QueueRead, WorkerRead
from backend.app.services.classifications import classify_document
from backend.app.services.extractions import process_document
from backend.app.services.field_state import classification_fingerprint, source_hash
from backend.app.services.reviews import locked_document
from backend.app.services.structured_fields import process_fields, stored_fields

TERMINAL = {"ready_for_review", "needs_review"}
ACTIVE = {"pending", "retry_pending", "processing"}
STEPS = ("extract", "classify", "fields", "complete")


def utc(value: datetime | None) -> datetime | None:
    return (
        value.replace(tzinfo=timezone.utc) if value is not None and value.tzinfo is None else value
    )


def now() -> datetime:
    return datetime.now(timezone.utc)


def signature(document: Document) -> str:
    """Machine generation only; human decisions never change a queued source."""
    payload = {
        "id": str(document.id),
        "path": document.stored_path,
        "size": document.file_size,
        "text": source_hash(document.extracted_text)
        if document.extracted_text is not None
        else None,
        "status": document.status,
        "classification": classification_fingerprint(document),
        "fields_version": document.fields_extractor_version,
        "fields_at": utc(document.fields_extracted_at).isoformat()
        if document.fields_extracted_at
        else None,
        "fields_payload": document.fields_payload,
    }
    return source_hash(json.dumps(payload, sort_keys=True, default=str))


def public_job(job: AutomationJob, document: Document) -> JobRead:
    return JobRead(
        id=job.id,
        document_id=job.document_id,
        filename=document.original_filename,
        status=job.status,
        current_step=job.current_step,
        completed_steps=job.completed_steps,
        attempts=job.attempts,
        max_attempts=job.max_attempts,
        last_error=job.last_error,
        error_code=job.error_code,
        **{
            field: utc(getattr(job, field))
            for field in (
                "created_at",
                "updated_at",
                "started_at",
                "completed_at",
                "next_attempt_at",
                "lease_expires_at",
            )
        },
        retry_available=job.status in ("failed", "retry_pending")
        and job.attempts < job.max_attempts,
    )


def event(db: Session, job: AutomationJob, code: str | None = None) -> None:
    db.add(
        AutomationEvent(
            job_id=job.id, attempt=job.attempts, status=job.status, step=job.current_step, code=code
        )
    )


def get_job(db: Session, job_id: UUID, *, lock: bool = False) -> tuple[AutomationJob, Document]:
    job = db.get(AutomationJob, job_id)
    if job is None:
        raise HTTPException(404, "Automation job not found.")
    document = (
        locked_document(job.document_id, db, write=True)
        if lock
        else db.get(Document, job.document_id)
    )
    if document is None:
        raise HTTPException(404, "Document not found.")
    if lock:
        try:
            job = db.scalar(
                select(AutomationJob)
                .where(AutomationJob.id == job_id)
                .with_for_update(nowait=True)
                .execution_options(populate_existing=True)
            )
        except OperationalError as exc:
            if getattr(exc.orig, "sqlstate", None) == "55P03":
                raise HTTPException(409, "Automation job is busy.") from exc
            raise
    return job, document


def queue_document(db: Session, document_id: UUID, settings: Settings) -> QueueRead:
    try:
        document = locked_document(document_id, db, write=True)
        digest = signature(document)
        jobs = db.scalars(
            select(AutomationJob)
            .where(AutomationJob.document_id == document_id)
            .order_by(AutomationJob.created_at.desc())
        ).all()
        existing = next((job for job in jobs if job.status in ACTIVE), None)
        existing = existing or next(
            (job for job in jobs if digest in (job.source_signature, job.generation_key)), None
        )
        if existing:
            response = QueueRead(job=public_job(existing, document), created=False)
            db.rollback()
            return response
        job = AutomationJob(
            document_id=document_id,
            generation_key=digest,
            source_signature=digest,
            status="pending",
            current_step="extract",
            completed_steps=[],
            attempts=0,
            max_attempts=settings.automation_max_attempts,
            updated_at=now(),
        )
        db.add(job)
        db.flush()
        event(db, job, "queued")
        response = QueueRead(job=public_job(job, document), created=True)
        db.commit()
        return response
    except Exception:
        db.rollback()
        raise


def available_jobs(db: Session, limit: int) -> list[JobRead]:
    timestamp = now()
    jobs = db.scalars(
        select(AutomationJob)
        .where(
            or_(
                AutomationJob.status == "pending",
                (AutomationJob.status == "retry_pending")
                & (AutomationJob.next_attempt_at <= timestamp),
                (AutomationJob.status == "processing")
                & (AutomationJob.lease_expires_at <= timestamp),
            )
        )
        .order_by(AutomationJob.created_at, AutomationJob.id)
        .limit(limit)
    ).all()
    return [public_job(job, db.get(Document, job.document_id)) for job in jobs]


def _worker(job, document, token=None, *, ok=True, claimed=True) -> WorkerRead:
    return WorkerRead(
        job=public_job(job, document),
        ok=ok,
        claimed=claimed,
        lease_token=token,
        allow_fields=document.classification_status == "classified"
        and document.classification_category in ("invoice", "contract", "certificate", "form"),
    )


def _failure(db, job, code: str, *, retryable: bool) -> None:
    # Never retain arbitrary worker/native exception text.
    job.error_code = code
    job.last_error = {
        "source_changed": (
            "Machine source changed after queueing. Queue the current source explicitly."
        ),
        "lease_expired": "The worker lease expired before completion.",
    }.get(code, "Processing did not finish. Inspect local dependencies and retry when corrected.")
    job.status = "retry_pending" if retryable and job.attempts < job.max_attempts else "failed"
    job.lease_expires_at = None
    job.updated_at = now()
    job.completed_at = job.updated_at if job.status == "failed" else None
    event(db, job, code)


def claim_job(db: Session, job_id: UUID, worker_id: str, settings: Settings) -> WorkerRead:
    try:
        try:
            job, document = get_job(db, job_id, lock=True)
        except HTTPException as exc:
            if exc.status_code != 409:
                raise
            db.rollback()
            job, document = get_job(db, job_id)
            return _worker(job, document, claimed=False)
        timestamp = now()
        expired = job.status == "processing" and utc(job.lease_expires_at) <= timestamp
        eligible = (
            job.status == "pending"
            or expired
            or (job.status == "retry_pending" and utc(job.next_attempt_at) <= timestamp)
        )
        if not eligible:
            response = _worker(job, document, claimed=False)
            db.rollback()
            return response
        if expired:
            event(db, job, "lease_expired")
        if job.attempts >= job.max_attempts:
            _failure(db, job, "attempts_exhausted", retryable=False)
            response = _worker(job, document, claimed=False)
            db.commit()
            return response
        if signature(document) != job.source_signature:
            _failure(db, job, "source_changed", retryable=False)
            response = _worker(job, document, claimed=False)
            db.commit()
            return response
        token = secrets.token_urlsafe(40)
        job.lease_hash = source_hash(token)
        job.lease_expires_at = timestamp + timedelta(seconds=settings.automation_lease_seconds)
        job.next_attempt_at = None
        job.started_at = job.started_at or timestamp
        job.updated_at, job.status, job.worker_id = timestamp, "processing", worker_id
        job.attempts += 1
        event(db, job, "claimed")
        response = _worker(job, document, token)
        db.commit()
        return response
    except Exception:
        db.rollback()
        raise


class _StageSession:
    """Existing services own commit/rollback; scope those calls to a savepoint.

    The real outer Session still commits the machine result AND job checkpoint
    together. A cached service rollback only rolls back its empty savepoint.
    """

    def __init__(self, db, transaction):
        self.db, self.transaction = db, transaction

    def __getattr__(self, name):
        return getattr(self.db, name)

    def commit(self):
        self.transaction.commit()

    def rollback(self):
        if self.transaction.is_active:
            self.transaction.rollback()


def _lease(job: AutomationJob, token: str) -> None:
    if not job.lease_hash or not hmac.compare_digest(job.lease_hash, source_hash(token)):
        raise HTTPException(409, "The job lease is not valid for this attempt.")
    if job.status not in TERMINAL and (
        job.status != "processing"
        or job.lease_expires_at is None
        or utc(job.lease_expires_at) <= now()
    ):
        raise HTTPException(409, "The job lease expired or the attempt is no longer active.")


def execute_step(
    db: Session, job_id: UUID, step: str, token: str, settings: Settings
) -> WorkerRead:
    try:
        job, document = get_job(db, job_id, lock=True)
        _lease(job, token)
        if job.status in TERMINAL or step in job.completed_steps:
            response = _worker(job, document, token)
            db.rollback()
            return response
        if job.current_step != step:
            raise HTTPException(
                409, "This stage is out of order. Resume the persisted current step."
            )
        if signature(document) != job.source_signature:
            _failure(db, job, "source_changed", retryable=False)
            response = _worker(job, document, token, ok=False)
            db.commit()
            return response
        job.lease_expires_at = now() + timedelta(seconds=settings.automation_lease_seconds)
        job.updated_at = now()
        if step == "complete":
            fields = stored_fields(document)
            supported = (
                document.classification_status == "classified"
                and document.classification_category
                in ("invoice", "contract", "certificate", "form")
            )
            if supported and fields.data is None:
                raise HTTPException(
                    409, "Current structured results are required before completion."
                )
            job.status = (
                "needs_review" if not supported or fields.review_required else "ready_for_review"
            )
            job.completed_at = now()
            job.lease_expires_at = None
            job.current_step = "complete"
            job.last_error = job.error_code = None
            event(db, job, "human_review_required")
        else:
            try:
                with db.begin_nested() as transaction:
                    scoped = _StageSession(db, transaction)
                    if step == "extract":
                        result, status = process_document(document.id, scoped, settings)
                    elif step == "classify":
                        result, status = classify_document(document.id, scoped, settings)
                    else:
                        result, status = process_fields(document.id, scoped)
            except SQLAlchemyError:
                raise
            except HTTPException as exc:
                status, result = exc.status_code, None
            except Exception:
                # Do not put native exception strings or document tokens in logs.
                status, result = 503, None
            # A known service failure may persist sanitized machine-failure metadata.
            # Save its new signature too, so retry recognizes its own previous attempt.
            job.source_signature = signature(document)
            if status >= 400:
                _failure(
                    db,
                    job,
                    getattr(result, "error_code", None) or "stage_unavailable",
                    retryable=status in (409, 429, 503, 504),
                )
                if job.status == "retry_pending":
                    job.next_attempt_at = now() + timedelta(
                        seconds=min(
                            settings.automation_retry_seconds * 2 ** (job.attempts - 1), 300
                        )
                    )
                response = _worker(job, document, token, ok=False)
                db.commit()
                return response
            job.completed_steps = [*job.completed_steps, step]
            job.last_error = job.error_code = None
            job.current_step = (
                "classify"
                if step == "extract"
                else "fields"
                if step == "classify"
                and (
                    document.classification_status == "classified"
                    and document.classification_category
                    in ("invoice", "contract", "certificate", "form")
                )
                else "complete"
            )
            event(db, job, "stage_saved")
        response = _worker(job, document, token)
        db.commit()
        return response
    except Exception:
        db.rollback()
        raise


def report_failure(
    db: Session, job_id: UUID, token: str, code: str, settings: Settings
) -> WorkerRead:
    try:
        job, document = get_job(db, job_id, lock=True)
        _lease(job, token)
        if job.status not in TERMINAL:
            _failure(db, job, code, retryable=True)
            if job.status == "retry_pending":
                job.next_attempt_at = now() + timedelta(seconds=settings.automation_retry_seconds)
        response = _worker(job, document, token, ok=job.status in TERMINAL)
        db.commit()
        return response
    except Exception:
        db.rollback()
        raise


def retry_job(db: Session, job_id: UUID) -> JobRead:
    try:
        job, document = get_job(db, job_id, lock=True)
        if job.status not in ("failed", "retry_pending") or job.attempts >= job.max_attempts:
            raise HTTPException(409, "This job cannot be retried within its attempt limit.")
        if signature(document) != job.source_signature:
            raise HTTPException(409, "The source changed. Queue its current generation instead.")
        job.status, job.next_attempt_at, job.updated_at = "retry_pending", now(), now()
        job.completed_at = None
        event(db, job, "manual_retry")
        response = public_job(job, document)
        db.commit()
        return response
    except Exception:
        db.rollback()
        raise
