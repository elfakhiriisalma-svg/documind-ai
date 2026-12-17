"""User-facing projections, administration and reversible document lifecycle."""

import json
import os
import secrets
from collections import Counter
from datetime import datetime, timedelta, timezone
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import FileResponse
from pydantic import Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.app.api.routes.auth import EmailInput, Input, public_user
from backend.app.core.config import Settings, get_settings
from backend.app.db.session import get_db
from backend.app.models.automation import AutomationJob
from backend.app.models.document import Document
from backend.app.models.identity import AccessToken, SecurityEvent, User, WorkflowConfig
from backend.app.models.review import DocumentReview
from backend.app.services import automation, workspace
from backend.app.services.identity import (
    audit,
    aware,
    hashed,
    now,
    require_admin,
    require_user,
    revoke_sessions,
)
from backend.app.services.reviews import locked_document

router = APIRouter(
    prefix="/api/platform", tags=["Private workspace"], dependencies=[Depends(require_user)]
)
Database = Annotated[Session, Depends(get_db)]
Current = Annotated[User, Depends(require_user)]
Admin = Annotated[User, Depends(require_admin)]
Configuration = Annotated[Settings, Depends(get_settings)]


def document(db, identifier):
    record = db.scalar(select(Document).where(Document.id == identifier))
    if record is None:
        raise HTTPException(404, "Document not found.")
    return record


@router.get("/documents")
def documents(
    db: Database,
    limit: int = Query(10, ge=1, le=100),
    offset: int = Query(0, ge=0),
    q: str = Query("", max_length=255),
    category: str | None = None,
    status: str | None = None,
    sort: Literal["newest", "oldest", "name"] = "newest",
    date_from: datetime | None = None,
    date_to: datetime | None = None,
    state: Literal["pending", "processing", "completed", "needs_review", "failed"] | None = None,
):
    conditions = []
    if q:
        escaped = q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        conditions.append(Document.original_filename.ilike("%" + escaped + "%", escape="\\"))
    if category:
        conditions.append(
            Document.classification_category.is_(None)
            if category == "unclassified"
            else Document.classification_category == category
        )
    if status:
        conditions.append(Document.status == status)
    if date_from:
        conditions.append(Document.created_at >= date_from)
    if date_to:
        conditions.append(Document.created_at <= date_to)
    total = db.scalar(select(func.count()).select_from(Document).where(*conditions)) or 0
    order = {
        "newest": Document.created_at.desc(),
        "oldest": Document.created_at.asc(),
        "name": Document.original_filename.asc(),
    }[sort]
    query = workspace.statement(*conditions).order_by(None).order_by(order, Document.id)
    if state:
        items = []
        total = 0
        for doc, review in db.execute(query.execution_options(yield_per=25)):
            review_state = workspace.review_status(doc, review)
            if (
                doc.status == "failed"
                or doc.classification_status == "failed"
                or doc.fields_status == "failed"
            ):
                current = "failed"
            elif doc.status == "processing":
                current = "processing"
            elif review_state == "approved":
                current = "completed"
            elif doc.classification_status in ("classified", "needs_review") or review_state in (
                "pending_review",
                "in_review",
                "needs_review",
                "stale",
            ):
                current = "needs_review"
            else:
                current = "pending"
            if current == state:
                if offset <= total < offset + limit:
                    items.append(workspace._item(doc, review_state).model_dump(mode="json"))
                total += 1
        return {"items": items, "total": total, "limit": limit, "offset": offset}
    rows = db.execute(query.offset(offset).limit(limit))
    return {
        "items": [
            workspace._item(doc, workspace.review_status(doc, review)).model_dump(mode="json")
            for doc, review in rows
        ],
        "total": total,
        "limit": limit,
        "offset": offset,
    }


