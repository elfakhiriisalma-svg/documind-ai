"""Shared research representations, calibration, policy and trusted local artifacts."""

import hashlib
import json
import re
import warnings
import zipfile
from functools import lru_cache

import numpy as np
import skops.io as sio
from sklearn.calibration import CalibratedClassifierCV
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.frozen import FrozenEstimator
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, classification_report, confusion_matrix, log_loss
from sklearn.pipeline import Pipeline
from sklearn.svm import LinearSVC
from sklearn.utils.class_weight import compute_sample_weight

from experiments.generalization_data import ENCODER_FILES, ROOT, digest
from ml.dataset import LABELS
from ml.preprocessing import normalize_for_model, normalize_text

NAMES = ("word_lr", "char_lr", "word_svm", "minilm_lr")
TRUST = {
    "ml.preprocessing.normalize_for_model",
    "sklearn.frozen._frozen.FrozenEstimator",
    "sklearn.calibration._SigmoidCalibration",
    "sklearn.calibration._CalibratedClassifier",
}


class MiniLM:
    """Frozen publisher ONNX, no hub code execution and no document training."""

    def __init__(self, threads=4):
        import onnxruntime as ort
        from tokenizers import Tokenizer

        for name, checksum in ENCODER_FILES.items():
            if digest(ROOT / "encoder" / name) != checksum:
                raise ValueError("Encoder checksum mismatch")
        self.tokenizer = Tokenizer.from_file(str(ROOT / "encoder/tokenizer.json"))
        self.tokenizer.no_truncation()
        self.tokenizer.no_padding()
        settings = ort.SessionOptions()
        settings.intra_op_num_threads = threads
        settings.inter_op_num_threads = 1
        self.session = ort.InferenceSession(
            str(ROOT / "encoder/onnx/model_quint8_avx2.onnx"),
            settings,
            providers=["CPUExecutionProvider"],
        )
        self.names = {i.name for i in self.session.get_inputs()}
        self.cls = self.tokenizer.token_to_id("<s>")
        self.sep = self.tokenizer.token_to_id("</s>")
        self.pad = self.tokenizer.token_to_id("<pad>")
        if None in (self.cls, self.sep, self.pad):
            raise ValueError("Unexpected publisher tokenizer special tokens")

    def encode(self, texts):
        embeddings = []
        for text in texts:
            ids = self.tokenizer.encode(text, add_special_tokens=False).ids
            chunks = [ids[i : i + 126] for i in range(0, len(ids), 126)] or [[]]
            pooled = []
            for offset in range(0, len(chunks), 8):
                batch = [[self.cls, *c, self.sep] for c in chunks[offset : offset + 8]]
                width = max(map(len, batch))
                tokens = np.array(
                    [row + [self.pad] * (width - len(row)) for row in batch], dtype=np.int64
                )
                mask = np.array(
                    [[1] * len(row) + [0] * (width - len(row)) for row in batch], dtype=np.int64
                )
                inputs = {
                    "input_ids": tokens,
                    "attention_mask": mask,
                    "token_type_ids": np.zeros_like(tokens),
                }
                hidden = self.session.run(
                    None, {k: v for k, v in inputs.items() if k in self.names}
                )[0]
                if hidden.ndim != 3 or hidden.shape[:2] != tokens.shape:
                    raise ValueError("Unexpected publisher encoder output")
                pooled.extend(
                    (hidden * mask[..., None]).sum(axis=1) / mask.sum(axis=1, keepdims=True)
                )
            vector = np.mean(pooled, axis=0)
            embeddings.append(vector / max(float(np.linalg.norm(vector)), 1e-12))
        return np.asarray(embeddings, dtype=np.float32)


@lru_cache(maxsize=1)
def encoder():
    return MiniLM()


def inputs(name, texts, cache=False):
    if name != "minilm_lr":
        return texts
    if not cache:
        return encoder().encode(texts)
    folder = ROOT / "embeddings"
    folder.mkdir(exist_ok=True)
    result = []
    for text in texts:
        path = folder / (hashlib.sha256(text.encode()).hexdigest() + ".npy")
        if path.exists():
            vector = np.load(path, allow_pickle=False)
        else:
            vector = encoder().encode([text])[0]
            np.save(path, vector, allow_pickle=False)
        if vector.shape != (384,) or not np.isfinite(vector).all():
            raise ValueError("Invalid locally cached embedding")
        result.append(vector)
    return np.array(result)


