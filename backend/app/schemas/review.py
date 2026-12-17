"""Explicit review actions: reading never confirms values or approves a document."""

import unicodedata
from datetime import datetime, timezone
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, JsonValue, field_validator, model_validator


class StrictRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")


class FieldChange(StrictRequest):
    action: Literal["confirm", "correct", "clear", "unresolved"]
    value: JsonValue = None
    note: str | None = Field(default=None, max_length=1000)

    @model_validator(mode="after")
    def explicit_value(self):
        if self.action != "correct" and "value" in self.model_fields_set:
            raise ValueError(
                "Only a correction accepts value; use clear to explicitly remove a value."
            )
        if self.action == "correct" and self.value is None:
            raise ValueError("A correction needs a value; use clear for null.")
        if self.note and any(unicodedata.category(c).startswith("C") for c in self.note):
            raise ValueError("Notes cannot contain control characters.")
        return self


class ReviewPatch(StrictRequest):
    expected_revision: int = Field(ge=0, strict=True)
    expected_source_fingerprint: str | None = Field(default=None, pattern=r"^[a-f0-9]{64}$")
    changes: dict[str, FieldChange] = Field(default_factory=dict, max_length=30)


class RevisionRequest(StrictRequest):
    expected_revision: int = Field(ge=0, strict=True)


class ReopenRequest(RevisionRequest):
    reset_for_current_source: bool = False


class ReviewedField(BaseModel):
    machine_value: JsonValue
    value: JsonValue
    state: Literal["unreviewed", "confirmed", "corrected", "cleared", "unresolved"]
    note: str | None = None
    updated_at: datetime | None = None
    revision: int | None = None


class ReviewRead(BaseModel):
    document_id: UUID
    review_id: UUID | None = None
    generation: int = 0
    revision: int = 0
    status: Literal["pending_review", "in_review", "needs_review", "approved"]
    stored_status: str | None = None
    stale: bool = False
    source_available: bool = True
    source_fingerprint: str | None = None
    category: str | None
    machine_values: dict[str, JsonValue] | None
    machine_snapshot: dict
    fields: dict[str, ReviewedField]
    reviewed_values: dict[str, JsonValue]
    effective_values: dict[str, JsonValue] | None
    approved_at: datetime | None = None
    reviewer_identity: None = None

    @field_validator("approved_at")
    @classmethod
    def utc(cls, value: datetime | None) -> datetime | None:
        if value is None:
            return None
        return (value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value).astimezone(
            timezone.utc
        )


class AuditRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    document_id: UUID
    review_id: UUID
    revision: int
    action: str
    field: str | None
    previous: dict | None
    new: dict | None
    note: str | None
    created_at: datetime

    @field_validator("created_at")
    @classmethod
    def utc(cls, value: datetime) -> datetime:
        return ReviewRead.utc(value)


class ReviewHistory(BaseModel):
    items: list[AuditRead]
    total: int
    limit: int
    offset: int
    generations: list[dict]
