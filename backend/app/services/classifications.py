"""Classify saved text under a row lock, independently of the OCR engine."""

import hashlib
from datetime import datetime, timezone
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.exc import OperationalError, SQLAlchemyError
from sqlalchemy.orm import Session

from backend.app.core.config import Settings
from backend.app.models.document import Document
from backend.app.schemas.classification import ClassificationRead
from backend.app.services.field_state import classification_fingerprint, clear_fields
from ml.artifacts import load_current
from ml.model import ClassificationError, predict


def stored_classification(document: Document, *, cached: bool = True) -> ClassificationRead:
    return ClassificationRead(
        document_id=document.id,
        status=document.classification_status or "not_classified",
        category=document.classification_category,
        candidate_category=document.classification_candidate,
        confidence=document.classification_confidence,
        model_version=document.classification_model_version,
        classified_at=document.classified_at,
        reason=document.classification_reason,
        error=document.classification_error,
        error_code=document.classification_error_code,
        cached=cached and document.classification_status in ("classified", "needs_review"),
    )


def classify_document(
    document_id: UUID,
    db: Session,
    settings: Settings,
    *,
    reprocess: bool = False,
) -> tuple[ClassificationRead, int]:
    try:
        try:
            document = db.scalar(
                select(Document).where(Document.id == document_id).with_for_update(nowait=True)
            )
        except OperationalError as exc:
            if getattr(exc.orig, "sqlstate", None) == "55P03":
                raise HTTPException(
                    409, "This document is already being processed. Try again later."
                ) from exc
            raise
        if document is None:
            raise HTTPException(404, "Document not found.")
        if document.status != "processed" or document.extracted_text is None:
            raise HTTPException(409, "Complete text extraction before classifying this document.")
        source_hash = hashlib.sha256(document.extracted_text.encode("utf-8")).hexdigest()
        previous_success = document.classification_status in ("classified", "needs_review")
        if (
            previous_success
            and document.classification_source_sha256 == source_hash
            and not reprocess
        ):
            response = stored_classification(document)
            db.rollback()
            return response, 200
        try:
            pipeline, metadata = load_current(settings.model_directory)
            threshold = settings.classification_confidence_threshold or metadata["threshold"]
            prediction = predict(pipeline, document.extracted_text, threshold)
        except ClassificationError as exc:
            now = datetime.now(timezone.utc)
            failure = ClassificationRead(
                document_id=document_id,
                status="failed",
                error=exc.message,
                error_code=exc.code,
                classified_at=now,
                previous_result_available=previous_success,
            )
            if previous_success:
                db.rollback()
            else:
                document.classification_status = "failed"
                document.classification_error = exc.message
                document.classification_error_code = exc.code
                document.classified_at = now
                db.commit()
            return failure, exc.http_status
        previous_fingerprint = classification_fingerprint(document)
        document.classification_category = prediction.category
        document.classification_candidate = prediction.candidate_category
        document.classification_confidence = prediction.confidence
        document.classification_status = prediction.status
        document.classification_reason = prediction.reason
        document.classification_model_version = metadata["version"]
        document.classified_at = datetime.now(timezone.utc)
        document.classification_source_sha256 = source_hash
        document.classification_error = None
        document.classification_error_code = None
        if classification_fingerprint(document) != previous_fingerprint:
            clear_fields(document)
        response = stored_classification(document, cached=False)
        db.commit()
        return response, 200
    except (SQLAlchemyError, HTTPException):
        db.rollback()
        raise
