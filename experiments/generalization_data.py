"""Frozen source/model acquisition, dataset audit and leakage-resistant partitions."""

import argparse
import hashlib
import json
import os
import random
import re
import zipfile
from collections import Counter

import httpx
import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from backend.app.core.config import PROJECT_ROOT
from ml.dataset import load_dataset, split_groups
from ml.preprocessing import normalize_for_model

DEFAULT_ROOT = PROJECT_ROOT / "data/phase3"
ROOT = (PROJECT_ROOT / os.getenv("DOCUMIND_RESEARCH_DIR", "data/phase3")).resolve()
if not ROOT.is_relative_to((PROJECT_ROOT / "data").resolve()):
    raise ValueError("Research output must remain under the ignored project data directory")
REGISTRY = PROJECT_ROOT / "datasets/generalization_v1"
WORDS = 400
SEED = 20261129
ENCODER_REVISION = "e8f8c211226b894fcb81acc59f3b34ba3efd5f42"
ENCODER_FILES = {
    "onnx/model_quint8_avx2.onnx": (
        "98a01d88b7de996cdea58c32ca71208c09968d143798814b2ea09d3439dc334f"
    ),
    "tokenizer.json": ("2c3387be76557bd40970cec13153b3bbf80407865484b209e655e5e4729076b8"),
}


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def view(text):
    # Same document prefix for every representation, including the old baseline.
    return " ".join(text.split()[:WORDS])


def acquire():
    lock = json.loads((REGISTRY / "source-lock.json").read_text())
    for name, source in lock.items():
        fetch(ROOT / "raw" / name, source["url"], source["sha256"])
    for name, checksum in ENCODER_FILES.items():
        url = (
            "https://huggingface.co/sentence-transformers/"
            f"paraphrase-multilingual-MiniLM-L12-v2/resolve/{ENCODER_REVISION}/{name}"
        )
        fetch(ROOT / "encoder" / name, url, checksum)


def fetch(path, url, checksum):
    if path.exists():
        if digest(path) != checksum:
            raise ValueError("Existing source checksum differs; file preserved")
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".partial")
    total = 0
    with httpx.stream("GET", url, follow_redirects=True, timeout=120) as response:
        response.raise_for_status()
        with temporary.open("wb") as target:
            for content in response.iter_bytes():
                total += len(content)
                if total > 150_000_000:
                    raise ValueError("Source exceeds the research download limit")
                target.write(content)
    if digest(temporary) != checksum:
        raise ValueError("Downloaded source checksum mismatch")
    temporary.replace(path)
    print("Verified source", path.name, total, flush=True)


def source_rows():
    lock = json.loads((REGISTRY / "source-lock.json").read_text())
    for name, record in lock.items():
        if digest(ROOT / "raw" / name) != record["sha256"]:
            raise ValueError("Source integrity check failed")
    rows = []
    with zipfile.ZipFile(ROOT / "raw/cuad-data.zip") as archive:
        # Never extract archive paths or duplicate each context per QA question.
        data = json.loads(archive.read("CUADv1.json"))["data"]
        for index, contract in enumerate(data):
            full = "\n".join(dict.fromkeys(p["context"] for p in contract["paragraphs"]))
            issuer = re.sub(r"[^a-z0-9]", "", contract["title"].split("_")[0].casefold())
            rows.append(
                {
                    "id": f"cuad-{index:04}",
                    "source": "cuad",
                    "label": "contract",
                    "language": "en",
                    "text": view(full),
                    "issuer": issuer,
                    "full_sha256": hashlib.sha256(full.encode()).hexdigest(),
                }
            )
    for name in ("fr.train.json", "fr.val.json"):
        data = json.loads((ROOT / "raw" / name).read_text(encoding="utf-8"))
        for index, document in enumerate(data["documents"]):
            # Text only: never feed source filenames, entity labels or answers to the classifier.
            full = "\n".join(block["text"] for block in document["document"])
            rows.append(
                {
                    "id": f"xfund-{name.split('.')[1]}-{index:03}",
                    "source": "xfund-fr",
                    "label": "form",
                    "language": "fr",
                    "text": view(full),
                    "issuer": None,
                    "full_sha256": hashlib.sha256(full.encode()).hexdigest(),
                }
            )
    return rows


