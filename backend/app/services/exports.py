"""Backend-only JSON/CSV exports with explicit provenance and approval semantics."""

import csv
import json
import unicodedata
from datetime import datetime, timezone
from io import StringIO
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy.orm import Session

from backend.app.schemas.export import DocumentExport
from backend.app.services.field_extraction import MONEY_FIELDS
from backend.app.services.reviews import (
    latest_review,
    locked_document,
    machine_source,
    review_result,
)


def document_export(document_id: UUID, db: Session, *, approved: bool = False) -> DocumentExport:
    document = locked_document(document_id, db)
    snapshot, _ = machine_source(document)
    if snapshot is None:
        raise HTTPException(
            409, "Current supported structured extraction is required before exporting."
        )
    review = review_result(document, latest_review(document_id, db))
    verified = review.status == "approved" and not review.stale
    if approved and not verified:
        raise HTTPException(
            409, "A current explicitly approved review is required for an approved export."
        )
    basis = (
        "human_approved"
        if verified
        else "review_draft"
        if review.review_id and not review.stale
        else "machine"
    )
    provenance = {}
    for field, value in review.machine_values.items():
        state = review.fields.get(field) if not review.stale else None
        origin = (
            "machine" if state is None or state.state == "unreviewed" else "human_" + state.state
        )
        provenance[field] = {
            "origin": origin,
            "machine_value": value,
            "state": state.state if state else "unreviewed",
            "review_revision": state.revision if state else None,
            "evidence": [
                item
                for item in snapshot["evidence"]
                if item["field"] == field or item["field"].startswith(field + ".")
            ],
        }
    return DocumentExport(
        document={
            "id": str(document.id),
            "category": snapshot["category"],
            "original_filename": document.original_filename,
        },
        extraction={
            key: snapshot[key]
            for key in (
                "extracted_at",
                "extractor_version",
                "model_version",
                "source_text_sha256",
                "classification_fingerprint",
                "missing_fields",
                "review_issues",
            )
        },
        machine_fields=review.machine_values,
        reviewed_fields=review.reviewed_values,
        review_source_machine_fields=review.machine_snapshot["data"],
        effective_fields=review.effective_values,
        value_basis=basis,
        reviewed_fields_scope="stale_previous_source" if review.stale else "current_source",
        review={
            "status": review.status,
            "stored_status": review.stored_status,
            "revision": review.revision,
            "generation": review.generation,
            "stale": review.stale,
            "approved_at": review.approved_at.isoformat() if review.approved_at else None,
            "reviewer_identity": None,
        },
        provenance=provenance,
        exported_at=datetime.now(timezone.utc),
    )


def csv_cell(value, *, money: bool = False) -> str:
    if value is None:
        return ""  # CSV has no null type; schema/null semantics are retained in JSON.
    text = (
        json.dumps(value, ensure_ascii=False, separators=(",", ":"))
        if isinstance(value, (dict, list))
        else str(value)
    )
    folded = unicodedata.normalize("NFKC", text)
    probe = folded.lstrip()
    while probe and unicodedata.category(probe[0]).startswith("C"):
        probe = probe[1:].lstrip()
    # Tab inside a quoted cell forces text for amounts and formula prefixes in Excel.
    # The prefix is part of CSV data, documented for programmatic consumers.
    if money or probe.startswith(("=", "+", "-", "@")):
        return "\t" + text
    if text.startswith(("\t", "\r", "\n")):
        return "'" + text
    return text


def export_csv(payload: DocumentExport) -> bytes:
    fields = list(payload.effective_fields)
    metadata = {
        "document_id": payload.document["id"],
        "category": payload.document["category"],
        "original_filename": payload.document["original_filename"],
        "value_basis": payload.value_basis,
        "review_status": payload.review["status"],
        "review_stale": str(payload.review["stale"]).lower(),
        "review_revision": payload.review["revision"],
        "exported_at": payload.exported_at.isoformat(),
    }
    row = {key: csv_cell(value) for key, value in metadata.items()}
    row.update(
        {
            field: csv_cell(payload.effective_fields[field], money=field in MONEY_FIELDS)
            for field in fields
        }
    )
    row.update(
        {field + "__source": csv_cell(payload.provenance[field]["origin"]) for field in fields}
    )
    output = StringIO(newline="")
    writer = csv.DictWriter(
        output, fieldnames=list(row), quoting=csv.QUOTE_ALL, lineterminator="\r\n"
    )
    writer.writeheader()
    writer.writerow(row)
    return output.getvalue().encode("utf-8-sig")
