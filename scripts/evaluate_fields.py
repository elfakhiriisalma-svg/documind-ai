"""Measure field extraction against frozen, explicitly synthetic annotations."""

import argparse
import hashlib
import json
import time
from collections import Counter
from decimal import Decimal
from pathlib import Path

from backend.app.core.config import PROJECT_ROOT
from backend.app.schemas.fields import FIELD_SCHEMAS
from backend.app.services.field_extraction import EXTRACTOR_VERSION, MONEY_FIELDS, extract_fields


def load_examples(path: Path) -> list[dict]:
    content = json.loads(path.read_text(encoding="utf-8"))
    rows = content["documents"]
    identifiers, texts = set(), set()
    for row in rows:
        if not isinstance(row.get("text"), str) or row["id"] in identifiers or row["text"] in texts:
            raise ValueError("Invalid or duplicated evaluation example.")
        if row["category"] not in (*FIELD_SCHEMAS, "other", "unknown"):
            raise ValueError("Unsupported evaluation category.")
        schema = FIELD_SCHEMAS.get(row["category"])
        if schema:
            if not isinstance(row["ground_truth"], dict) or set(row["ground_truth"]) != set(
                schema.model_fields
            ):
                raise ValueError(
                    "Every applicable field needs an explicit annotation, including null."
                )
            schema.model_validate(row["ground_truth"])
        elif row["ground_truth"] is not None:
            raise ValueError("Unsupported/review categories cannot have specialized ground truth.")
        identifiers.add(row["id"])
        texts.add(row["text"])
    return rows


def comparable(field: str, value):
    # Decimal equivalence ignores insignificant trailing zeros, never approximate floats.
    if value is not None and field in MONEY_FIELDS:
        return Decimal(value)
    return value


def count_fields(expected: dict, actual: dict) -> dict:
    counts = Counter(tp=0, fp=0, fn=0, tn=0, slots=0, exact=0, absent=0)
    errors = []
    for field, value in expected.items():
        predicted = actual.get(field)
        equal = comparable(field, value) == comparable(field, predicted)
        counts["slots"] += 1
        counts["exact"] += int(equal)
        counts["absent"] += int(value is None)
        if value is None and predicted is None:
            counts["tn"] += 1
        elif equal:
            counts["tp"] += 1
        else:
            counts["fp"] += int(predicted is not None)
            counts["fn"] += int(value is not None)
            errors.append({"field": field, "expected": value, "actual": predicted})
    return {"counts": dict(counts), "errors": errors}


def summarize(counts: Counter) -> dict:
    tp, fp, fn = (counts[name] for name in ("tp", "fp", "fn"))
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    return dict(
        counts,
        precision=precision,
        recall=recall,
        f1=2 * precision * recall / (precision + recall) if precision + recall else 0.0,
        exact_match_accuracy=counts["exact"] / counts["slots"] if counts["slots"] else None,
        missing_field_accuracy=counts["tn"] / counts["absent"] if counts["absent"] else None,
    )


def evaluate(dataset: Path, output: Path | None = None) -> dict:
    rows = load_examples(dataset)
    grouped = {category: Counter() for category in FIELD_SCHEMAS}
    durations = {category: [] for category in (*FIELD_SCHEMAS, "other", "unknown")}
    cases = []
    for row in rows:
        started = time.perf_counter()
        payload = extract_fields(row["text"], row["category"], row["classification_status"])
        elapsed = time.perf_counter() - started
        actual = payload.model_dump(mode="json")
        durations[row["category"]].append(elapsed)
        errors = []
        if row["ground_truth"] is not None:
            comparison = count_fields(row["ground_truth"], actual["data"] or {})
            grouped[row["category"]].update(comparison["counts"])
            errors = comparison["errors"]
        cases.append(dict(row, result=actual, duration_seconds=elapsed, errors=errors))
    total = Counter()
    for counts in grouped.values():
        total.update(counts)
    report = {
        "extractor_version": EXTRACTOR_VERSION,
        "dataset": str(dataset.relative_to(PROJECT_ROOT))
        if dataset.is_relative_to(PROJECT_ROOT)
        else dataset.name,
        "dataset_sha256": hashlib.sha256(dataset.read_bytes()).hexdigest(),
        "source": "SYNTHETIC; does not demonstrate real-world extraction accuracy",
        "documents": len(rows),
        "category_distribution": dict(Counter(row["category"] for row in rows)),
        "schema_documents": sum(row["category"] in FIELD_SCHEMAS for row in rows),
        "metric_definition": (
            "Exact top-level schema fields; lists/dictionaries require whole-field matches. "
            "Expected nulls count only as TN, never TP. Wrong values count as FP and FN. "
            "ISO dates, Decimal-equivalent money, case/accent-sensitive strings; no fuzzy matching."
        ),
        "overall": summarize(total),
        "per_category": {
            category: dict(
                summarize(counts),
                documents=len(durations[category]),
                duration_seconds=sum(durations[category]),
            )
            for category, counts in grouped.items()
        },
        "duration_seconds": sum(sum(values) for values in durations.values()),
        "policy_checks": [
            {
                "id": case["id"],
                "category": case["category"],
                "no_specialized_data": case["result"]["data"] is None,
                "review_required": case["result"]["review_required"],
            }
            for case in cases
            if case["category"] not in FIELD_SCHEMAS
        ],
        "cases": cases,
    }
    if output:
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--split", choices=("development", "test"), default="test")
    args = parser.parse_args()
    measured = evaluate(
        PROJECT_ROOT / f"datasets/field_extraction/{args.split}.json",
        PROJECT_ROOT / f"docs/field-extraction-{args.split}-evaluation.json",
    )
    print(
        json.dumps(
            {
                key: measured[key]
                for key in ("documents", "overall", "per_category", "duration_seconds")
            },
            indent=2,
        )
    )
