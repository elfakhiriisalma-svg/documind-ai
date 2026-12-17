"""Research leakage, frozen calibration, abstention and artifact safety checks."""

import json

import numpy as np
import pytest

from experiments import classifiers
from experiments.classifiers import build, calibrate, policy_categories, probability_metrics
from experiments.generalization_data import ROOT, group_rows, view
from ml.dataset import LABELS


def toy_rows():
    terms = {
        "invoice": "invoice supplier total tax payment",
        "contract": "contract agreement parties obligations signature",
        "certificate": "certificate attests completion award institution",
        "form": "form application applicant address checkbox",
        "other": "recipe kitchen lentils soup cooking",
    }
    return [
        (f"{text} sample {index}", label) for label, text in terms.items() for index in range(3)
    ]


def test_common_view_is_bounded_and_contains_only_source_words():
    source = "  ".join(str(i) for i in range(500))
    assert view(source).split() == list(map(str, range(400)))
    assert view("école\ncontrat") == "école contrat"


def test_issuer_and_exact_duplicates_stay_in_one_group():
    rows = [
        {
            "id": "a",
            "source": "cuad",
            "issuer": "example",
            "label": "contract",
            "text": "Agreement for supply of machinery between two parties",
        },
        {
            "id": "b",
            "source": "cuad",
            "issuer": "example",
            "label": "contract",
            "text": "Lease and tenancy conditions for commercial offices",
        },
        {
            "id": "c",
            "source": "cuad",
            "issuer": "other",
            "label": "contract",
            "text": "Agreement for supply of machinery between two parties",
        },
        {
            "id": "d",
            "source": "xfund-fr",
            "issuer": None,
            "label": "form",
            "text": "Nom du candidat adresse et demande de logement",
        },
    ]
    unique, audit = group_rows(rows)
    assert audit["exact_prefix_duplicates_removed"] == 1
    assert len(unique) == 3
    assert unique[0]["group"] == unique[1]["group"]
    assert unique[0]["group"] != unique[2]["group"]


def test_conflicting_source_mapping_cannot_cross_near_duplicate_group():
    rows = [
        {
            "id": str(i),
            "source": "source",
            "issuer": None,
            "label": label,
            "text": "Identical text with enough characters for a duplicate source",
        }
        for i, label in enumerate(["contract", "form"])
    ]
    with pytest.raises(ValueError, match="Conflicting"):
        group_rows(rows)


def test_calibration_does_not_fit_the_vectorizer_or_base_classifier():
    from threadpoolctl import threadpool_limits

    pairs = toy_rows()
    texts, labels = map(list, zip(*pairs, strict=True))
    with threadpool_limits(limits=1, user_api="blas"):
        base = build("word_lr").fit(texts, labels)
        coefficients = base.named_steps["classifier"].coef_.copy()
        vocabulary = base.named_steps["tfidf"].vocabulary_.copy()
        calibrated = calibrate(base, [t + " neverintrain" for t in texts], labels)
    assert np.array_equal(base.named_steps["classifier"].coef_, coefficients)
    assert base.named_steps["tfidf"].vocabulary_ == vocabulary
    assert "neverintrain" not in vocabulary
    probabilities = calibrated.predict_proba([texts[0]])
    assert probabilities.shape == (1, 5)
    assert probabilities.sum() == pytest.approx(1)


@pytest.mark.parametrize(
    ("text", "probabilities", "threshold", "margin", "expected"),
    [
        ("ABC 123", [0.9, 0.025, 0.025, 0.025, 0.025], 0.35, 0.1, "unknown"),
        (
            "This document contains enough readable words for classification",
            [0.9, 0.025, 0.025, 0.025, 0.025],
            0.35,
            0.1,
            "invoice",
        ),
        (
            "This document contains enough readable words for classification",
            [0.4, 0.4, 0.1, 0.05, 0.05],
            0.35,
            0.1,
            "unknown",
        ),
        (
            "This document contains enough readable words for classification",
            [0.4, 0.3, 0.1, 0.1, 0.1],
            0.65,
            0.0,
            "unknown",
        ),
    ],
)
def test_unknown_policy_rejects_short_low_confidence_and_ambiguous_input(
    text, probabilities, threshold, margin, expected
):
    assert policy_categories(
        [text], np.array([probabilities]), np.array(LABELS), threshold, margin
    ) == [expected]


