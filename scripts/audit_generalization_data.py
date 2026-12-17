"""Audit protected historical tests without fitting models or selecting predictions."""

import json
import re

import numpy as np
import pymupdf
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity
from threadpoolctl import threadpool_limits

from backend.app.core.config import PROJECT_ROOT
from experiments.generalization_data import ROOT, digest, load_parts, view
from ml.dataset import load_dataset, split_groups
from ml.preprocessing import normalize_for_model


def protected_rows():
    rows = []
    for split in ("development", "test"):
        data = json.loads(
            (PROJECT_ROOT / f"datasets/benchmark_v1/{split}.json").read_text(encoding="utf-8")
        )
        rows.extend({"id": "phase2-" + r["id"], "text": view(r["text"])} for r in data["documents"])
    rows.extend(
        {"id": "legacy-" + r["id"], "text": view(r["text"])}
        for r in split_groups(load_dataset())["test"]
    )
    rows.extend(
        {"id": r["id"], "text": view(r["text"])}
        for r in json.loads(
            (PROJECT_ROOT / "datasets/benchmark_v1/official-excerpts.json").read_text(
                encoding="utf-8"
            )
        )
    )
    for source in json.loads(
        (PROJECT_ROOT / "datasets/benchmark_v1/public-sources.json").read_text()
    ):
        if source["downloaded"]:
            path = PROJECT_ROOT / f"data/phase2/public/{source['id']}.pdf"
            if digest(path) != source["sha256"]:
                raise ValueError("Protected source checksum differs")
            with pymupdf.open(path) as pdf:
                rows.append({"id": source["id"], "text": view(pdf[0].get_text("text", sort=True))})
    return rows


def main():
    protected = protected_rows()
    parts = load_parts(allow_test=True)
    rows = [{**r, "split": split} for split, values in parts.items() for r in values]
    texts = [normalize_for_model(r["text"]) for r in protected + rows]
    # Audit normalization only. Classifier inputs and frozen partitions are unchanged.
    stripped = [re.sub(r"[\W_]+", " ", t, flags=re.UNICODE).strip() for t in texts]
    vector = TfidfVectorizer(
        analyzer="char_wb", ngram_range=(3, 5), max_features=30000
    ).fit_transform(stripped)
    cos = cosine_similarity(vector[: len(protected)], vector[len(protected) :])
    word = TfidfVectorizer(ngram_range=(1, 2)).fit_transform(stripped)
    word_cos = cosine_similarity(word[: len(protected)], word[len(protected) :])
    results = []
    for i, source in enumerate(protected):
        j = int(np.argmax(cos[i]))
        results.append(
            {
                "protected_id": source["id"],
                "closest_research_id": rows[j]["id"],
                "split": rows[j]["split"],
                "alphanumeric_char_cosine": float(cos[i, j]),
                "word_cosine": float(word_cos[i, j]),
            }
        )
    exact = set(texts[: len(protected)]) & set(texts[len(protected) :])
    flags = [r for r in results if r["alphanumeric_char_cosine"] >= 0.85]
    # Inspect the two original formatting-driven matches explicitly, not only new maxima.
    reviews = []
    j = next(i for i, r in enumerate(rows) if r["id"] == "cuad-0121")
    for identifier in ["tx-certificate-excerpt", "fr-cerfa"]:
        i = next(i for i, r in enumerate(protected) if r["id"] == identifier)
        reviews.append(
            {
                "protected_id": identifier,
                "research_id": "cuad-0121",
                "alphanumeric_char_cosine": float(cos[i, j]),
                "word_cosine": float(word_cos[i, j]),
                "resolution": (
                    "False positive from repeated punctuation/blank fields: "
                    "operation/maintenance contract table of contents versus completion "
                    "certificate / vehicle transfer form; distinct document content"
                ),
            }
        )
    report = {
        "prepared_sha256": digest(ROOT / "prepared.json"),
        "protected_documents": len(protected),
        "exact_matches": len(exact),
        "unresolved_candidates": flags,
        "resolved_initial_flags": reviews,
        "per_source": results,
        "scope": (
            "Historical documents used only for duplicate prevention; "
            "no prediction/label tuning. No new source downloads."
        ),
        "limitation": (
            "Heuristic text audit cannot prove absence of all paraphrases, source variants "
            "or unknown pretraining exposure"
        ),
    }
    destination = PROJECT_ROOT / "docs/generalization/protected-set-audit.json"
    destination.write_text(json.dumps(report, indent=2) + "\n")
    print("Protected source audit: exact", len(exact), "unresolved", len(flags))
    print("Formatting flags", reviews)
    assert not exact and not flags, (
        "Resolve potential historical test overlaps before final scoring"
    )


if __name__ == "__main__":
    with threadpool_limits(limits=1, user_api="blas"):
        main()