@router.get("/analytics")
def analytics(db: Database):
    summary = workspace.summary(db).model_dump()
    docs = db.scalars(select(Document)).all()
    jobs = db.scalars(select(AutomationJob)).all()
    timeline = Counter(str(aware(d.created_at).astimezone(timezone.utc).date()) for d in docs)
    processed_timeline = Counter(
        str(aware(d.extracted_at).astimezone(timezone.utc).date())
        for d in docs
        if d.status == "processed" and d.extracted_at is not None
    )
    durations = [d.processing_time_seconds for d in docs if d.processing_time_seconds is not None]
    return {
        **summary,
        "timeline": [{"date": k, "count": v} for k, v in sorted(timeline.items())[-30:]],
        "processed_timeline": [
            {"date": key, "count": count} for key, count in sorted(processed_timeline.items())[-30:]
        ],
        "jobs": dict(Counter(j.status for j in jobs)),
        "executions": sum(j.status in ("ready_for_review", "needs_review") for j in jobs),
        "average_extraction_seconds": sum(durations) / len(durations) if durations else None,
        "duration_samples": len(durations),
        "metric_note": (
            "Durations cover saved text extraction only; no runtime accuracy is inferred."
        ),
    }


@router.get("/documents/{document_id}/original")
def original(document_id: UUID, db: Database, settings: Configuration):
    item = document(db, document_id)
    path = (settings.upload_directory / item.stored_path).resolve()
    if not path.is_relative_to(settings.upload_directory) or not path.is_file():
        raise HTTPException(404, "Original file unavailable.")
    return FileResponse(
        path,
        media_type="application/octet-stream",
        filename=item.original_filename,
        headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"},
    )


@router.get("/documents/{document_id}/state")
def saved_document_state(document_id: UUID, db: Database):
    item = document(db, document_id)
    review = db.scalar(
        select(DocumentReview)
        .where(DocumentReview.document_id == item.id)
        .order_by(DocumentReview.revision.desc())
        .limit(1)
    )
    return {"review_status": workspace.review_status(item, review)}


class Confirmation(Input):
    filename: str = Field(min_length=1, max_length=255)


@router.delete("/documents/{document_id}")
def archive(document_id: UUID, body: Confirmation, user: Current, db: Database):
    item = locked_document(document_id, db)
    if body.filename != item.original_filename:
        raise HTTPException(400, "Type the exact filename to confirm archiving.")
    active = db.scalar(
        select(AutomationJob.id).where(
            AutomationJob.document_id == item.id,
            AutomationJob.status.in_(["pending", "processing", "retry_pending"]),
        )
    )
    if active:
        raise HTTPException(409, "Wait until the active automation job finishes before archiving.")
    item.archived_at = now()
    audit(db, user.id, "document_archived", item.id)
    db.commit()
    return {
        "ok": True,
        "message": "Archived. Original file and reviews retained; no physical deletion.",
    }


@router.get("/archive")
def archived(user: Current, db: Database):
    db.info["include_archived"] = True
    rows = db.scalars(
        select(Document)
        .where(Document.owner_id == user.id, Document.archived_at.is_not(None))
        .order_by(Document.archived_at.desc())
        .limit(100)
    ).all()
    return {
        "items": [
            {"id": str(d.id), "filename": d.original_filename, "archived_at": d.archived_at}
            for d in rows
        ]
    }


@router.post("/archive/{document_id}/restore")
def restore(document_id: UUID, user: Current, db: Database):
    db.info["include_archived"] = True
    item = document(db, document_id)
    item.archived_at = None
    audit(db, user.id, "document_restored", item.id)
    db.commit()
    return {"ok": True}


@router.get("/jobs")
def jobs(
    db: Database,
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    status: str | None = None,
):
    conditions = [AutomationJob.status == status] if status else []
    rows = db.execute(
        select(AutomationJob, Document)
        .join(Document, Document.id == AutomationJob.document_id)
        .where(*conditions)
        .order_by(AutomationJob.created_at.desc())
        .offset(offset)
        .limit(limit)
    )
    total = db.scalar(select(func.count()).select_from(AutomationJob).where(*conditions)) or 0
    return {
        "items": [automation.public_job(job, doc).model_dump(mode="json") for job, doc in rows],
        "total": total,
    }


@router.post("/documents/{document_id}/queue")
def queue(document_id: UUID, user: Current, db: Database, settings: Configuration):
    document(db, document_id)
    config = db.scalar(select(WorkflowConfig).where(WorkflowConfig.user_id == user.id))
    if config and not config.enabled:
        raise HTTPException(409, "Your automatic processing workflow is paused.")
    result = automation.queue_document(db, document_id, settings)
    audit(db, user.id, "document_queued", document_id)
    db.commit()
    return result