def build(name):
    classifier = (
        LinearSVC(C=1, max_iter=5000, random_state=42, class_weight="balanced")
        if name == "word_svm"
        else LogisticRegression(C=4, max_iter=1000, random_state=42, class_weight="balanced")
    )
    if name == "minilm_lr":
        return Pipeline([("classifier", classifier)])
    vectorizer = TfidfVectorizer(
        preprocessor=normalize_for_model,
        lowercase=False,
        analyzer="char_wb" if name == "char_lr" else "word",
        ngram_range=(3, 5) if name == "char_lr" else (1, 2),
        max_features=30000 if name == "char_lr" else 20000,
        sublinear_tf=True,
    )
    return Pipeline([("tfidf", vectorizer), ("classifier", classifier)])


def calibrate(base, x, y):
    # A single evaluation fold covers the independent calibration partition.
    # FrozenEstimator.fit is a no-op: none of these documents fit the base model.
    indices = np.arange(len(y))
    model = CalibratedClassifierCV(FrozenEstimator(base), method="sigmoid", cv=[(indices, indices)])
    with warnings.catch_warnings():
        # Weighting ONLY the calibration is intentional. The base classifier
        # already used balanced class weights on its separate training data.
        warnings.filterwarnings(
            "ignore", message="Since FrozenEstimator does not appear to accept sample_weight"
        )
        model.fit(x, y, sample_weight=compute_sample_weight("balanced", y))
    return model


def policy_categories(texts, probabilities, classes, threshold, margin):
    result = []
    for text, p in zip(texts, probabilities, strict=True):
        best = np.argsort(p)
        insufficient = len(normalize_text(text)) < 25 or len(re.findall(r"[^\W\d_]{2,}", text)) < 6
        result.append(
            "unknown"
            if insufficient or p[best[-1]] < threshold or p[best[-1]] - p[best[-2]] < margin
            else str(classes[best[-1]])
        )
    return result


def choose_policy(model, name, rows, probes):
    texts = [r["text"] for r in rows]
    probabilities = model.predict_proba(inputs(name, texts, cache=True))
    probe_prob = model.predict_proba(inputs(name, probes, cache=True))
    candidates = []
    for threshold in (0.35, 0.5, 0.65, 0.8, 0.9):
        for margin in (0.0, 0.1):
            known = policy_categories(texts, probabilities, model.classes_, threshold, margin)
            unknown = policy_categories(probes, probe_prob, model.classes_, threshold, margin)
            recall = np.mean(
                [
                    np.mean(
                        [
                            p == label
                            for r, p in zip(rows, known, strict=True)
                            if r["label"] == label
                        ]
                    )
                    for label in LABELS
                ]
            )
            rejected = sum(p == "unknown" for p in unknown) / len(unknown)
            candidates.append(
                {
                    "threshold": threshold,
                    "margin": margin,
                    "known_macro_correct_acceptance": float(recall),
                    "probe_rejection": rejected,
                    "utility": float((recall + rejected) / 2),
                }
            )
    return max(
        candidates,
        key=lambda p: (
            p["utility"],
            p["known_macro_correct_acceptance"],
            p["threshold"],
            p["margin"],
        ),
    ), candidates


def probability_metrics(expected, probabilities, classes):
    indexes = {c: i for i, c in enumerate(classes)}
    targets = np.zeros_like(probabilities)
    targets[np.arange(len(expected)), [indexes[x] for x in expected]] = 1
    confidence = np.max(probabilities, axis=1)
    correct = np.asarray(classes)[np.argmax(probabilities, axis=1)] == np.asarray(expected)
    ece = 0.0
    bins = []
    for low, high in zip(np.linspace(0, 1, 11)[:-1], np.linspace(0, 1, 11)[1:], strict=True):
        selected = (confidence >= low) & (confidence < high if high < 1 else confidence <= high)
        if np.any(selected):
            gap = abs(float(correct[selected].mean() - confidence[selected].mean()))
            ece += selected.mean() * gap
            bins.append(
                {
                    "low": float(low),
                    "high": float(high),
                    "n": int(selected.sum()),
                    "accuracy": float(correct[selected].mean()),
                    "confidence": float(confidence[selected].mean()),
                }
            )
    return {
        "log_loss": float(
            log_loss(
                expected,
                probabilities[:, np.argsort(classes)],
                labels=np.asarray(classes)[np.argsort(classes)].tolist(),
            )
        ),
        "multiclass_brier_sum": float(np.mean(np.sum((targets - probabilities) ** 2, axis=1))),
        "ece_10_bins": float(ece),
        "reliability_bins": bins,
    }