def test_probability_scores_have_explicit_multiclass_definitions():
    probabilities = np.eye(5)[[0, 1]]
    result = probability_metrics(["invoice", "contract"], probabilities, np.array(LABELS))
    assert result["multiclass_brier_sum"] == 0
    assert result["ece_10_bins"] == 0
    assert result["log_loss"] < 1e-10


def test_research_artifact_integrity_and_trust(tmp_path, monkeypatch):
    pairs = toy_rows()
    texts, labels = map(list, zip(*pairs, strict=True))
    from threadpoolctl import threadpool_limits

    with threadpool_limits(limits=1, user_api="blas"):
        base = build("word_lr").fit(texts, labels)
        calibrated = calibrate(base, texts, labels)
    monkeypatch.setattr(classifiers, "ROOT", tmp_path)
    classifiers.save_local("word_lr", base, calibrated, {})
    restored, _, _ = classifiers.load_local("word_lr")
    assert restored.predict(texts).tolist() == base.predict(texts).tolist()
    target = tmp_path / "models/word_lr/calibrated.skops"
    target.write_bytes(target.read_bytes() + b"altered")
    with pytest.raises(ValueError, match="integrity"):
        classifiers.load_local("word_lr")
    with pytest.raises(ValueError, match="Unknown"):
        classifiers.load_local("../foreign")
    with pytest.raises(ValueError, match="Unknown"):
        classifiers.save_local("../foreign", base, calibrated, {})


def test_real_research_groups_and_texts_are_disjoint_when_prepared():
    from experiments.generalization_data import load_parts

    if not (ROOT / "prepared.json").exists():
        pytest.skip("Prepare licensed research data explicitly; no downloads during tests")
    parts = load_parts(allow_test=True)
    groups = {k: {r["group"] for r in v} for k, v in parts.items()}
    texts = {k: {view(r["text"]) for r in v} for k, v in parts.items()}
    for a in parts:
        for b in parts:
            if a != b:
                assert not groups[a] & groups[b]
                assert not texts[a] & texts[b]
    assert set(r["label"] for r in parts["test"]) == {"contract", "form"}
    assert all(r["source"] != "synthetic-legacy" for r in parts["test"])


def test_real_encoder_runs_without_remote_code_when_available():
    pytest.importorskip("onnxruntime")
    if not (ROOT / "encoder/tokenizer.json").exists():
        pytest.skip("Pinned encoder is optional; fetch explicitly before this integration check")
    vectors = classifiers.encoder().encode(
        [
            "Invoice for consulting services and total payment",
            "Formulaire de demande de logement pour le candidat",
        ]
    )
    assert vectors.shape == (2, 384)
    assert np.isfinite(vectors).all()
    assert np.linalg.norm(vectors, axis=1) == pytest.approx([1, 1], abs=1e-5)
    assert not np.allclose(vectors[0], vectors[1])


def test_frozen_selection_and_results_remain_consistent_when_present():
    from backend.app.core.config import PROJECT_ROOT

    result_path = PROJECT_ROOT / "docs/generalization/results.json"
    if not result_path.exists():
        pytest.skip("Final evaluation is run explicitly only after selection is frozen")
    selection = json.loads((PROJECT_ROOT / "datasets/generalization_v1/selection.json").read_text())
    result = json.loads(result_path.read_text())
    assert result["selected_before_test"] == selection["selected"]
    assert not result["production_promoted"]
    assert result["test_n"] == 106


def test_compact_vocabulary_preserves_all_predictions():
    from threadpoolctl import threadpool_limits

    pairs = toy_rows()
    texts, labels = map(list, zip(*pairs, strict=True))
    with threadpool_limits(limits=1, user_api="blas"):
        model = build("word_lr").fit(texts, labels)
    vectorizer = model.named_steps["tfidf"]
    vectorizer.vocabulary_ = {key: np.int64(value) for key, value in vectorizer.vocabulary_.items()}
    before = model.predict_proba(texts)
    classifiers.compact_vocabulary(model)
    assert all(type(value) is int for value in vectorizer.vocabulary_.values())
    assert np.array_equal(model.predict_proba(texts), before)
