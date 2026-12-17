"""Transactional structured extraction; no OCR, classification or training calls."""

import time
from datetime import datetime, timezone
from uuid import UUID

from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.exc import OperationalError, SQLAlchemyError
from sqlalchemy.orm import Session

from backend.app.models.document import Document
from backend.app.schemas.fields import FieldsRead
from backend.app.services.field_extraction import (
    EXTRACTOR_VERSION,
    FieldExtractionError,
    extract_fields,
)
from backend.app.services.field_state import (
    classification_fingerprint,
    fields_are_current,
    source_hash,
)

VALID_RESULTS = {"extracted", "needs_review", "unsupported"}


def stored_fields(document: Document, *, cached: bool = True) -> FieldsRead:
    if document.fields_status in VALID_RESULTS and not fields_are_current(document):
        # Defense against externally modified rows as well as normal stage invalidation.
        return FieldsRead(document_id=document.id, status="not_extracted")
    return FieldsRead(
        document_id=document.id,
        status=document.fields_status or "not_extracted",
        category=document.fields_category,
        extractor_version=document.fields_extractor_version,
        extracted_at=document.fields_extracted_at,
        processing_time_seconds=document.fields_processing_time_seconds,
        error=document.fields_error,
        error_code=document.fields_error_code,
        cached=cached and document.fields_status in VALID_RESULTS,
        **(document.fields_payload or {}),
    )


def process_fields(
    document_id: UUID, db: Session, *, reprocess: bool = False
) -> tuple[FieldsRead, int]:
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
            raise HTTPException(
                409, "Complete text extraction before extracting structured information."
            )
        if document.classification_status not in ("classified", "needs_review"):
            raise HTTPException(
                409, "Complete document classification before extracting structured information."
            )
        digest = source_hash(document.extracted_text)
        if document.classification_source_sha256 != digest:
            raise HTTPException(
                409, "Saved classification is stale. Classify the current text first."
            )
        previous_success = document.fields_status in VALID_RESULTS and fields_are_current(document)
        if previous_success and not reprocess:
            response = stored_fields(document)
            db.rollback()
            return response, 200
        started = time.monotonic()
        now = datetime.now(timezone.utc)
        category = document.classification_category or "unknown"
        try:
            payload = extract_fields(
                document.extracted_text, category, document.classification_status
            )
        except Exception as exc:
            # Known resource failures retain their useful code; unexpected errors are sanitized.
            failure = (
                exc
                if isinstance(exc, FieldExtractionError)
                else FieldExtractionError(
                    "field_processing_error",
                    "Structured extraction failed. Inspect the configuration and retry.",
                    503,
                )
            )
            response = FieldsRead(
                document_id=document_id,
                status="failed",
                category=category,
                error=failure.message,
                error_code=failure.code,
                extracted_at=now,
                processing_time_seconds=time.monotonic() - started,
                previous_result_available=previous_success,
            )
            if previous_success:
                db.rollback()
            else:
                document.fields_status = "failed"
                document.fields_category = category
                document.fields_payload = None
                document.fields_extracted_at = now
                document.fields_extractor_version = EXTRACTOR_VERSION
                document.fields_processing_time_seconds = response.processing_time_seconds
                document.fields_error, document.fields_error_code = failure.message, failure.code
                db.commit()
            return response, failure.http_status
        document.fields_status = (
            "needs_review"
            if payload.review_required
            else "unsupported"
            if category not in ("invoice", "contract", "certificate", "form")
            else "extracted"
        )
        document.fields_category = category
        # mode=json serializes dates/Decimals losslessly as ISO strings / decimal strings.
        document.fields_payload = payload.model_dump(mode="json")
        document.fields_source_sha256 = digest
        document.fields_classification_fingerprint = classification_fingerprint(document)
        document.fields_extracted_at = now
        document.fields_extractor_version = EXTRACTOR_VERSION
        document.fields_processing_time_seconds = time.monotonic() - started
        document.fields_error = document.fields_error_code = None
        response = stored_fields(document, cached=False)
        db.commit()
        return response, 200
    except (SQLAlchemyError, HTTPException, ValidationError):
        db.rollback()
        raise
