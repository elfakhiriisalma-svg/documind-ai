"""Coordinate file storage and the metadata transaction."""

import logging
from pathlib import Path
from uuid import uuid4

from fastapi import HTTPException, UploadFile
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from backend.app.core.config import Settings
from backend.app.models.document import Document
from backend.app.schemas.document import DocumentRead
from backend.app.services.file_validation import MAX_FILE_SIZE, validate_document
from backend.app.services.identity import audit

logger = logging.getLogger(__name__)


def remove_upload(path: Path) -> bool:
    """Best-effort cleanup with an observable failure rather than a false promise."""
    try:
        path.unlink(missing_ok=True)
        return True
    except OSError:
        logger.error("Could not clean up upload %s; operator cleanup is required.", path.name)
        return False


def save_document(
    file: UploadFile, db: Session, settings: Settings, *, commit: bool = True
) -> DocumentRead:
    # This service runs inside a synchronous route's worker thread.
    content = file.file.read(MAX_FILE_SIZE + 1)
    name, content_type, suffix = validate_document(
        file.filename, content, max_image_pixels=settings.max_image_pixels
    )
    document_id = uuid4()
    stored_path = f"{document_id}{suffix}"
    destination = settings.upload_directory / stored_path
    created = False
    try:
        settings.upload_directory.mkdir(parents=True, exist_ok=True)
        # Exclusive creation protects existing files even in the unlikely event of a UUID collision.
        with destination.open("xb") as handle:
            created = True
            handle.write(content)
    except OSError as exc:
        if created:
            remove_upload(destination)
        raise HTTPException(
            500, "Could not store the upload. Check disk space and permissions."
        ) from exc

    document = Document(
        id=document_id,
        owner_id=db.info.get("owner_id"),
        original_filename=name,
        content_type=content_type,
        file_size=len(content),
        stored_path=stored_path,
        status="uploaded",
    )
    try:
        db.add(document)
        if db.info.get("actor_id"):
            audit(db, db.info["actor_id"], "document_uploaded", document_id)
        db.flush()
        db.refresh(document)
        # Serialize before committing: no post-commit query can incorrectly trigger file deletion.
        result = DocumentRead.model_validate(document)
        if commit:
            db.commit()
    except SQLAlchemyError as exc:
        try:
            db.rollback()
        except SQLAlchemyError:
            logger.error("Database rollback failed during an upload.")
        cleaned = remove_upload(destination)
        detail = (
            "Upload persistence failed; success was not confirmed. "
            "Check PostgreSQL connectivity and apply Alembic migrations."
        )
        if not cleaned:
            detail += " File cleanup also failed; contact the operator."
        raise HTTPException(503, detail) from exc
    return result
