"""Offline training, group-held-out evaluation, and local artifact publication."""

import argparse
import hashlib
import json
import os
import platform
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

import skops.io as sio
from sklearn.dummy import DummyClassifier
from sklearn.metrics import accuracy_score, classification_report, confusion_matrix

from ml.artifacts import dependency_versions
from ml.dataset import DEFAULT_DATASET, LABELS, ROOT, load_dataset, split_groups
from ml.model import MIN_COVERAGE, MIN_MARGIN, PREPROCESSING_VERSION, build_pipeline, predict


def choose_threshold(pipeline, validation: list[dict], unknowns: list[str]) -> tuple[float, list]:
    """Balance known correct acceptance and unknown rejection on validation ONLY."""
    candidates = []
    for threshold in (0.35, 0.40, 0.45, 0.50, 0.55, 0.60, 0.65, 0.70, 0.75, 0.80):
        known = [predict(pipeline, row["text"], threshold) for row in validation]
        probes = [predict(pipeline, text, threshold) for text in unknowns]
        correct = sum(p.category == row["label"] for p, row in zip(known, validation, strict=True))
        rejected = sum(p.status == "needs_review" for p in probes)
        score = (correct / len(known) + rejected / len(probes)) / 2
        candidates.append(
            {
                "threshold": threshold,
                "balanced_utility": score,
                "known_correct_accepted": correct,
                "unknown_rejected": rejected,
            }
        )
    # Higher threshold breaks equal scores, a documented conservative preference.
    selected = max(candidates, key=lambda row: (row["balanced_utility"], row["threshold"]))
    return selected["threshold"], candidates


def train(
    dataset: Path = DEFAULT_DATASET,
    output: Path = ROOT / "models",
    report_path: Path | None = ROOT / "docs" / "classification-evaluation.json",
    seed: int = 42,
) -> dict:
    records = load_dataset(dataset)
    partitions = split_groups(records, seed)
    training, validation, test = (partitions[name] for name in ("train", "validation", "test"))
    challenges = json.loads(
        (ROOT / "datasets/abstention_challenges.json").read_text(encoding="utf-8")
    )
    pipeline = build_pipeline()
    pipeline.fit([r["text"] for r in training], [r["label"] for r in training])
    threshold, selection = choose_threshold(pipeline, validation, challenges["validation"])
    # Final test is accessed only after the model and decision policy are fixed.
    truth = [r["label"] for r in test]
    texts = [r["text"] for r in test]
    predicted = pipeline.predict(texts).tolist()
    baseline = DummyClassifier(strategy="most_frequent", random_state=seed)
    baseline.fit([[0]] * len(training), [r["label"] for r in training])
    dummy = baseline.predict([[0]] * len(test))
    selective = [predict(pipeline, text, threshold) for text in texts]
    accepted = [
        (row, p) for row, p in zip(test, selective, strict=True) if p.status == "classified"
    ]
    payload = sio.dumps(pipeline)
    identity = json.dumps(
        {
            "dataset_sha256": hashlib.sha256(dataset.read_bytes()).hexdigest(),
            "seed": seed,
            "threshold": threshold,
            "preprocessing": PREPROCESSING_VERSION,
            "dependencies": dependency_versions(),
            "pipeline": str(pipeline),
        },
        sort_keys=True,
    )
    version = "tfidf-lr-" + hashlib.sha256(identity.encode() + payload).hexdigest()[:16]
    # A unique new directory avoids modifying an artifact being used by an API process.
    directory = output / version
    directory.mkdir(parents=True, exist_ok=True)
    metadata = {
        "version": version,
        "trained_at": datetime.now(timezone.utc).isoformat(),
        "dependencies": dependency_versions(),
        "python": platform.python_version(),
        "preprocessing_version": PREPROCESSING_VERSION,
        "threshold": threshold,
        "minimum_margin": MIN_MARGIN,
        "minimum_vocabulary_coverage": MIN_COVERAGE,
        "dataset_sha256": hashlib.sha256(dataset.read_bytes()).hexdigest(),
        "seed": seed,
        "source": "SYNTHETIC proof-of-concept; not real-world accuracy evidence",
    }
    report = {
        "metadata": metadata,
        "partitions": {
            name: {
                "size": len(rows),
                "distribution": dict(Counter(row["label"] for row in rows)),
                "groups": sorted({row["group"] for row in rows}),
                "ids": [row["id"] for row in rows],
            }
            for name, rows in partitions.items()
        },
        "accuracy": accuracy_score(truth, predicted),
        "classification_report": classification_report(
            truth, predicted, labels=list(LABELS), output_dict=True, zero_division=0
        ),
        "confusion_matrix": confusion_matrix(truth, predicted, labels=list(LABELS)).tolist(),
        "confusion_matrix_labels": list(LABELS),
        "dummy_accuracy": accuracy_score(truth, dummy),
        "dummy_macro_f1": classification_report(
            truth, dummy, labels=list(LABELS), output_dict=True, zero_division=0
        )["macro avg"]["f1-score"],
        "threshold_selection": {
            "objective": "mean(known correct acceptance, unknown rejection)",
            "validation_unknown_count": len(challenges["validation"]),
            "candidates": selection,
        },
        "selective": {
            "accepted": len(accepted),
            "total": len(test),
            "coverage": len(accepted) / len(test),
            "accepted_accuracy": sum(r["label"] == p.category for r, p in accepted) / len(accepted)
            if accepted
            else None,
        },
        "held_out_predictions": [
            dict(row, raw_prediction=raw, **p.__dict__)
            for row, raw, p in zip(test, predicted, selective, strict=True)
        ],
        "unknown_test": [
            {"text": text, **predict(pipeline, text, threshold).__dict__}
            for text in challenges["test"]
        ],
    }
    model_path = directory / "pipeline.skops"
    # Re-running the same deterministic model is allowed; only this trainer writes artifacts.
    model_path.write_bytes(payload)
    metadata_bytes = json.dumps(metadata, indent=2, ensure_ascii=False).encode("utf-8")
    (directory / "metadata.json").write_bytes(metadata_bytes)
    report_text = json.dumps(report, indent=2, ensure_ascii=False)
    (directory / "evaluation.json").write_text(report_text, encoding="utf-8")
    manifest = {
        "version": version,
        "model_sha256": hashlib.sha256(payload).hexdigest(),
        "metadata_sha256": hashlib.sha256(metadata_bytes).hexdigest(),
    }
    temporary = output / f"{uuid4().hex}.tmp"
    temporary.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    os.replace(temporary, output / "current.json")
    if report_path is not None:
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text(report_text, encoding="utf-8")
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", type=Path, default=DEFAULT_DATASET)
    parser.add_argument("--output", type=Path, default=ROOT / "models")
    parser.add_argument("--report", type=Path, default=ROOT / "docs/classification-evaluation.json")
    args = parser.parse_args()
    report = train(args.dataset, args.output, args.report)
    print(
        json.dumps(
            {
                key: report[key]
                for key in ("accuracy", "dummy_accuracy", "selective", "confusion_matrix")
            },
            indent=2,
        )
    )
    print(f"Model: {report['metadata']['version']}; threshold: {report['metadata']['threshold']}")


if __name__ == "__main__":
    main()
