"""Transactional human review generations, optimistic revisions and audit events."""

import hashlib
import json
from datetime import datetime, timezone
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from backend.app.models.document import Document
from backend.app.models.review import DocumentReview, ReviewEvent
from backend.app.schemas.fields import FIELD_SCHEMAS
from backend.app.schemas.review import AuditRead, ReviewedField, ReviewHistory, ReviewRead
from backend.app.services.field_extraction import MONEY_FIELDS
from backend.app.services.field_state import fields_are_current
from backend.app.services.review_validation import normalize_correction, validate_currency
from backend.app.services.structured_fields import stored_fields


def locked_document(document_id: UUID, db: Session, *, write: bool = False) -> Document:
    try:
        document = db.scalar(
            select(Document)
            .where(Document.id == document_id)
            .with_for_update(nowait=True, read=not write)
        )
    except OperationalError as exc:
        if getattr(exc.orig, "sqlstate", None) == "55P03":
            raise HTTPException(
                409, "This document is being changed. Refresh and try again."
            ) from exc
        raise
    if document is None:
        raise HTTPException(404, "Document not found.")
    return document


def machine_source(document: Document) -> tuple[dict | None, str | None]:
    if (
        document.fields_status not in ("extracted", "needs_review")
        or document.fields_category not in FIELD_SCHEMAS
        or not fields_are_current(document)
        or not (document.fields_payload or {}).get("data")
    ):
        return None, None
    snapshot = stored_fields(document, cached=False).model_dump(mode="json")
    snapshot.pop("cached")
    snapshot.update(
        source_text_sha256=document.fields_source_sha256,
        classification_fingerprint=document.fields_classification_fingerprint,
        model_version=document.classification_model_version,
    )
    fingerprint = hashlib.sha256(
        json.dumps(snapshot, sort_keys=True, ensure_ascii=False).encode()
    ).hexdigest()
    return snapshot, fingerprint


def latest_review(document_id: UUID, db: Session) -> DocumentReview | None:
    return db.scalar(
        select(DocumentReview)
        .where(DocumentReview.document_id == document_id)
        .order_by(DocumentReview.revision.desc())
        .limit(1)
    )


def field_state(review: DocumentReview | None, snapshot: dict, field: str) -> dict:
    default = {
        "state": "unreviewed",
        "value": snapshot["data"][field],
        "note": None,
        "updated_at": None,
        "revision": None,
    }
    return (review.field_reviews.get(field, default) if review else default).copy()


def review_result(document: Document, review: DocumentReview | None) -> ReviewRead:
    current, fingerprint = machine_source(document)
    if current is None and review is None:
        raise HTTPException(
            409, "Current structured extraction with a supported category is required for review."
        )
    baseline = review.machine_snapshot if review else current
    stale = review is not None and review.source_fingerprint != fingerprint
    fields = {
        field: ReviewedField(machine_value=value, **field_state(review, baseline, field))
        for field, value in baseline["data"].items()
    }
    reviewed = {field: item.value for field, item in fields.items() if item.state != "unreviewed"}
    effective = current["data"].copy() if current else None
    if effective is not None and not stale:
        effective.update(reviewed)
    return ReviewRead(
        document_id=document.id,
        review_id=review.id if review else None,
        generation=review.generation if review else 0,
        revision=review.revision if review else 0,
        status="needs_review" if stale else review.status if review else "pending_review",
        stored_status=review.status if review else None,
        stale=stale,
        source_available=current is not None,
        source_fingerprint=fingerprint,
        category=current["category"] if current else baseline["category"],
        machine_values=current["data"] if current else None,
        machine_snapshot=baseline,
        fields=fields,
        reviewed_values=reviewed,
        effective_values=effective,
        approved_at=review.approved_at if review and not stale else None,
    )


def get_review(document_id: UUID, db: Session) -> ReviewRead:
    return review_result(locked_document(document_id, db), latest_review(document_id, db))


def _event(
    db: Session,
    review: DocumentReview,
    action: str,
    *,
    field=None,
    previous=None,
    new=None,
    note=None,
):
    db.add(
        ReviewEvent(
            document_id=review.document_id,
            review_id=review.id,
            revision=review.revision,
            action=action,
            field=field,
            previous=previous,
            new=new,
            note=note,
        )
    )


