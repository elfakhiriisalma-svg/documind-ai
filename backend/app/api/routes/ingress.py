"""User-bound integration upload with transactional PostgreSQL idempotency."""

import hashlib
import re
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, File, Header, HTTPException, UploadFile
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from backend.app.core.config import Settings, get_settings
from backend.app.db.session import get_db
from backend.app.models.automation import AutomationJob
from backend.app.models.document import Document
from backend.app.models.identity import IngressReceipt, User, WorkflowConfig
from backend.app.services import automation
from backend.app.services.classifications import stored_classification
from backend.app.services.documents import remove_upload, save_document
from backend.app.services.file_validation import MAX_FILE_SIZE
from backend.app.services.identity import audit, hashed
from backend.app.services.structured_fields import stored_fields

router = APIRouter(prefix="/api/integrations", tags=["User-bound ingress"])


def integration_access(key, db, *, require_enabled=True):
    if not key or not 32 <= len(key) <= 128:
        raise HTTPException(401, "Integration authentication required.")
    config = db.scalar(select(WorkflowConfig).where(WorkflowConfig.ingress_hash == hashed(key)))
    if config is None:
        raise HTTPException(401, "Integration authentication required.")
    user = db.get(User, config.user_id)
    if not user or not user.active or (require_enabled and not config.enabled):
        raise HTTPException(403, "Integration disabled.")
    db.info["owner_id"] = user.id
    return user


@router.get("/documents/{document_id}")
def read_integration_result(
    document_id: UUID,
    db: Annotated[Session, Depends(get_db)],
    x_integration_key: Annotated[str | None, Header()] = None,
):
    user = integration_access(x_integration_key, db, require_enabled=False)
    receipt = db.scalar(
        select(IngressReceipt).where(
            IngressReceipt.document_id == document_id, IngressReceipt.user_id == user.id
        )
    )
    item = db.scalar(select(Document).where(Document.id == document_id)) if receipt else None
    if item is None:
        raise HTTPException(404, "Integration document not found.")
    job = db.scalar(
        select(AutomationJob)
        .where(AutomationJob.document_id == item.id)
        .order_by(AutomationJob.created_at.desc())
        .limit(1)
    )
    status = job.status if job else "not_queued"
    return {
        "document_id": str(item.id),
        "job_status": status,
        "finished": status in {"ready_for_review", "needs_review", "failed"},
        "classification": stored_classification(item),
        "fields": stored_fields(item),
        "provenance": "machine",
        "approval": "Requires explicit human review; no approval action provided.",
    }


@router.post("/documents")
def receive(
    file: Annotated[UploadFile, File()],
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
    x_integration_key: Annotated[str | None, Header()] = None,
    idempotency_key: Annotated[str | None, Header()] = None,
):
    if not x_integration_key or not 32 <= len(x_integration_key) <= 128:
        raise HTTPException(401, "Integration authentication required.")
    config = db.scalar(
        select(WorkflowConfig).where(WorkflowConfig.ingress_hash == hashed(x_integration_key))
    )
    if config is None:
        raise HTTPException(401, "Integration authentication required.")
    user = db.get(User, config.user_id)
    if not user or not user.active or not config.enabled:
        raise HTTPException(403, "Integration disabled.")
    if not idempotency_key or not re.fullmatch(r"[A-Za-z0-9_.:-]{8,128}", idempotency_key):
        raise HTTPException(422, "Provide an 8-128 character Idempotency-Key.")
    db.info["owner_id"] = user.id
    key = hashed(str(user.id) + ":" + idempotency_key)
    if db.bind.dialect.name == "postgresql":
        db.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": int(key[:15], 16)})
    content = file.file.read(MAX_FILE_SIZE + 1)
    if len(content) > MAX_FILE_SIZE:
        raise HTTPException(413, "File exceeds 10 MB.")
    checksum = hashlib.sha256(content).hexdigest()
    file.file.seek(0)
    receipt = db.get(IngressReceipt, key)
    if receipt:
        if receipt.content_sha256 != checksum:
            raise HTTPException(409, "Idempotency key already belongs to different content.")
        return {"document_id": str(receipt.document_id), "cached": True}
    document = save_document(file, db, settings, commit=False)
    try:
        db.add(
            IngressReceipt(
                id=key, user_id=user.id, document_id=document.id, content_sha256=checksum
            )
        )
        audit(db, user.id, "integration_document_received", document.id)
        result = automation.queue_document(db, document.id, settings)
        return {"document_id": str(document.id), "cached": False, "job": result.job}
    except Exception:
        db.rollback()
        remove_upload(settings.upload_directory / document.stored_path)
        raise