def group_rows(rows):
    """Union issuer families and near-duplicate prefixes before any split."""
    parents = list(range(len(rows)))

    def find(index):
        while index != parents[index]:
            parents[index] = parents[parents[index]]
            index = parents[index]
        return index

    def union(a, b):
        a, b = find(a), find(b)
        if a != b:
            parents[max(a, b)] = min(a, b)

    issuers, exact = {}, {}
    normalized = [normalize_for_model(r["text"]) for r in rows]
    for index, row in enumerate(rows):
        key = (row["source"], row["issuer"])
        if row["issuer"] and key in issuers:
            union(index, issuers[key])
        issuers[key] = index
        if normalized[index] in exact:
            union(index, exact[normalized[index]])
        exact[normalized[index]] = index
    # This unsupervised vectorizer serves duplicate grouping only. It is never
    # reused by a classifier or fitted again using final labels/predictions.
    features = TfidfVectorizer(
        analyzer="char_wb", ngram_range=(3, 5), max_features=30000
    ).fit_transform(normalized)
    similarity = cosine_similarity(features)
    near = 0
    for i, j in zip(*np.where(np.triu(similarity, 1) >= 0.90), strict=True):
        if rows[i]["label"] != rows[j]["label"]:
            raise ValueError("Conflicting labels in a near-duplicate source group")
        union(int(i), int(j))
        near += 1
    for index, row in enumerate(rows):
        row["group"] = f"real-group-{find(index):04}"
    # Keep one example per identical prefix; its group still contains all linked issuers.
    unique = {}
    for row, text in zip(rows, normalized, strict=True):
        unique.setdefault(text, row)
    return list(unique.values()), {
        "raw_documents": len(rows),
        "exact_prefix_duplicates_removed": len(rows) - len(unique),
        "near_duplicate_pairs_grouped": near,
        "similarity_threshold": 0.90,
    }


def prepare():
    destination = ROOT / "prepared.json"
    if destination.exists():
        load_parts()
        print("Verified existing frozen corpus; no resplitting")
        return
    rows, audit = group_rows(source_rows())
    parts = {k: [] for k in ("train", "calibration", "validation", "test")}
    rng = random.Random(SEED)
    for label in ("contract", "form"):
        groups = {}
        for row in rows:
            if row["label"] == label:
                groups.setdefault(row["group"], []).append(row)
        names = sorted(groups)
        rng.shuffle(names)
        names.sort(key=lambda g: -len(groups[g]))  # Stable shuffled tie order.
        targets = dict(zip(parts, (0.55, 0.15, 0.15, 0.15), strict=True))
        counts = Counter()
        for group in names:
            chosen = min(parts, key=lambda p: counts[p] / targets[p])
            parts[chosen].extend(groups[group])
            counts[chosen] += len(groups[group])
    # Preserve every translated synthetic family in one partition. Only the old
    # training/validation families are allowed in development; old test is excluded.
    original = split_groups(load_dataset())
    for row in original["train"]:
        parts["train"].append({**row, "text": view(row["text"]), "source": "synthetic-legacy"})
    for label in sorted({r["label"] for r in original["validation"]}):
        subset = [r for r in original["validation"] if r["label"] == label]
        groups = sorted({r["group"] for r in subset})
        for row in subset:
            partition = "calibration" if row["group"] == groups[0] else "validation"
            parts[partition].append(
                {**row, "text": view(row["text"]), "source": "synthetic-legacy"}
            )
    groups = {p: {r["group"] for r in values} for p, values in parts.items()}
    for name, values in parts.items():
        for other in parts:
            if name != other and groups[name] & groups[other]:
                raise ValueError("Source groups cross partitions")
    audit["partitions"] = {
        p: {
            "total": len(v),
            "class_counts": dict(Counter(r["label"] for r in v)),
            "real_class_counts": dict(
                Counter(r["label"] for r in v if r["source"] != "synthetic-legacy")
            ),
            "language_counts": dict(Counter(r["language"] for r in v)),
            "groups": len(groups[p]),
        }
        for p, v in parts.items()
    }
    audit.update(
        seed=SEED,
        common_prefix_words=WORDS,
        actual_final_categories=["contract", "form"],
        human_annotation_scope=(
            "Source corpora have expert clause/entity annotations; five-way category is "
            "mapped from document purpose, not independently human-labelled here"
        ),
        limitation=(
            "No real invoice/certificate/other final examples; "
            "language/source/class are confounded. "
            "No production promotion is justified by this benchmark alone."
        ),
    )
    payload = {"audit": audit, "partitions": parts}
    destination.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    lock = {"prepared_sha256": digest(destination), "audit": audit}
    existing = REGISTRY / "split-lock.json"
    if existing.exists():
        if json.loads(existing.read_text()) != lock:
            raise ValueError("Reproduction differs from the frozen corpus; original lock preserved")
    else:
        existing.write_text(json.dumps(lock, indent=2) + "\n")
    print(json.dumps(audit, indent=2))


def load_parts(allow_test=False):
    path = ROOT / "prepared.json"
    expected = json.loads((REGISTRY / "split-lock.json").read_text())["prepared_sha256"]
    if digest(path) != expected:
        raise ValueError("Frozen research corpus changed")
    parts = json.loads(path.read_text(encoding="utf-8"))["partitions"]
    if not allow_test:
        parts.pop("test")
    return parts


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fetch", action="store_true")
    args = parser.parse_args()
    if args.fetch:
        acquire()
    prepare()
