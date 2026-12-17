"""Read-only document workspace; automation monitoring retains its own auth."""

from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from backend.app.db.session import get_db
from backend.app.schemas.workspace import (
    CategoryFilter,
    LibraryPage,
    OCRStatus,
    ReviewStatus,
    WorkspaceSummary,
)
from backend.app.services import workspace

router = APIRouter(prefix="/api/workspace", tags=["Workspace"])
Database = Annotated[Session, Depends(get_db)]


@router.get("/summary", response_model=WorkspaceSummary)
def summary(db: Database):
    return workspace.summary(db)


@router.get("/documents", response_model=LibraryPage)
def library(
    db: Database,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
    q: Annotated[str | None, Query(max_length=255)] = None,
    category: CategoryFilter | None = None,
    ocr_status: OCRStatus | None = None,
    review_status: ReviewStatus | None = None,
):
    return workspace.library(
        db,
        limit=limit,
        offset=offset,
        q=q,
        category=category,
        ocr_status=ocr_status,
        review=review_status,
    )
