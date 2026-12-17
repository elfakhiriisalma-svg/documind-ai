"""Fit offline research candidates and freeze validation-only selection. No promotion."""

import json
import time
from datetime import datetime, timezone
from uuid import uuid4

import numpy as np
from threadpoolctl import threadpool_limits

from backend.app.core.config import PROJECT_ROOT, get_settings
from experiments.classifiers import (
    NAMES,
    build,
    calibrate,
    choose_policy,
    inputs,
    save_local,
    scores,
)
from experiments.generalization_data import DEFAULT_ROOT, REGISTRY, ROOT, digest, load_parts
from ml.artifacts import dependency_versions, load_current
from ml.model import predict


def main():
    destination = (REGISTRY if ROOT == DEFAULT_ROOT else ROOT) / "selection.json"
    if destination.exists():
        raise RuntimeError("Selection is frozen. Do not tune it against the final evaluation")
    parts = load_parts()
    probes = json.loads((PROJECT_ROOT / "datasets/abstention_challenges.json").read_text())[
        "validation"
    ]
    result = {
        "created_at": datetime.now(timezone.utc).isoformat(),
        "dependencies": dependency_versions(),
        "protocol_sha256": digest(REGISTRY / "protocol.json"),
        "split_lock_sha256": digest(REGISTRY / "split-lock.json"),
        "production_manifest_sha256": digest(PROJECT_ROOT / "models/current.json"),
        "models": {},
    }
    old, metadata = load_current(get_settings().model_directory)
    validation = parts["validation"]
    texts = [r["text"] for r in validation]
    truth = [r["label"] for r in validation]
    baseline_probs = old.predict_proba(texts)
    result["baseline_validation"] = scores(
        validation,
        old.predict(texts),
        baseline_probs,
        old.classes_,
        [predict(old, t, metadata["threshold"]).category for t in texts],
    )
    for name in NAMES:
        unfinished = ROOT / "models" / name
        if unfinished.exists() and not (unfinished / "metadata.json").exists():
            preserved = ROOT / "preserved-incomplete" / (name + "-" + uuid4().hex)
            assert unfinished.resolve().is_relative_to(ROOT.resolve())
            assert preserved.resolve().is_relative_to(ROOT.resolve())
            preserved.parent.mkdir(exist_ok=True)
            unfinished.rename(preserved)
            print("Preserved incomplete research artifact for", name, flush=True)
        if (ROOT / "models" / name / "metadata.json").exists():
            # Interrupted development resumes verified saved candidates; no new tuning.
            from experiments.classifiers import load_local

            base, calibrated, model_metadata = load_local(name)
            result["models"][name] = model_metadata
            continue
        started = time.perf_counter()
        xtrain = inputs(name, [r["text"] for r in parts["train"]], cache=True)
        base = build(name).fit(xtrain, [r["label"] for r in parts["train"]])
        fitted = time.perf_counter()
        xcal = inputs(name, [r["text"] for r in parts["calibration"]], cache=True)
        calibrated = calibrate(base, xcal, [r["label"] for r in parts["calibration"]])
        xval = inputs(name, texts, cache=True)
        probabilities = calibrated.predict_proba(xval)
        raw = calibrated.predict(xval)
        chosen, candidates = choose_policy(calibrated, name, validation, probes)
        from experiments.classifiers import policy_categories

        policy = policy_categories(
            texts, probabilities, calibrated.classes_, chosen["threshold"], chosen["margin"]
        )
        metrics = scores(validation, raw, probabilities, calibrated.classes_, policy)
        before_probs = base.predict_proba(xval) if name != "word_svm" else None
        model_metadata = {
            "name": name,
            "seed": 42,
            "classes": list(calibrated.classes_),
            "policy": chosen,
            "policy_candidates": candidates,
            "validation": metrics,
            "uncalibrated_validation_accuracy": float(np.mean(base.predict(xval) == truth)),
            "training_accuracy": float(
                np.mean(base.predict(xtrain) == [r["label"] for r in parts["train"]])
            ),
            "fit_plus_representation_seconds": fitted - started,
            "development_total_seconds": time.perf_counter() - started,
            "protocol_sha256": result["protocol_sha256"],
            "split_lock_sha256": result["split_lock_sha256"],
        }
        if before_probs is not None:
            from experiments.classifiers import probability_metrics

            model_metadata["uncalibrated_probability"] = probability_metrics(
                truth, before_probs, base.classes_
            )
        else:
            model_metadata["uncalibrated_probability"] = None  # SVM margins are not probabilities.
        save_local(name, base, calibrated, model_metadata)
        result["models"][name] = model_metadata
        print(
            name,
            "validation macro F1",
            metrics["report_all_five"]["macro avg"]["f1-score"],
            "policy",
            chosen,
            flush=True,
        )
    chosen = max(
        NAMES,
        key=lambda name: (
            result["models"][name]["validation"]["report_all_five"]["macro avg"]["f1-score"],
            result["models"][name]["policy"]["utility"],
            -NAMES.index(name),
        ),
    )
    result.update(
        selected=chosen,
        production_promoted=False,
        promotion_reason=(
            "Real final corpus lacks invoice, certificate and other; "
            "retain published model regardless of partial gains"
        ),
        random_seed=20261129,
    )
    destination.write_text(json.dumps(result, indent=2) + "\n")
    print("FROZEN BEFORE FINAL", chosen, flush=True)


if __name__ == "__main__":
    # Avoid OpenBLAS oversubscription for these small, high-dimensional fits.
    with threadpool_limits(limits=1, user_api="blas"):
        main()
