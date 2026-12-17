"""Validate split hashes, annotations and similarity against all old labelled data."""

import hashlib
import json
from difflib import SequenceMatcher

from backend.app.core.config import PROJECT_ROOT
from backend.app.schemas.fields import FIELD_SCHEMAS
from ml.dataset import LABELS, load_dataset
from ml.preprocessing import normalize_for_model

ROOT = PROJECT_ROOT / "datasets/benchmark_v1"


def load_split(name):
    if name not in {"development", "test"}:
        raise ValueError("Unknown benchmark split")
    path = ROOT / (name + ".json")
    expected = json.loads((ROOT / "frozen.json").read_text())[path.name]
    if hashlib.sha256(path.read_bytes()).hexdigest() != expected:
        raise ValueError("Frozen corpus was modified")
    rows = json.loads(path.read_text(encoding="utf-8"))["documents"]
    seen = set()
    for row in rows:
        if row["id"] in seen or row["label"] not in LABELS:
            raise ValueError("Duplicate ID or invalid label")
        seen.add(row["id"])
        schema = FIELD_SCHEMAS.get(row["label"])
        if schema:
            if set(row["ground_truth"]) != set(schema.model_fields):
                raise ValueError("Every field requires an explicit value/null annotation")
            schema.model_validate(row["ground_truth"])
        elif row["ground_truth"] is not None:
            raise ValueError("Unsupported category must not invent fields")
    return rows


def leakage_audit():
    dev, test = load_split("development"), load_split("test")
    old = load_dataset()
    for name in ("development", "test"):
        old.extend(
            json.loads(
                (PROJECT_ROOT / f"datasets/field_extraction/{name}.json").read_text(
                    encoding="utf-8"
                )
            )["documents"]
        )
    assert not {r["group"] for r in dev} & {r["group"] for r in test}
    old_texts = [normalize_for_model(r["text"]) for r in old]
    matches = []
    for row in dev + test:
        text = normalize_for_model(row["text"])
        similarity = max(SequenceMatcher(None, text, previous).ratio() for previous in old_texts)
        if text in old_texts or similarity >= 0.90:
            raise ValueError(f"Duplicate/near-duplicate old source: {row['id']}")
        matches.append({"id": row["id"], "max_old_sequence_similarity": similarity})
    return {
        "exact_duplicates": 0,
        "old_similarity_rejection_threshold": 0.90,
        "groups_disjoint": True,
        "similarities": matches,
        "limitation": (
            "Lexical similarity/group IDs cannot prove independent authorship "
            "or representative real-world sampling"
        ),
    }