@router.post("/jobs/{job_id}/retry")
def retry(job_id: UUID, user: Current, db: Database):
    result = automation.retry_job(db, job_id)
    audit(db, user.id, "job_retried", job_id)
    db.commit()
    return result


@router.get("/jobs/{job_id}/history")
def job_history(job_id: UUID, db: Database):
    from backend.app.api.routes.automation import history

    return history(job_id, db)


@router.get("/documents/{document_id}/jobs")
def legacy_document_jobs(document_id: UUID, db: Database):
    from backend.app.api.routes.automation import document_jobs

    return document_jobs(document_id, db)


@router.get("/document-statuses")
def legacy_document_statuses(
    db: Database, document_ids: Annotated[list[UUID], Query(min_length=1, max_length=100)]
):
    from backend.app.api.routes.automation import document_statuses

    return document_statuses(db, document_ids)


@router.get("/summary")
def legacy_job_summary(db: Database):
    from backend.app.api.routes.automation import summary

    return summary(db)


@router.get("/notifications")
def notifications(db: Database):
    rows = db.execute(
        select(AutomationJob, Document)
        .join(Document, Document.id == AutomationJob.document_id)
        .where(AutomationJob.status.in_(["failed", "needs_review", "ready_for_review"]))
        .order_by(AutomationJob.updated_at.desc())
        .limit(20)
    )
    return {
        "items": [
            {
                "id": str(j.id),
                "document_id": str(d.id),
                "filename": d.original_filename,
                "status": j.status,
                "created_at": j.updated_at,
            }
            for j, d in rows
        ]
    }


@router.get("/activity")
def activity(user: Current, db: Database, limit: int = Query(50, ge=1, le=100)):
    rows = db.scalars(
        select(SecurityEvent)
        .where(SecurityEvent.actor_id == user.id)
        .order_by(SecurityEvent.id.desc())
        .limit(limit)
    ).all()
    return {
        "items": [
            {"id": r.id, "action": r.action, "target": r.target, "created_at": r.created_at}
            for r in rows
        ]
    }


class WorkflowUpdate(Input):
    enabled: bool


@router.get("/workflow")
def workflow(user: Current, db: Database):
    config = db.get(WorkflowConfig, user.id)
    return {
        "enabled": config.enabled if config else True,
        "ingress_configured": bool(config and config.ingress_hash),
        "engine": "Python durable worker",
        "n8n_status": "Offline legacy; unresolved dependency advisories",
        "email_status": "Requires external mailbox credentials; not connected",
        "approval": "Always manual",
    }


@router.patch("/workflow")
def set_workflow(body: WorkflowUpdate, user: Current, db: Database):
    config = db.get(WorkflowConfig, user.id) or WorkflowConfig(user_id=user.id)
    config.enabled = body.enabled
    db.add(config)
    audit(db, user.id, "workflow_enabled" if body.enabled else "workflow_paused")
    db.commit()
    return {"enabled": config.enabled}


