"""Uploaded document metadata. File contents stay on the local filesystem."""

import uuid
from datetime import datetime

from sqlalchemy import JSON, DateTime, Float, ForeignKey, Integer, String, Text, Uuid, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from backend.app.db.base import Base


class Document(Base):
    __tablename__ = "documents"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    owner_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"), index=True)
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    original_filename: Mapped[str] = mapped_column(String(255))
    content_type: Mapped[str] = mapped_column(String(100))
    file_size: Mapped[int] = mapped_column(Integer)
    # Relative to UPLOADS_DIR, so moving storage does not invalidate metadata.
    stored_path: Mapped[str] = mapped_column(String(512), unique=True)
    status: Mapped[str] = mapped_column(String(30), default="uploaded", server_default="uploaded")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True
    )
    extracted_text: Mapped[str | None] = mapped_column(Text)
    extraction_method: Mapped[str | None] = mapped_column(String(10))
    page_count: Mapped[int | None] = mapped_column(Integer)
    ocr_page_count: Mapped[int | None] = mapped_column(Integer)
    processing_time_seconds: Mapped[float | None] = mapped_column(Float)
    extracted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    extraction_error: Mapped[str | None] = mapped_column(String(512))
    extraction_error_code: Mapped[str | None] = mapped_column(String(40))
    # Classification is a separate operation; it never changes OCR status or text.
    classification_category: Mapped[str | None] = mapped_column(String(20))
    classification_candidate: Mapped[str | None] = mapped_column(String(20))
    classification_confidence: Mapped[float | None] = mapped_column(Float)
    classification_status: Mapped[str | None] = mapped_column(String(20))
    classification_model_version: Mapped[str | None] = mapped_column(String(64))
    classified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    classification_reason: Mapped[str | None] = mapped_column(String(40))
    classification_error: Mapped[str | None] = mapped_column(String(512))
    classification_error_code: Mapped[str | None] = mapped_column(String(40))
    classification_source_sha256: Mapped[str | None] = mapped_column(String(64))
    # JSONB in PostgreSQL; JSON in isolated SQLite migration/unit-test resources.
    fields_status: Mapped[str | None] = mapped_column(String(20))
    fields_category: Mapped[str | None] = mapped_column(String(20))
    fields_payload: Mapped[dict | None] = mapped_column(JSON().with_variant(JSONB(), "postgresql"))
    fields_extracted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    fields_extractor_version: Mapped[str | None] = mapped_column(String(40))
    fields_processing_time_seconds: Mapped[float | None] = mapped_column(Float)
    fields_source_sha256: Mapped[str | None] = mapped_column(String(64))
    fields_classification_fingerprint: Mapped[str | None] = mapped_column(String(64))
    fields_error: Mapped[str | None] = mapped_column(String(512))
    fields_error_code: Mapped[str | None] = mapped_column(String(40))