def scores(rows, raw, probabilities, classes, policy):
    truth = [r["label"] for r in rows]
    observed = [c for c in LABELS if c in truth]
    accepted = [i for i, p in enumerate(policy) if p != "unknown"]
    matrix_labels = list(LABELS) + ["unknown"]
    report = classification_report(
        truth, raw, labels=list(LABELS), zero_division=0, output_dict=True
    )
    observed_report = classification_report(
        truth, raw, labels=observed, zero_division=0, output_dict=True
    )
    return {
        "n": len(rows),
        "observed_labels": observed,
        "accuracy": float(accuracy_score(truth, raw)),
        "report_all_five": report,
        "macro_f1_observed_classes": observed_report["macro avg"]["f1-score"],
        "weighted_f1": report["weighted avg"]["f1-score"],
        "raw_confusion_matrix": confusion_matrix(truth, raw, labels=list(LABELS)).tolist(),
        "matrix_labels": matrix_labels,
        "policy_confusion_matrix": confusion_matrix(truth, policy, labels=matrix_labels).tolist(),
        "policy_accuracy_counting_abstention_as_error": sum(
            a == b for a, b in zip(truth, policy, strict=True)
        )
        / len(truth),
        "coverage": len(accepted) / len(rows),
        "accepted_accuracy": sum(policy[i] == truth[i] for i in accepted) / len(accepted)
        if accepted
        else None,
        "probability": probability_metrics(truth, probabilities, classes),
    }


def compact_vocabulary(model):
    """Keep identical feature indexes without one NumPy scalar file per token."""
    if isinstance(model, Pipeline) and "tfidf" in model.named_steps:
        vectorizer = model.named_steps["tfidf"]
        vectorizer.vocabulary_ = {
            token: int(index) for token, index in vectorizer.vocabulary_.items()
        }
    elif isinstance(model, FrozenEstimator):
        compact_vocabulary(model.estimator)
    elif isinstance(model, CalibratedClassifierCV):
        compact_vocabulary(model.estimator)
        for classifier in model.calibrated_classifiers_:
            compact_vocabulary(classifier.estimator)


def save_local(name, base, calibrated, metadata):
    if name not in NAMES:
        raise ValueError("Unknown research candidate")
    directory = ROOT / "models" / name
    directory.mkdir(parents=True, exist_ok=False)
    for key, model in [("base", base), ("calibrated", calibrated)]:
        compact_vocabulary(model)
        payload = sio.dumps(model, compression=zipfile.ZIP_DEFLATED)
        unknown = set(sio.get_untrusted_types(data=payload))
        if unknown - TRUST:
            raise ValueError(f"Unexpected local artifact types: {unknown - TRUST}")
        (directory / (key + ".skops")).write_bytes(payload)
        metadata[key + "_sha256"] = hashlib.sha256(payload).hexdigest()
    (directory / "metadata.json").write_text(json.dumps(metadata, indent=2) + "\n")


def load_local(name, *, calibrated_only=False):
    if name not in NAMES:
        raise ValueError("Unknown research candidate")
    directory = ROOT / "models" / name
    metadata = json.loads((directory / "metadata.json").read_text())
    models = []
    for key in ["calibrated"] if calibrated_only else ["base", "calibrated"]:
        path = directory / (key + ".skops")
        if digest(path) != metadata[key + "_sha256"]:
            raise ValueError("Research model integrity failed")
        content = path.read_bytes()
        if set(sio.get_untrusted_types(data=content)) - TRUST:
            raise ValueError("Untrusted research artifact type")
        models.append(sio.loads(content, trusted=sorted(TRUST)))
    return (*models, metadata)
