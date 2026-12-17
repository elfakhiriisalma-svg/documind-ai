"""Public document metadata and pagination responses."""

from datetime import datetime, timezone
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator


class DocumentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    original_filename: str
    content_type: str
    file_size: int
    stored_path: str = Field(description="Filename relative to the configured uploads directory")
    status: Literal["uploaded", "processing", "processed", "failed"]
    created_at: datetime
    classification_category: str | None = None
    classification_status: str | None = None

    @field_validator("created_at")
    @classmethod
    def timestamp_as_utc(cls, value: datetime) -> datetime:
        # PostgreSQL returns aware timestamps. SQLite test resources return naive UTC.
        if value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc)


class DocumentPage(BaseModel):
    items: list[DocumentRead]
    total: int
    limit: int
    offset: int
