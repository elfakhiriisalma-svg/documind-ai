"""Controlled local experiments. Final comparisons require a frozen development decision.

python -m benchmarks.run --development
python -m benchmarks.run --final --repeats 3
No API writes, published model replacement, or final-set tuning occurs here.
"""

import argparse
import hashlib
import json
import os
import platform
import statistics
import time
from collections import Counter
from datetime import datetime, timezone
from io import BytesIO

import numpy as np
from PIL import Image, ImageOps
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, classification_report, confusion_matrix
from sklearn.pipeline import Pipeline

from backend.app.core.config import PROJECT_ROOT, get_settings
from backend.app.services.field_extraction import extract_fields
from backend.app.services.text_extraction import extract_text
from benchmarks.corpus import ROOT, leakage_audit, load_split
from benchmarks.metrics import recognition_counts, recognition_rates
from benchmarks.render import document_bytes
from ml.artifacts import dependency_versions, load_current
from ml.dataset import LABELS, load_dataset, split_groups
from ml.model import predict
from ml.preprocessing import normalize_for_model
from scripts.evaluate_fields import count_fields, summarize

OUTPUT = PROJECT_ROOT / "data/phase2/benchmark"
PROFILES = ("baseline", "upscale", "bilingual", "bilingual-upscale")


def classifier_scores(expected, actual):
    return {
        "accuracy": accuracy_score(expected, actual),
        "report": classification_report(
            expected, actual, labels=list(LABELS), output_dict=True, zero_division=0
        ),
        "labels": LABELS,
        "confusion_matrix": confusion_matrix(expected, actual, labels=list(LABELS)).tolist(),
    }


def prepare(content, profile):
    if "upscale" not in profile:
        return content
    with Image.open(BytesIO(content)) as image:
        if max(image.size) >= 1200:
            return content
        with ImageOps.grayscale(image) as gray:
            with gray.resize((gray.width * 2, gray.height * 2), Image.Resampling.LANCZOS) as large:
                output = BytesIO()
                with ImageOps.autocontrast(large) as enhanced:
                    enhanced.save(output, format="PNG")
                return output.getvalue()


def measure(rows, model, threshold, profile, semicolon=False):
    settings = get_settings().model_copy(
        update={
            "ocr_language": "eng+fra" if "bilingual" in profile else "eng",
            "ocr_additional_language": None,
            "ocr_tessdata_dir": PROJECT_ROOT / "data/phase2/tessdata",
        }
    )
    results = []
    for row in rows:
        content = document_bytes(row)
        path = OUTPUT / (row["id"] + "-" + profile + ".png")
        started = time.perf_counter()
        path.write_bytes(prepare(content, profile))
        prepared = time.perf_counter()
        text = extract_text(path, "image/png", settings)
        recognized = time.perf_counter()
        prediction = predict(model, text.text, threshold)
        classified = time.perf_counter()
        payload = extract_fields(
            text.text, prediction.category, prediction.status, allow_semicolon=semicolon
        ).model_dump(mode="json")
        finished = time.perf_counter()
        oracle = extract_fields(row["text"], row["label"], allow_semicolon=semicolon)
        oracle_ocr = extract_fields(text.text, row["label"], allow_semicolon=semicolon)
        fields, ocr_fields, pipeline_fields = {}, {}, {}
        if row["ground_truth"] is not None:
            fields = count_fields(row["ground_truth"], oracle.model_dump(mode="json")["data"] or {})
            ocr_fields = count_fields(
                row["ground_truth"], oracle_ocr.model_dump(mode="json")["data"] or {}
            )
            pipeline_fields = count_fields(row["ground_truth"], payload["data"] or {})
        ground_prediction = predict(model, row["text"], threshold)
        raw = str(model.predict([row["text"]])[0])
        result = {
            "id": row["id"],
            "expected": row["label"],
            "language": row["language"],
            "layout": row["layout"],
            "input_sha256": hashlib.sha256(content).hexdigest(),
            "recognition": recognition_counts(row["text"], text.text),
            "raw_text_prediction": raw,
            "text_prediction": ground_prediction.__dict__,
            "pipeline_prediction": prediction.__dict__,
            "fields_oracle": fields,
            "fields_after_ocr": ocr_fields,
            "fields_pipeline": pipeline_fields,
            "timing": {
                "input_preparation": prepared - started,
                "ocr": recognized - prepared,
                "classification": classified - recognized,
                "fields": finished - classified,
                "pipeline": finished - started,
            },
            "ocr_text": text.text,
        }
        results.append(result)
        print(profile, row["id"], prediction.category, flush=True)
    return results


