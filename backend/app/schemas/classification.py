"""Prediction, abstention and sanitized failure metadata."""

from datetime import datetime, timezone
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, field_validator

Category = Literal["invoice", "contract", "certificate", "form", "other", "unknown"]


class ClassificationRead(BaseModel):
    document_id: UUID
    status: Literal["not_classified", "classified", "needs_review", "failed"]
    category: Category | None = None
    candidate_category: Category | None = None
    confidence: float | None = Field(
        default=None,
        ge=0,
        le=1,
        description="Uncalibrated model estimate, not a guarantee of correctness",
    )
    model_version: str | None = None
    classified_at: datetime | None = None
    reason: str | None = None
    error: str | None = None
    error_code: str | None = None
    cached: bool = False
    previous_result_available: bool = False

    @field_validator("classified_at")
    @classmethod
    def timestamp_as_utc(cls, value: datetime | None) -> datetime | None:
        if value is None:
            return None
        return (value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value).astimezone(
            timezone.utc
        )
