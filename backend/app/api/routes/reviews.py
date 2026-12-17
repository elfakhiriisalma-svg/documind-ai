"""Human review and per-document exports, separate from processing endpoints."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.orm import Session

from backend.app.db.session import get_db
from backend.app.schemas.export import DocumentExport
from backend.app.schemas.review import (
    ReopenRequest,
    ReviewHistory,
    ReviewPatch,
    ReviewRead,
    RevisionRequest,
)
from backend.app.services.exports import document_export, export_csv
from backend.app.services.identity import audit
from backend.app.services.reviews import get_review, review_history, save_review

router = APIRouter(prefix="/api/documents", tags=["Human review and export"])
Database = Annotated[Session, Depends(get_db)]


@router.get("/{document_id}/review", response_model=ReviewRead)
def read_review(document_id: UUID, db: Database) -> ReviewRead:
    return get_review(document_id, db)


@router.patch("/{document_id}/review", response_model=ReviewRead)
def patch_review(document_id: UUID, request: ReviewPatch, db: Database) -> ReviewRead:
    result = save_review(document_id, db, request)
    if db.info.get("actor_id"):
        audit(db, db.info["actor_id"], "review_saved", document_id)
        db.commit()
    return result


@router.post("/{document_id}/review/approve", response_model=ReviewRead)
def approve_review(document_id: UUID, request: RevisionRequest, db: Database) -> ReviewRead:
    result = save_review(document_id, db, request, "approve")
    if db.info.get("actor_id"):
        audit(db, db.info["actor_id"], "review_approved", document_id)
        db.commit()
    return result


@router.post("/{document_id}/review/reopen", response_model=ReviewRead)
def reopen_review(document_id: UUID, request: ReopenRequest, db: Database) -> ReviewRead:
    result = save_review(document_id, db, request, "reopen")
    if db.info.get("actor_id"):
        audit(db, db.info["actor_id"], "review_reopened", document_id)
        db.commit()
    return result


@router.get("/{document_id}/review/history", response_model=ReviewHistory)
def read_history(
    document_id: UUID,
    db: Database,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> ReviewHistory:
    return review_history(document_id, db, limit, offset)


@router.get("/{document_id}/export/json", response_model=DocumentExport)
def download_json(
    document_id: UUID, db: Database, response: Response, approved: bool = False
) -> DocumentExport:
    result = document_export(document_id, db, approved=approved)
    response.headers["Content-Disposition"] = f'attachment; filename="{document_id}.json"'
    response.headers["Cache-Control"] = "no-store"
    return result


@router.get("/{document_id}/export/csv")
def download_csv(document_id: UUID, db: Database, approved: bool = False) -> Response:
    result = document_export(document_id, db, approved=approved)
    return Response(
        content=export_csv(result),
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="{document_id}.csv"',
            "Cache-Control": "no-store",
        },
    )