def aggregate(results):
    timing_results = results
    # Repeated timings are not independent accuracy examples. Score the first
    # repetition per document; retain all repetitions for latency distributions.
    unique = {}
    for row in results:
        unique.setdefault(row["id"], row)
    results = list(unique.values())
    counts = Counter()
    field_counts = {k: Counter() for k in ("fields_oracle", "fields_after_ocr", "fields_pipeline")}
    for row in results:
        counts.update(row["recognition"])
        for key in field_counts:
            field_counts[key].update(row[key].get("counts", {}))
    expected = [r["expected"] for r in results]
    accepted = [r for r in results if r["text_prediction"]["status"] == "classified"]
    return {
        "samples": len(results),
        "ocr_counts": dict(counts),
        "ocr": recognition_rates(counts),
        "raw_classification": classifier_scores(
            expected, [r["raw_text_prediction"] for r in results]
        ),
        "selective_classification": {
            "coverage": len(accepted) / len(results),
            "accepted_accuracy": sum(
                r["expected"] == r["text_prediction"]["category"] for r in accepted
            )
            / len(accepted)
            if accepted
            else None,
            "forced_abstention_as_error_accuracy": sum(
                r["expected"] == r["text_prediction"]["category"] for r in results
            )
            / len(results),
        },
        "pipeline_accuracy": sum(
            r["expected"] == r["pipeline_prediction"]["category"] for r in results
        )
        / len(results),
        **{key: summarize(value) for key, value in field_counts.items()},
        "timing_seconds": {
            stage: {
                "median": statistics.median(r["timing"][stage] for r in timing_results),
                "p95": float(np.percentile([r["timing"][stage] for r in timing_results], 95)),
            }
            for stage in results[0]["timing"]
        },
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--development", action="store_true")
    parser.add_argument("--final", action="store_true")
    parser.add_argument("--repeats", type=int, default=3)
    args = parser.parse_args()
    if args.development == args.final or args.repeats < 1:
        parser.error("Select exactly one development/final mode and positive repeats")
    OUTPUT.mkdir(parents=True, exist_ok=True)
    # Both conditions use the exact same English bytes. French data is pinned
    # separately; no machine-wide language installation/environment changes.
    os.environ["TESSDATA_PREFIX"] = str(PROJECT_ROOT / "data/phase2/tessdata")
    model, metadata = load_current(get_settings().model_directory)
    threshold = metadata["threshold"]
    environment = {
        "python": platform.python_version(),
        "platform": platform.platform(),
        "dependencies": dependency_versions(),
        "model": metadata["version"],
        "threshold": threshold,
        "clock": "perf_counter",
        "serial": True,
    }
    if args.development:
        destination = ROOT / "selection.json"
        if destination.exists():
            raise RuntimeError("Development selection is already frozen; use the recorded decision")
        rows = load_split("development")
        all_results = {profile: measure(rows, model, threshold, profile) for profile in PROFILES}
        summaries = {k: aggregate(v) for k, v in all_results.items()}
        chosen = min(
            PROFILES,
            key=lambda k: (
                summaries[k]["ocr"]["cer"],
                summaries[k]["ocr"]["wer"],
                PROFILES.index(k),
            ),
        )
        baseline_fields = Counter()
        candidate_fields = Counter()
        for row in rows:
            for semicolon, counts in [(False, baseline_fields), (True, candidate_fields)]:
                if row["ground_truth"] is not None:
                    payload = extract_fields(row["text"], row["label"], allow_semicolon=semicolon)
                    counts.update(
                        count_fields(
                            row["ground_truth"], payload.model_dump(mode="json")["data"] or {}
                        )["counts"]
                    )
        before, after = summarize(baseline_fields), summarize(candidate_fields)
        select_fields = after["precision"] >= before["precision"] and after["f1"] > before["f1"]
        # Experimental classifier fitted on OLD training partition only. Never
        # fits/tunes against the benchmark final partition or old held-out rows.
        train = split_groups(load_dataset())["train"]
        candidate = Pipeline(
            [
                (
                    "tfidf",
                    TfidfVectorizer(
                        analyzer="char_wb",
                        ngram_range=(3, 5),
                        preprocessor=normalize_for_model,
                        lowercase=False,
                        sublinear_tf=True,
                        max_features=20000,
                    ),
                ),
                ("classifier", LogisticRegression(C=4, max_iter=1000, random_state=42)),
            ]
        )
        candidate.fit([r["text"] for r in train], [r["label"] for r in train])
        char_metrics = classifier_scores(
            [r["label"] for r in rows], candidate.predict([r["text"] for r in rows])
        )
        decision = {
            "created_at": datetime.now(timezone.utc).isoformat(),
            "environment": environment,
            "corpus_hashes": json.loads((ROOT / "frozen.json").read_text()),
            "ocr_profile": chosen,
            "semicolon_fields": select_fields,
            "classifier": "published",
            "reason_classifier": (
                "Character candidate is exploratory; keep published model until "
                "independently human-annotated real validation exists"
            ),
            "ocr_development": summaries,
            "field_development": {"baseline": before, "candidate": after},
            "char_candidate_development": char_metrics,
            "leakage_audit": leakage_audit(),
        }
        destination.write_text(
            json.dumps(decision, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )
        (OUTPUT / "development-observations.json").write_text(
            json.dumps(all_results, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        print("FROZEN SELECTION", chosen, select_fields)
    else:
        decision = json.loads((ROOT / "selection.json").read_text(encoding="utf-8"))
        if decision["corpus_hashes"] != json.loads((ROOT / "frozen.json").read_text()):
            raise ValueError("Corpus differs from the development selection")
        rows = load_split("test")
        results = {"before": [], "after": []}
        for repetition in range(args.repeats):
            order = ["before", "after"] if repetition % 2 == 0 else ["after", "before"]
            for condition in order:
                after = condition == "after"
                measured = measure(
                    rows,
                    model,
                    threshold,
                    decision["ocr_profile"] if after else "baseline",
                    decision["semicolon_fields"] if after else False,
                )
                for row in measured:
                    row["repetition"] = repetition
                results[condition].extend(measured)
        report = {
            "created_at": datetime.now(timezone.utc).isoformat(),
            "environment": environment,
            "selection_sha256": hashlib.sha256((ROOT / "selection.json").read_bytes()).hexdigest(),
            "corpus_hashes": decision["corpus_hashes"],
            "unique_test_documents": len(rows),
            "repetitions": args.repeats,
            "order": "alternating serial condition order; no timing speedup guarantee",
            "summaries": {k: aggregate(v) for k, v in results.items()},
            "observations": results,
        }
        (PROJECT_ROOT / "docs/benchmark-results.json").write_text(
            json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )
        print("FINAL", json.dumps(report["summaries"]))


if __name__ == "__main__":
    main()
