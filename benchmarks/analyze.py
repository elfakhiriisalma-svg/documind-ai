"""Derive failure analysis from recorded observations; no evaluation-set tuning."""

import json
from collections import Counter

from sklearn.dummy import DummyClassifier
from sklearn.metrics import classification_report, confusion_matrix

from backend.app.core.config import PROJECT_ROOT
from ml.dataset import LABELS, load_dataset, split_groups


def main():
    report = json.loads((PROJECT_ROOT / "docs/benchmark-results.json").read_text())
    result = {}
    for condition, observations in report["observations"].items():
        rows = {}
        for row in observations:
            rows.setdefault(row["id"], row)
        rows = list(rows.values())
        expected = [r["expected"] for r in rows]
        actual = [r["pipeline_prediction"]["category"] for r in rows]
        labels = list(LABELS)
        matrix_labels = labels + ["unknown"]
        result[condition] = {
            "pipeline_classification": classification_report(
                expected, actual, labels=labels, output_dict=True, zero_division=0
            ),
            "matrix_labels": matrix_labels,
            "pipeline_confusion_matrix": confusion_matrix(
                expected, actual, labels=matrix_labels
            ).tolist(),
            "pipeline_coverage": sum(p != "unknown" for p in actual) / len(rows),
            "classification_failures": [
                {"id": r["id"], "expected": r["expected"], **r["pipeline_prediction"]}
                for r in rows
                if r["pipeline_prediction"]["category"] != r["expected"]
            ],
            "field_errors": [
                {"id": r["id"], "errors": r["fields_after_ocr"].get("errors", [])}
                for r in rows
                if r["fields_after_ocr"].get("errors")
            ],
            "ocr_errors_by_language": {},
        }
        for language in ("en", "fr"):
            counts = Counter()
            for row in rows:
                if row["language"] == language:
                    counts.update(row["recognition"])
            result[condition]["ocr_errors_by_language"][language] = dict(counts)
    train = split_groups(load_dataset())["train"]
    baseline = DummyClassifier(strategy="most_frequent").fit(
        [[0]] * len(train), [r["label"] for r in train]
    )
    predicted = baseline.predict([[0]] * len(expected))
    result["dummy_baseline"] = {
        "accuracy": sum(a == b for a, b in zip(expected, predicted)) / len(expected),
        "report": classification_report(
            expected, predicted, labels=labels, output_dict=True, zero_division=0
        ),
    }
    (PROJECT_ROOT / "docs/benchmark-analysis.json").write_text(
        json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print(json.dumps(result["after"]["field_errors"], indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
