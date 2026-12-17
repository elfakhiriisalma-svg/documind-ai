"""Small external-source check, never a representative real-world evaluation.

Three official native PDFs (first page only) and three explicitly labelled
web-text excerpts. Excerpts are not OCR samples. No fitting or tuning.
"""

import argparse
import hashlib
import json
from datetime import datetime, timezone

import httpx
import pymupdf
from sklearn.metrics import classification_report, confusion_matrix

from backend.app.core.config import PROJECT_ROOT, get_settings
from ml.artifacts import load_current
from ml.dataset import LABELS
from ml.model import predict


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--fetch", action="store_true", help="Fetch missing, hash-pinned native PDFs"
    )
    args = parser.parse_args()
    root = PROJECT_ROOT / "datasets/benchmark_v1"
    model, metadata = load_current(get_settings().model_directory)
    rows = json.loads((root / "official-excerpts.json").read_text(encoding="utf-8"))
    for row in rows:
        row["input_kind"] = "official_web_text_excerpt_not_ocr"
    for source in json.loads((root / "public-sources.json").read_text()):
        if not source["downloaded"]:
            continue
        path = PROJECT_ROOT / f"data/phase2/public/{source['id']}.pdf"
        if not path.exists() and args.fetch:
            response = httpx.get(source["url"], timeout=60, follow_redirects=True)
            response.raise_for_status()
            content = response.content
            if hashlib.sha256(content).hexdigest() != source["sha256"]:
                raise ValueError(
                    "Official source has changed; recorded benchmark cannot be replaced"
                )
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(content)
        content = path.read_bytes()
        if hashlib.sha256(content).hexdigest() != source["sha256"]:
            raise ValueError("Public source hash mismatch")
        with pymupdf.open(stream=content, filetype="pdf") as pdf:
            rows.append(
                {
                    **source,
                    "input_kind": "native_pdf_first_page_direct_text_not_ocr",
                    "text": pdf[0].get_text("text", sort=True),
                    "source_pages": len(pdf),
                }
            )
    observations = []
    for row in rows:
        outcome = predict(model, row["text"], metadata["threshold"])
        observations.append(
            {k: v for k, v in row.items() if k != "text"}
            | {
                "text_sha256": hashlib.sha256(row["text"].encode()).hexdigest(),
                "characters": len(row["text"]),
                "raw_prediction": str(model.predict([row["text"]])[0]),
                "prediction": outcome.__dict__,
            }
        )
    expected = [row["label"] for row in observations]
    report = {
        "verified_at": datetime.now(timezone.utc).isoformat(),
        "model": metadata["version"],
        "limitation": (
            "Six purposively selected sources, not representative; first pages/excerpts "
            "and assistant-assigned labels without independent human adjudication"
        ),
        "observations": observations,
    }
    for kind in ("raw", "application"):
        actual = [
            r["raw_prediction"] if kind == "raw" else r["prediction"]["category"]
            for r in observations
        ]
        labels = list(LABELS) + (["unknown"] if kind == "application" else [])
        report[kind] = {
            "accuracy": sum(a == b for a, b in zip(expected, actual)) / len(expected),
            "report": classification_report(
                expected, actual, labels=labels, output_dict=True, zero_division=0
            ),
            "labels": labels,
            "confusion_matrix": confusion_matrix(expected, actual, labels=labels).tolist(),
        }
    report["coverage"] = sum(r["prediction"]["status"] == "classified" for r in observations) / len(
        observations
    )
    (PROJECT_ROOT / "docs/benchmark-external-results.json").write_text(
        json.dumps(report, indent=2) + "\n"
    )
    for row in observations:
        print(row["id"], row["label"], row["raw_prediction"], row["prediction"])
    print(
        "RAW",
        report["raw"]["accuracy"],
        "APPLICATION",
        report["application"]["accuracy"],
        "COVERAGE",
        report["coverage"],
    )


if __name__ == "__main__":
    main()