@router.post("/workflow/ingress-key")
def ingress_key(user: Current, db: Database, settings: Configuration):
    key = secrets.token_urlsafe(48)
    config = db.get(WorkflowConfig, user.id) or WorkflowConfig(user_id=user.id, enabled=True)
    config.ingress_hash = hashed(key)
    directory = settings.integration_credentials_dir
    if not directory.is_absolute():
        from backend.app.core.config import PROJECT_ROOT

        directory = PROJECT_ROOT / directory
    directory.mkdir(parents=True, exist_ok=True)
    destination = directory / (str(user.id) + "-" + hashed(key)[:12] + ".json")
    temporary = directory / (str(user.id) + "." + secrets.token_hex(8) + ".tmp")
    # Provision to an operator-only local file, never a browser response or log.
    payload = json.dumps(
        {
            "user_id": str(user.id),
            "header": "X-Integration-Key",
            "value": key,
            "endpoint": settings.public_base_url.rstrip("/") + "/api/integrations/documents",
        }
    )
    handle = os.open(temporary, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    with os.fdopen(handle, "w", encoding="utf-8") as stream:
        stream.write(payload)
    os.replace(temporary, destination)
    db.add(config)
    audit(db, user.id, "ingress_key_rotated")
    db.commit()
    return {
        "message": (
            "Credential provisioned to the private server directory. "
            "Ask the operator to transfer it to the integration vault. "
            "It is never returned to the browser."
        ),
    }


@router.delete("/workflow/ingress-key")
def revoke_ingress(user: Current, db: Database):
    config = db.get(WorkflowConfig, user.id)
    if config:
        config.ingress_hash = None
    audit(db, user.id, "ingress_key_revoked")
    db.commit()
    return {"ok": True}


@router.get("/admin/users", dependencies=[Depends(require_admin)])
def users(db: Database):
    return {
        "items": [
            {**public_user(u), "active": u.active, "created_at": u.created_at}
            for u in db.scalars(select(User).order_by(User.created_at)).all()
        ]
    }


@router.post("/admin/invitations", dependencies=[Depends(require_admin)])
def invitation(body: EmailInput, user: Admin, db: Database, settings: Configuration):
    if db.scalar(select(User).where(User.email == body.email)):
        raise HTTPException(409, "Account already exists.")
    token = secrets.token_urlsafe(48)
    db.add(
        AccessToken(
            id=hashed(token),
            email=body.email,
            purpose="invite",
            expires_at=now() + timedelta(hours=48),
            created_by=user.id,
        )
    )
    audit(db, user.id, "invitation_created")
    db.commit()
    return {
        "url": settings.public_base_url.rstrip("/") + "/signup#token=" + token,
        "expires_in_hours": 48,
        "delivery": "Share privately with the intended recipient; no email was sent.",
    }


@router.post("/admin/users/{user_id}/reset-link")
def reset_link(user_id: UUID, admin: Admin, db: Database, settings: Configuration):
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(404, "User not found.")
    token = secrets.token_urlsafe(48)
    db.add(
        AccessToken(
            id=hashed(token),
            email=user.email,
            purpose="reset",
            expires_at=now() + timedelta(minutes=30),
            created_by=admin.id,
        )
    )
    audit(db, admin.id, "reset_link_created", user_id)
    db.commit()
    return {
        "url": settings.public_base_url.rstrip("/") + "/reset-password#token=" + token,
        "delivery": "Manual secure delivery required; no email was sent.",
    }


class UserUpdate(Input):
    active: bool


@router.patch("/admin/users/{user_id}")
def update_user(user_id: UUID, body: UserUpdate, admin: Admin, db: Database):
    if user_id == admin.id:
        raise HTTPException(409, "You cannot disable your own administrator account.")
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(404, "User not found.")
    user.active = body.active
    if not body.active:
        revoke_sessions(db, user.id)
    audit(db, admin.id, "user_enabled" if body.active else "user_disabled", user_id)
    db.commit()
    return {"ok": True}


@router.get("/admin/audit", dependencies=[Depends(require_admin)])
def audit_events(db: Database, limit: int = Query(100, ge=1, le=200)):
    rows = db.scalars(select(SecurityEvent).order_by(SecurityEvent.id.desc()).limit(limit)).all()
    return {
        "items": [
            {
                "id": r.id,
                "actor_id": r.actor_id,
                "action": r.action,
                "target": r.target,
                "created_at": r.created_at,
            }
            for r in rows
        ]
    }


@router.get("/admin/system", dependencies=[Depends(require_admin)])
def system(db: Database, settings: Configuration):
    from shutil import which

    from ml.artifacts import load_current

    db.execute(select(1))
    try:
        _, metadata = load_current(settings.model_directory)
        model = metadata["version"]
    except Exception:
        model = "Unavailable; inspect local trusted artifacts"
    return {
        "database": "reachable",
        "model": model,
        "ocr_executable_available": bool(which(settings.tesseract_cmd)),
        "session_secure": settings.session_secure,
        "environment": settings.app_env,
        "queue_engine": "Python worker (API availability does not prove worker activity)",
        "n8n": "offline by default, not certified secure",
        "retention": "Reversible archive; no automatic physical purge",
        "backup": "Operator-managed; no automatic restore verification claimed",
    }
