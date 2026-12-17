"""Validate the authored dataset and split whole template families, per category."""

import json
import random
from collections import Counter, defaultdict
from pathlib import Path

from ml.preprocessing import normalize_for_model

LABELS = ("invoice", "contract", "certificate", "form", "other")
ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DATASET = ROOT / "datasets" / "synthetic_documents.jsonl"


def load_dataset(path: Path = DEFAULT_DATASET) -> list[dict]:
    records = []
    ids, texts, groups = set(), set(), {}
    for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        try:
            row = json.loads(line)
            if not isinstance(row, dict) or not all(
                isinstance(row.get(key), str) and row[key].strip()
                for key in ("id", "text", "label", "group", "language")
            ):
                raise ValueError("Missing nonempty string fields.")
            if row["label"] not in LABELS or row["language"] not in ("en", "fr"):
                raise ValueError("Unsupported label or language.")
            normalized = normalize_for_model(row["text"])
            if len(normalized) < 25 or row["id"] in ids or normalized in texts:
                raise ValueError("Duplicate ID/text or insufficient text.")
            if row["group"] in groups and groups[row["group"]] != row["label"]:
                raise ValueError("A template group cannot span labels.")
            ids.add(row["id"])
            texts.add(normalized)
            groups[row["group"]] = row["label"]
            records.append(row)
        except (ValueError, TypeError) as exc:
            raise ValueError(f"Invalid dataset row {line_number}: {exc}") from exc
    if set(Counter(row["label"] for row in records)) != set(LABELS):
        raise ValueError("Dataset must include all five categories.")
    return records


def split_groups(records: list[dict], seed: int = 42) -> dict[str, list[dict]]:
    """Approximately 2/3 training, 1/6 validation, 1/6 test, within each class.

    No template family appears in two partitions. The final test partition is
    never used to select the model or abstention threshold.
    """
    result = {name: [] for name in ("train", "validation", "test")}
    rng = random.Random(seed)
    for label in LABELS:
        grouped = defaultdict(list)
        for row in records:
            if row["label"] == label:
                grouped[row["group"]].append(row)
        names = sorted(grouped)
        if len(names) < 6:
            raise ValueError("At least six independent template groups per class are required.")
        rng.shuffle(names)
        held_out = max(1, len(names) // 6)
        for index, name in enumerate(names):
            partition = (
                "test" if index < held_out else "validation" if index < held_out * 2 else "train"
            )
            result[partition].extend(grouped[name])
    return result
