"""A consistent extraction response for stored results and failed attempts."""

from datetime import datetime, timezone
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, field_validator


class ExtractionRead(BaseModel):
    document_id: UUID
    status: Literal["uploaded", "processing", "processed", "failed"]
    extracted_text: str | None = None
    method: Literal["digital", "ocr", "mixed"] | None = None
    page_count: int | None = None
    ocr_page_count: int | None = None
    processing_time_seconds: float | None = None
    extracted_at: datetime | None = None
    error: str | None = None
    error_code: str | None = None
    cached: bool = False
    previous_result_available: bool = False

    @field_validator("extracted_at")
    @classmethod
    def timestamp_as_utc(cls, value: datetime | None) -> datetime | None:
        if value is None:
            return None
        if value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc)
