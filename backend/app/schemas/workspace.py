"""Read-only presentation metadata; never includes OCR text or human values."""

from typing import Literal

from pydantic import BaseModel

from backend.app.schemas.document import DocumentRead

ReviewStatus = Literal[
    "not_ready", "pending_review", "in_review", "needs_review", "approved", "stale"
]
CategoryFilter = Literal[
    "invoice", "contract", "certificate", "form", "other", "unknown", "unclassified"
]
OCRStatus = Literal["uploaded", "processing", "processed", "failed"]


class LibraryDocument(DocumentRead):
    review_status: ReviewStatus
    fields_status: str | None


class LibraryPage(BaseModel):
    items: list[LibraryDocument]
    total: int
    limit: int
    offset: int


class WorkspaceSummary(BaseModel):
    total_documents: int
    processed_documents: int
    waiting_for_review: int
    approved_documents: int
    classification_needs_review: int
    ocr_statuses: dict[str, int]
    categories: dict[str, int]
    review_statuses: dict[str, int]
