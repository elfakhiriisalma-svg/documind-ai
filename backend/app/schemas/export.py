"""Stable per-document export envelope; no storage paths or secrets."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, JsonValue


class DocumentExport(BaseModel):
    schema_version: Literal["documind.export.v1"] = "documind.export.v1"
    document: dict[str, JsonValue]
    extraction: dict[str, JsonValue]
    machine_fields: dict[str, JsonValue]
    reviewed_fields: dict[str, JsonValue]
    review_source_machine_fields: dict[str, JsonValue]
    effective_fields: dict[str, JsonValue]
    value_basis: Literal["machine", "review_draft", "human_approved"]
    reviewed_fields_scope: Literal["current_source", "stale_previous_source"]
    review: dict[str, JsonValue]
    provenance: dict[str, dict[str, JsonValue]]
    exported_at: datetime
