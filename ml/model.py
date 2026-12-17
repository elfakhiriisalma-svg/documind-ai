"""Trainable sklearn pipeline and conservative, probability-aware local inference."""

import re
from dataclasses import dataclass

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline

from ml.preprocessing import normalize_for_model, normalize_text

PREPROCESSING_VERSION = "1"
MIN_MARGIN = 0.10
MIN_COVERAGE = 0.15


class ClassificationError(Exception):
    def __init__(self, code: str, message: str, http_status: int = 503):
        super().__init__(message)
        self.code, self.message, self.http_status = code, message, http_status


@dataclass(frozen=True)
class Prediction:
    category: str
    candidate_category: str | None
    confidence: float | None
    status: str
    reason: str | None


def build_pipeline() -> Pipeline:
    # A modest linear model fixed before looking at the final test partition.
    return Pipeline(
        [
            (
                "tfidf",
                TfidfVectorizer(
                    preprocessor=normalize_for_model,
                    lowercase=False,
                    ngram_range=(1, 2),
                    sublinear_tf=True,
                    max_features=20_000,
                ),
            ),
            ("classifier", LogisticRegression(C=4.0, max_iter=1000, random_state=42)),
        ]
    )


def predict(pipeline: Pipeline, text: str, threshold: float) -> Prediction:
    if not isinstance(text, str):
        raise ClassificationError("invalid_text", "Extracted text must be a string.", 422)
    normalized = normalize_text(text)
    words = re.findall(r"[^\W\d_]{2,}", normalized, re.UNICODE)
    if len(normalized) < 25 or len(words) < 6:
        return Prediction("unknown", None, None, "needs_review", "insufficient_text")
    try:
        return _predict_usable(pipeline, text, threshold)
    except Exception as exc:
        raise ClassificationError(
            "inference_error",
            "The local model could not classify this text. Verify or retrain the model.",
        ) from exc


def _predict_usable(pipeline: Pipeline, text: str, threshold: float) -> Prediction:
    vectorizer = pipeline.named_steps["tfidf"]
    features = vectorizer.transform([text])
    tokens = vectorizer.build_analyzer()(text)
    coverage = sum(token in vectorizer.vocabulary_ for token in tokens) / max(1, len(tokens))
    probabilities = pipeline.named_steps["classifier"].predict_proba(features)[0]
    order = np.argsort(probabilities)
    best = int(order[-1])
    confidence = float(probabilities[best])
    label = str(pipeline.classes_[best])
    margin = confidence - float(probabilities[int(order[-2])])
    reason = None
    if features.nnz == 0 or coverage < MIN_COVERAGE:
        reason = "unfamiliar_vocabulary"
    elif confidence < threshold:
        reason = "low_confidence"
    elif margin < MIN_MARGIN:
        reason = "ambiguous_prediction"
    return Prediction(
        "unknown" if reason else label,
        label,
        confidence,
        "needs_review" if reason else "classified",
        reason,
    )
