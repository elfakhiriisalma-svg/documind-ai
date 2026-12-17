"""Evaluate the unchanged published model and established synthetic benchmarks.

No training, threshold selection or held-out dataset changes. Output is separate
from the milestone-specific reports. Repeated final metrics are evaluation of
the same known small synthetic benchmark, not a new independent accuracy study.
"""

import hashlib
import json
import time
from collections import Counter
from datetime import datetime, timezone

import pymupdf
from sklearn.dummy import DummyClassifier
from sklearn.metrics import accuracy_score, classification_report, confusion_matrix

from backend.app.core.config import PROJECT_ROOT, get_settings
from backend.app.services.text_extraction import extract_text
from ml.artifacts import load_current
from ml.dataset import LABELS, load_dataset, split_groups
from ml.model import predict
from scripts.evaluate_fields import evaluate as evaluate_fields
from scripts.verify_ocr import INVOICE, Sample, build_samples
from scripts.verify_ocr import evaluate as evaluate_ocr


def evaluate():
    settings = get_settings()
    output = PROJECT_ROOT / "data/milestone8-evaluation"
    output.mkdir(parents=True, exist_ok=True)
    pipeline, metadata = load_current(settings.model_directory)
    partitions = split_groups(load_dataset())
    training, held_out = partitions["train"], partitions["test"]
    truth = [row["label"] for row in held_out]
    predicted = pipeline.predict([row["text"] for row in held_out]).tolist()
    baseline = DummyClassifier(strategy="most_frequent").fit(
        [[0]] * len(training), [row["label"] for row in training]
    )
    selective = [predict(pipeline, row["text"], metadata["threshold"]).__dict__ for row in held_out]
    accepted = [
        (actual, result)
        for actual, result in zip(truth, selective, strict=True)
        if result["status"] == "classified"
    ]
    challenges = json.loads((PROJECT_ROOT / "datasets/abstention_challenges.json").read_text())
    classification = {
        "model_version": metadata["version"],
        "threshold": metadata["threshold"],
        "training_performed": False,
        "partitions": {
            name: {
                "documents": len(rows),
                "distribution": dict(Counter(row["label"] for row in rows)),
                "groups": sorted({row["group"] for row in rows}),
            }
            for name, rows in partitions.items()
        },
        "accuracy": accuracy_score(truth, predicted),
        "classification_report": classification_report(
            truth, predicted, labels=list(LABELS), output_dict=True, zero_division=0
        ),
        "confusion_matrix_labels": list(LABELS),
        "confusion_matrix": confusion_matrix(truth, predicted, labels=list(LABELS)).tolist(),
        "dummy_accuracy": accuracy_score(truth, baseline.predict([[0]] * len(held_out))),
        "selective": {
            "accepted": len(accepted),
            "total": len(held_out),
            "coverage": len(accepted) / len(held_out),
            "accepted_accuracy": sum(a == p["category"] for a, p in accepted) / len(accepted)
            if accepted
            else None,
        },
        "held_out_predictions": [
            {"id": row["id"], "label": row["label"], "raw": raw, **result}
            for row, raw, result in zip(held_out, predicted, selective, strict=True)
        ],
        "unknown_challenges": [
            predict(pipeline, text, metadata["threshold"]).__dict__ for text in challenges["test"]
        ],
    }
    ocr = []
    with pymupdf.open() as digital:
        digital.new_page().insert_text((40, 80), INVOICE, fontsize=18)
        direct = Sample(
            "digital-invoice.pdf",
            digital.tobytes(),
            "application/pdf",
            INVOICE,
            "digital",
            1,
            0,
        )
    for sample in [*build_samples(), direct]:
        path = output / sample.filename
        path.write_bytes(sample.content)
        started = time.perf_counter()
        result = extract_text(path, sample.content_type, settings)
        ocr.append(
            {
                "filename": sample.filename,
                "method": result.method,
                "page_count": result.page_count,
                "ocr_page_count": result.ocr_page_count,
                "duration_seconds": time.perf_counter() - started,
                **evaluate_ocr(sample, result.text),
            }
        )
    fields = evaluate_fields(PROJECT_ROOT / "datasets/field_extraction/test.json", None)
    report = {
        "evaluated_at": datetime.now(timezone.utc).isoformat(),
        "source": "SYNTHETIC proof-of-concept; no claim of general real-world accuracy",
        "ocr": ocr,
        "classification": classification,
        "fields": {key: value for key, value in fields.items() if key != "cases"},
        "dataset_sha256": {
            str(p.relative_to(PROJECT_ROOT)): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in [
                PROJECT_ROOT / "datasets/synthetic_documents.jsonl",
                PROJECT_ROOT / "datasets/field_extraction/test.json",
            ]
        },
    }
    destination = PROJECT_ROOT / "docs/final-evaluation.json"
    destination.write_text(
        json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print(
        json.dumps(
            {
                "accuracy": classification["accuracy"],
                "macro": classification["classification_report"]["macro avg"],
                "coverage": classification["selective"],
                "fields": fields["overall"],
                "ocr": ocr,
            },
            indent=2,
        )
    )
    return report


if __name__ == "__main__":
    evaluate()
