"""Persist extraction results while protecting source files and previous successes."""

import time
from datetime import datetime, timezone
from pathlib import Path
from threading import Lock
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.exc import OperationalError, SQLAlchemyError
from sqlalchemy.orm import Session

from backend.app.core.config import Settings
from backend.app.models.document import Document
from backend.app.schemas.extraction import ExtractionRead
from backend.app.services.field_state import clear_fields
from backend.app.services.text_extraction import ExtractionError, extract_text

# PyMuPDF must not run concurrently in multiple threads. One extraction per API
# process also bounds image memory; PostgreSQL locks cover multiple API processes.
processing_slot = Lock()


def stored_result(document: Document, *, cached: bool = True) -> ExtractionRead:
    return ExtractionRead(
        document_id=document.id,
        status=document.status,
        extracted_text=document.extracted_text,
        method=document.extraction_method,
        page_count=document.page_count,
        ocr_page_count=document.ocr_page_count,
        processing_time_seconds=document.processing_time_seconds,
        extracted_at=document.extracted_at,
        error=document.extraction_error,
        error_code=document.extraction_error_code,
        cached=cached and document.status == "processed",
    )


def safe_source_path(document: Document, settings: Settings) -> Path:
    root = settings.upload_directory
    relative = document.stored_path
    # Metadata is not automatically trusted: reject foreign paths, including Windows paths on Unix.
    if (
        not relative
        or "/" in relative
        or "\\" in relative
        or ":" in relative
        or relative in (".", "..")
    ):
        raise ExtractionError("unsafe_path", "The stored document path is invalid.")
    try:
        path = (root / relative).resolve()
    except (OSError, ValueError) as exc:
        raise ExtractionError("unsafe_path", "The stored document path is invalid.") from exc
    if path.parent != root:
        raise ExtractionError(
            "unsafe_path", "The stored document path escapes the upload directory."
        )
    return path


def process_document(
    document_id: UUID, db: Session, settings: Settings, *, reprocess: bool = False
) -> tuple[ExtractionRead, int]:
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
        previous_success = document.status == "processed" and document.extracted_text is not None
        if previous_success and not reprocess:
            response = stored_result(document)
            db.rollback()  # Release the row lock without changing the cached record.
            return response, 200
        if not processing_slot.acquire(blocking=False):
            raise HTTPException(
                429, "Extraction capacity is busy. Try again after the current request."
            )
        started = time.monotonic()
        try:
            document.status = "processing"
            db.flush()
            try:
                result = extract_text(
                    safe_source_path(document, settings), document.content_type, settings
                )
            except ExtractionError as exc:
                duration = time.monotonic() - started
                attempted_at = datetime.now(timezone.utc)
                failure = ExtractionRead(
                    document_id=document_id,
                    status="failed",
                    processing_time_seconds=duration,
                    extracted_at=attempted_at,
                    error=exc.message,
                    error_code=exc.code,
                    previous_result_available=previous_success,
                )
                if previous_success:
                    # Roll back processing status; retain every successful result field.
                    db.rollback()
                else:
                    document.status = "failed"
                    document.processing_time_seconds = duration
                    document.extracted_at = attempted_at
                    document.extraction_error = exc.message
                    document.extraction_error_code = exc.code
                    db.commit()
                return failure, exc.http_status
            if document.extracted_text != result.text:
                clear_fields(document)
                # A classification describes specific text. Invalidate it only after a
                # successful extraction actually changes that text, in the same transaction.
                for field in Document.__table__.columns.keys():
                    if field.startswith("classification_") or field == "classified_at":
                        setattr(document, field, None)
            document.status = "processed"
            document.extracted_text = result.text
            document.extraction_method = result.method
            document.page_count = result.page_count
            document.ocr_page_count = result.ocr_page_count
            document.processing_time_seconds = time.monotonic() - started
            document.extracted_at = datetime.now(timezone.utc)
            document.extraction_error = None
            document.extraction_error_code = None
            response = stored_result(document, cached=False)
            db.commit()
            return response, 200
        finally:
            processing_slot.release()
    except (SQLAlchemyError, HTTPException):
        db.rollback()
        raise
