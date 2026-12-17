"""One frozen held-out comparison; separate child-process latency/RSS profiling."""

import argparse
import json
import os
import subprocess
import sys
import threading
import time
from datetime import datetime, timezone

import numpy as np
import psutil
from threadpoolctl import threadpool_limits

from backend.app.core.config import PROJECT_ROOT, get_settings
from experiments.classifiers import NAMES, inputs, load_local, policy_categories, scores
from experiments.generalization_data import DEFAULT_ROOT, REGISTRY, ROOT, digest, load_parts, view
from ml.artifacts import load_current
from ml.dataset import load_dataset, split_groups
from ml.model import predict

OUTPUT = PROJECT_ROOT / "docs/generalization" if ROOT == DEFAULT_ROOT else ROOT / "evaluation"
SELECTION = (REGISTRY if ROOT == DEFAULT_ROOT else ROOT) / "selection.json"


def infer(name, rows, model=None, metadata=None):
    texts = [view(r["text"]) for r in rows]
    if name == "published":
        if model is None:
            model, metadata = load_current(get_settings().model_directory)
        probabilities = model.predict_proba(texts)
        actual = model.predict(texts).tolist()
        categories = [predict(model, t, metadata["threshold"]).category for t in texts]
    else:
        if model is None:
            model, metadata = load_local(name, calibrated_only=True)
        features = inputs(name, texts, cache=True)
        probabilities = model.predict_proba(features)
        actual = np.asarray(model.classes_)[np.argmax(probabilities, axis=1)].tolist()
        policy = metadata["policy"]
        categories = policy_categories(
            texts, probabilities, model.classes_, policy["threshold"], policy["margin"]
        )
    return actual, probabilities, categories, model, metadata


def profile(name):
    if not SELECTION.exists():
        raise RuntimeError("Freeze validation selection before accessing final timing inputs")
    # Each measurement runs in a fresh process. No embedding cache is used.
    process = psutil.Process()
    baseline = process.memory_info().rss
    peak = [baseline]
    done = threading.Event()

    def monitor():
        while not done.wait(0.005):
            peak[0] = max(peak[0], process.memory_info().rss)

    thread = threading.Thread(target=monitor, daemon=True)
    thread.start()
    start = time.perf_counter()
    if name == "published":
        model, metadata = load_current(get_settings().model_directory)
    else:
        model, metadata = load_local(name, calibrated_only=True)
    if name == "minilm_lr":
        from experiments.classifiers import encoder

        encoder()
    loaded = time.perf_counter()
    final = load_parts(allow_test=True)["test"]
    rows = []
    for category in ("contract", "form"):
        rows.extend(
            sorted((r for r in final if r["label"] == category), key=lambda r: r["id"])[:15]
        )

    def decide(text):
        # Time a single application-equivalent prediction, not the extra raw
        # predictions used only to build evaluation tables.
        text = view(text)
        if name == "published":
            return predict(model, text, metadata["threshold"]).category
        probabilities = model.predict_proba(inputs(name, [text]))
        policy = metadata["policy"]
        return policy_categories(
            [text], probabilities, model.classes_, policy["threshold"], policy["margin"]
        )[0]

    decide(rows[0]["text"])  # one warmup, excluded from warm latency.
    observations = []
    for repetition in range(3):
        for row in rows:
            started = time.perf_counter()
            decide(row["text"])
            observations.append(
                {
                    "id": row["id"],
                    "repetition": repetition,
                    "seconds": time.perf_counter() - started,
                }
            )
    peak[0] = max(peak[0], process.memory_info().rss)
    done.set()
    thread.join()
    result = {
        "load_seconds": loaded - start,
        "latency_n": len(observations),
        "warm_p50_seconds": float(np.median([r["seconds"] for r in observations])),
        "warm_p95_seconds": float(np.percentile([r["seconds"] for r in observations], 95)),
        "rss_before_load_bytes": baseline,
        "sampled_peak_rss_bytes": peak[0],
        "sampled_incremental_peak_bytes": max(0, peak[0] - baseline),
        "sampling_ms": 5,
        "observations": observations,
        "scope": (
            "Single prefix -> features -> probability and decision policy; "
            "excludes OCR, HTTP, DB, UI. No cached embeddings."
        ),
    }
    (ROOT / (name + "-resources.json")).write_text(json.dumps(result, indent=2) + "\n")


def paired_group_gain(rows, before, after):
    groups = {}
    for i, row in enumerate(rows):
        groups.setdefault(row["group"], []).append(i)
    names = sorted(groups)
    rng = np.random.default_rng(20261129)
    differences = []
    y = np.array([r["label"] for r in rows])
    before = np.array(before)
    after = np.array(after)
    for _ in range(2000):
        ids = [i for g in rng.choice(names, size=len(names), replace=True) for i in groups[g]]
        differences.append(float(np.mean(after[ids] == y[ids]) - np.mean(before[ids] == y[ids])))
    return {
        "groups": len(names),
        "resamples": 2000,
        "seed": 20261129,
        "gain": float(np.mean(after == y) - np.mean(before == y)),
        "percentile_95_interval": np.percentile(differences, [2.5, 97.5]).tolist(),
        "limitation": (
            "Conditional on this source-confounded two-class corpus; "
            "not a five-class production confidence interval"
        ),
    }


