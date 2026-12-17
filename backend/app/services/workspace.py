"""Bounded read projections reuse the authoritative human-review source checks.

Ordinary library filtering/pagination executes in SQL. Exact stale-review
filtering and dashboard review counts stream batches of 25 because the existing
fingerprint includes Python-normalized structured evidence. No schema backfill,
stored approximation or all-document list is introduced.
"""

from collections import Counter

from sqlalchemy import func, select

from backend.app.models.document import Document
from backend.app.models.review import DocumentReview
from backend.app.schemas.workspace import LibraryDocument, LibraryPage, WorkspaceSummary
from backend.app.services.reviews import machine_source


def review_status(document, review):
    source, fingerprint = machine_source(document)
    if review is not None:
        return "stale" if review.source_fingerprint != fingerprint else review.status
    return "pending_review" if source is not None else "not_ready"


def statement(*conditions):
    latest = (
        select(DocumentReview.id)
        .where(DocumentReview.document_id == Document.id)
        .order_by(DocumentReview.revision.desc())
        .limit(1)
        .correlate(Document)
        .scalar_subquery()
    )
    return (
        select(Document, DocumentReview)
        .outerjoin(DocumentReview, DocumentReview.id == latest)
        .where(*conditions)
        .order_by(Document.created_at.desc(), Document.id.desc())
    )


def library(db, *, limit=20, offset=0, q=None, category=None, ocr_status=None, review=None):
    conditions = []
    if q:
        # Search is literal, including %, _ and backslash; all values remain bound parameters.
        escaped = q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        conditions.append(Document.original_filename.ilike(f"%{escaped}%", escape="\\"))
    if category:
        conditions.append(
            Document.classification_category.is_(None)
            if category == "unclassified"
            else Document.classification_category == category
        )
    if ocr_status:
        conditions.append(Document.status == ocr_status)
    query = statement(*conditions)
    items = []
    if review is None:
        total = db.scalar(select(func.count()).select_from(Document).where(*conditions)) or 0
        rows = db.execute(query.offset(offset).limit(limit))
        for document, saved_review in rows:
            items.append(_item(document, review_status(document, saved_review)))
    else:
        total = 0
        for document, saved_review in db.execute(query.execution_options(yield_per=25)):
            state = review_status(document, saved_review)
            if state == review:
                if offset <= total < offset + limit:
                    items.append(_item(document, state))
                total += 1
    return LibraryPage(items=items, total=total, limit=limit, offset=offset)


def _item(document, state):
    return LibraryDocument.model_validate(
        {
            **{
                column: getattr(document, column)
                for column in (
                    "id",
                    "original_filename",
                    "content_type",
                    "file_size",
                    "stored_path",
                    "status",
                    "created_at",
                    "classification_category",
                    "classification_status",
                    "fields_status",
                )
            },
            "review_status": state,
        }
    )


def summary(db):
    statuses, categories, reviews = Counter(), Counter(), Counter()
    needs_triage = 0
    for document, saved_review in db.execute(statement().execution_options(yield_per=25)):
        statuses[document.status] += 1
        categories[document.classification_category or "unclassified"] += 1
        reviews[review_status(document, saved_review)] += 1
        needs_triage += document.classification_status == "needs_review"
    return WorkspaceSummary(
        total_documents=sum(statuses.values()),
        processed_documents=statuses["processed"],
        waiting_for_review=sum(
            reviews[key] for key in ("pending_review", "in_review", "needs_review", "stale")
        ),
        approved_documents=reviews["approved"],
        classification_needs_review=needs_triage,
        ocr_statuses=dict(statuses),
        categories=dict(categories),
        review_statuses=dict(reviews),
    )