def save_review(document_id: UUID, db: Session, request, action: str = "draft") -> ReviewRead:
    try:
        document = locked_document(document_id, db, write=True)
        review = latest_review(document_id, db)
        revision = review.revision if review else 0
        if request.expected_revision != revision:
            raise HTTPException(
                409,
                "Review revision conflict. Refresh before saving; your changes were not applied.",
            )
        source, fingerprint = machine_source(document)
        if source is None:
            raise HTTPException(
                409, "Current structured extraction with a supported category is required."
            )
        if action == "draft" and (
            (review is None and request.expected_source_fingerprint != fingerprint)
            or (
                request.expected_source_fingerprint is not None
                and request.expected_source_fingerprint != fingerprint
            )
        ):
            raise HTTPException(
                409,
                "Machine source changed or its fingerprint is missing. "
                "Refresh the review before saving.",
            )
        stale = review is not None and review.source_fingerprint != fingerprint
        reset = action == "reopen" and request.reset_for_current_source
        if stale and not reset:
            raise HTTPException(
                409, "Review is stale. Explicitly start a new review for the current extraction."
            )
        if reset and not stale:
            raise HTTPException(
                409, "Source is already current; reopen an approved review normally."
            )
        if action == "draft" and review and review.status == "approved":
            raise HTTPException(409, "Reopen the approved review before saving corrections.")
        if action == "reopen" and not stale and (review is None or review.status != "approved"):
            raise HTTPException(409, "Only an approved or stale review can be reopened.")
        if action == "approve" and (review is None or review.status == "approved"):
            raise HTTPException(409, "Save an explicit review draft before approving it.")
        now = datetime.now(timezone.utc)
        old_status = review.status if review else "pending_review"
        if review is None or reset:
            generation = review.generation + 1 if review else 1
            review = DocumentReview(
                document_id=document_id,
                generation=generation,
                revision=revision + 1,
                status="in_review",
                source_fingerprint=fingerprint,
                machine_snapshot=source,
                field_reviews={},
                updated_at=now,
            )
            db.add(review)
            db.flush()
            _event(
                db,
                review,
                "new_source" if reset else "begin",
                new={
                    "generation": generation,
                    "source_fingerprint": fingerprint,
                    "machine_snapshot": source,
                },
            )
        else:
            review.revision += 1
        if action == "draft":
            updated = review.field_reviews.copy()
            corrected_amounts = {}
            category = source["category"]
            for field, change in request.changes.items():
                if field not in FIELD_SCHEMAS[category].model_fields:
                    raise HTTPException(422, "Unknown field for this document category.")
                old = field_state(review, source, field)
                if change.action == "correct":
                    value = normalize_correction(category, field, change.value)
                    if field in MONEY_FIELDS:
                        corrected_amounts[field] = change.value
                else:
                    value = source["data"][field] if change.action == "confirm" else None
                state = {
                    "confirm": "confirmed",
                    "correct": "corrected",
                    "clear": "cleared",
                    "unresolved": "unresolved",
                }[change.action]
                updated[field] = {
                    "state": state,
                    "value": value,
                    "note": change.note,
                    "updated_at": now.isoformat(),
                    "revision": review.revision,
                }
                _event(
                    db,
                    review,
                    "field",
                    field=field,
                    previous=old,
                    new=updated[field],
                    note=change.note,
                )
            values = source["data"] | {key: value["value"] for key, value in updated.items()}
            FIELD_SCHEMAS[category].model_validate(values)
            if corrected_amounts:
                validate_currency(values, corrected_amounts)
            review.field_reviews = updated
            review.status = (
                "needs_review"
                if any(v["state"] == "unresolved" for v in updated.values())
                else "in_review"
            )
        elif action == "approve":
            current = review_result(document, review)
            if any(item.state in ("unreviewed", "unresolved") for item in current.fields.values()):
                raise HTTPException(
                    409,
                    "Every field must be explicitly confirmed, corrected or cleared; "
                    "unresolved fields block approval.",
                )
            validate_currency(current.effective_values)
            review.status = "approved"
            review.approved_at = now
        elif action == "reopen":
            review.status = (
                "needs_review"
                if any(v["state"] == "unresolved" for v in review.field_reviews.values())
                else "in_review"
            )
        if review.status != "approved":
            review.approved_at = None
        review.updated_at = now
        _event(db, review, action, previous={"status": old_status}, new={"status": review.status})
        db.flush()
        response = review_result(document, review)
        db.commit()
        return response
    except Exception:
        db.rollback()
        raise


def review_history(document_id: UUID, db: Session, limit: int, offset: int) -> ReviewHistory:
    document = locked_document(document_id, db)
    _, current_fingerprint = machine_source(document)
    total = (
        db.scalar(
            select(func.count())
            .select_from(ReviewEvent)
            .where(ReviewEvent.document_id == document_id)
        )
        or 0
    )
    events = db.scalars(
        select(ReviewEvent)
        .where(ReviewEvent.document_id == document_id)
        .order_by(ReviewEvent.id.desc())
        .limit(limit)
        .offset(offset)
    ).all()
    generations = db.scalars(
        select(DocumentReview)
        .where(DocumentReview.document_id == document_id)
        .order_by(DocumentReview.generation.desc())
    ).all()
    return ReviewHistory(
        items=[AuditRead.model_validate(event) for event in events],
        total=total,
        limit=limit,
        offset=offset,
        generations=[
            {
                "review_id": str(row.id),
                "generation": row.generation,
                "revision": row.revision,
                "stored_status": row.status,
                "source_current": row.source_fingerprint == current_fingerprint,
                "source_fingerprint": row.source_fingerprint,
                "machine_snapshot": row.machine_snapshot,
                "field_reviews": row.field_reviews,
            }
            for row in generations
        ],
    )
