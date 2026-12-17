"""Dependency fingerprints and invalidation shared by the three processing stages."""

import hashlib
import json

from backend.app.models.document import Document


def source_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def classification_fingerprint(document: Document) -> str:
    # Timestamp changes alone do not change the meaning of a category decision.
    payload = {
        key: getattr(document, key)
        for key in (
            "classification_category",
            "classification_status",
            "classification_model_version",
            "classification_source_sha256",
            "classification_confidence",
            "classification_reason",
        )
    }
    return source_hash(json.dumps(payload, sort_keys=True))


def clear_fields(document: Document) -> None:
    for column in Document.__table__.columns:
        if column.name.startswith("fields_"):
            setattr(document, column.name, None)


def fields_are_current(document: Document) -> bool:
    return (
        document.status == "processed"
        and document.extracted_text is not None
        and document.fields_source_sha256 == source_hash(document.extracted_text)
        and document.fields_classification_fingerprint == classification_fingerprint(document)
    )