def evaluate():
    OUTPUT.mkdir(exist_ok=True)
    destination = OUTPUT / "results.json"
    if destination.exists():
        raise RuntimeError("Final results already recorded; do not repeatedly tune against them")
    selection = json.loads(SELECTION.read_text())
    if selection["protocol_sha256"] != digest(REGISTRY / "protocol.json") or selection[
        "split_lock_sha256"
    ] != digest(REGISTRY / "split-lock.json"):
        raise ValueError("Frozen protocol or partitions changed")
    if selection["production_manifest_sha256"] != digest(PROJECT_ROOT / "models/current.json"):
        raise ValueError("Published baseline changed")
    for name in NAMES:
        metadata = json.loads((ROOT / "models" / name / "metadata.json").read_text())
        if metadata != selection["models"][name]:
            raise ValueError("Research model or policy changed after selection")
    protected = json.loads(
        (PROJECT_ROOT / "docs/generalization/protected-set-audit.json").read_text()
    )
    if (
        protected["prepared_sha256"] != digest(ROOT / "prepared.json")
        or protected["exact_matches"]
        or protected["unresolved_candidates"]
    ):
        raise ValueError("Resolve protected historical test overlaps before final scoring")
    rows = load_parts(allow_test=True)["test"]
    result = {
        "verified_at": datetime.now(timezone.utc).isoformat(),
        "selection_sha256": digest(SELECTION),
        "profiling_protocol_sha256": digest(REGISTRY / "profiling-protocol.json"),
        "selected_before_test": selection["selected"],
        "test_n": len(rows),
        "models": {},
        "production_promoted": False,
        "promotion_gate": (
            "Failed: only two real target categories and source/language confounding; "
            "no deployment replacement"
        ),
    }
    oldtest = [{**r, "source": "synthetic-legacy"} for r in split_groups(load_dataset())["test"]]
    probes = json.loads((PROJECT_ROOT / "datasets/abstention_challenges.json").read_text())["test"]
    for name in ("published", *NAMES):
        actual, probabilities, categories, model, metadata = infer(name, rows)
        records = [
            {
                "id": r["id"],
                "group": r["group"],
                "source": r["source"],
                "language": r["language"],
                "label": r["label"],
                "raw": raw,
                "policy": policy,
                "confidence": float(np.max(p)),
                "probabilities": {str(c): float(v) for c, v in zip(model.classes_, p, strict=True)},
            }
            for r, raw, policy, p in zip(rows, actual, categories, probabilities, strict=True)
        ]
        metric = scores(rows, actual, probabilities, model.classes_, categories)
        if name != "published":
            base, _, _ = load_local(name)
            features = inputs(name, [r["text"] for r in rows], cache=True)
            metric["uncalibrated_raw_accuracy"] = float(
                np.mean(base.predict(features) == [r["label"] for r in rows])
            )
        # Historical diagnostics are not final model-selection evidence.
        historical, _, _, _, _ = infer(name, oldtest, model, metadata)
        probe_rows = [{"text": p, "label": "unknown"} for p in probes]
        _, _, probe_categories, _, _ = infer(name, probe_rows, model, metadata)
        metric["historical_synthetic_accuracy"] = float(
            np.mean(np.array(historical) == [r["label"] for r in oldtest])
        )
        metric["historical_synthetic_unknown_probes"] = {
            "n": len(probes),
            "rejected": sum(p == "unknown" for p in probe_categories),
            "independent_real_ood_test": False,
        }
        metric["observations"] = records
        result["models"][name] = metric
        print(
            "FROZEN FINAL",
            name,
            "accuracy",
            metric["accuracy"],
            "macro observed",
            metric["macro_f1_observed_classes"],
            "coverage",
            metric["coverage"],
            flush=True,
        )
    result["paired_group_bootstrap"] = paired_group_gain(
        rows,
        [r["raw"] for r in result["models"]["published"]["observations"]],
        [r["raw"] for r in result["models"][selection["selected"]]["observations"]],
    )
    # Keep completed quality evidence if a later resource-measurement child fails.
    (OUTPUT / "frozen-quality.json").write_text(json.dumps(result, indent=2) + "\n")
    # All choices are already frozen. Profiling cannot select a different model.
    for name in ("published", *NAMES):
        env = os.environ.copy()
        env["MPLBACKEND"] = "Agg"
        subprocess.run(
            [sys.executable, "-m", "scripts.evaluate_generalization", "--profile", name],
            cwd=PROJECT_ROOT,
            env=env,
            check=True,
        )
        result["models"][name]["resources"] = json.loads(
            (ROOT / (name + "-resources.json")).read_text()
        )
        print("PROFILED", name, flush=True)
    destination.write_text(json.dumps(result, indent=2) + "\n")
    print("Recorded final comparison; production model unchanged")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", choices=("published", *NAMES))
    args = parser.parse_args()
    with threadpool_limits(limits=1, user_api="blas"):
        if args.profile:
            profile(args.profile)
        else:
            evaluate()
