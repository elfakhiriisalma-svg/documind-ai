"""Real training/inference and integrity checks; no network model or prediction mocks."""

import json
from collections import Counter
from unittest.mock import Mock

import pytest

from ml.artifacts import _deserialize, load_current
from ml.dataset import LABELS, load_dataset, split_groups
from ml.model import ClassificationError, predict
from ml.preprocessing import normalize_for_model, normalize_text
from scripts.train_classifier import train


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        ("  Facture\t123\r\nTotal : 2 500 MAD ", "Facture 123 Total : 2 500 MAD"),
        ("École Cafe\u0301 ＡＢＣ ２０２６", "École Café ABC 2026"),
        ("certifi-\ncat / 28/10/2026", "certificat / 28/10/2026"),
        ("INV-2026-001\x00\ufeff\u200b", "INV-2026-001"),
        ("", ""),
    ],
)
def test_conservative_preprocessing(source, expected):
    assert normalize_text(source) == expected
    assert normalize_text(normalize_text(source)) == expected
    assert normalize_for_model(source) == expected.casefold()


@pytest.mark.parametrize("text", [None, 5, b"invoice", ["text"]])
def test_preprocessing_rejects_nontext(text):
    with pytest.raises(TypeError):
        normalize_text(text)


def test_dataset_balanced_bilingual_and_groups_disjoint():
    rows = load_dataset()
    assert len(rows) == 120
    assert Counter(r["label"] for r in rows) == dict.fromkeys(LABELS, 24)
    assert Counter(r["language"] for r in rows) == {"en": 60, "fr": 60}
    partitions = split_groups(rows)
    assert partitions == split_groups(rows)
    assert partitions != split_groups(rows, seed=17)
    group_sets = {key: {r["group"] for r in value} for key, value in partitions.items()}
    assert not group_sets["train"] & group_sets["test"]
    assert not group_sets["train"] & group_sets["validation"]
    assert not group_sets["validation"] & group_sets["test"]
    assert Counter(r["label"] for r in partitions["test"]) == dict.fromkeys(LABELS, 4)


@pytest.mark.parametrize("problem", ["label", "language", "duplicate", "text", "id", "group"])
def test_dataset_invalid_rows_are_rejected(tmp_path, problem):
    rows = load_dataset()
    if problem == "duplicate":
        rows.append(rows[0].copy())
    elif problem == "group":
        rows[-1]["group"] = rows[0]["group"]
    else:
        rows[0][problem] = "unsupported" if problem in ("label", "language") else ""
    path = tmp_path / "bad.jsonl"
    path.write_text("\n".join(json.dumps(r) for r in rows), encoding="utf-8")
    with pytest.raises(ValueError, match="Invalid dataset row"):
        load_dataset(path)


def test_dataset_requires_all_labels_and_enough_groups(tmp_path):
    path = tmp_path / "small.jsonl"
    rows = [row for row in load_dataset() if row["label"] != "other"]
    path.write_text("\n".join(json.dumps(r) for r in rows), encoding="utf-8")
    with pytest.raises(ValueError, match="all five"):
        load_dataset(path)
    with pytest.raises(ValueError, match="six independent"):
        split_groups(load_dataset()[:2])


def test_training_beats_baseline_and_reports_final_holdout(trained_model):
    _, report = trained_model
    assert report["accuracy"] > report["dummy_accuracy"]
    score = report["classification_report"]["macro avg"]["f1-score"]
    assert score > report["dummy_macro_f1"]
    assert report["partitions"]["test"]["size"] == 20
    assert sum(map(sum, report["confusion_matrix"])) == 20
    assert report["threshold_selection"]["validation_unknown_count"] == 8


@pytest.mark.parametrize("label", LABELS)
def test_real_pipeline_inference_on_held_out_categories(trained_model, label):
    directory, report = trained_model
    pipeline, metadata = load_current(directory)
    rows = [row for row in report["held_out_predictions"] if row["label"] == label]
    assert rows and all(row["group"] not in report["partitions"]["train"]["groups"] for row in rows)
    # Closed-set category inference and probability-aware decision are tested separately.
    assert label in pipeline.predict([row["text"] for row in rows])
    for row in rows:
        result = predict(pipeline, row["text"], metadata["threshold"])
        assert result.category == row["category"]
        assert 0 <= result.confidence <= 1


@pytest.mark.parametrize("text", ["", " \x00 ", "INV 123", "123 2026 900 004 008 999 777"])
def test_empty_short_and_numeric_inputs_abstain(trained_model, text):
    pipeline, metadata = load_current(trained_model[0])
    result = predict(pipeline, text, metadata["threshold"])
    assert result.category == "unknown" and result.status == "needs_review"
    assert result.confidence is None


def test_unfamiliar_ambiguous_and_strict_threshold_abstain(trained_model):
    pipeline, metadata = load_current(trained_model[0])
    for text in (
        "quark gluon baryon boson hadron lepton neutrino fermion",
        "Invoice contract certificate application form. "
        "Invoice contract certificate application form.",
    ):
        assert predict(pipeline, text, metadata["threshold"]).status == "needs_review"
    row = trained_model[1]["held_out_predictions"][0]
    assert predict(pipeline, row["text"], 0.99).category == "unknown"
    with pytest.raises(ClassificationError, match="must be a string"):
        predict(pipeline, None, metadata["threshold"])


def test_training_and_inference_are_reproducible(trained_model, tmp_path):
    report = train(output=tmp_path / "second", report_path=None)
    assert report["held_out_predictions"] == trained_model[1]["held_out_predictions"]
    assert report["partitions"] == trained_model[1]["partitions"]


def test_missing_model_has_sanitized_error(tmp_path):
    with pytest.raises(ClassificationError) as caught:
        load_current(tmp_path)
    assert caught.value.code == "model_missing"
    assert str(tmp_path) not in caught.value.message


@pytest.mark.parametrize("target", ["pipeline.skops", "metadata.json", "current.json"])
def test_corrupt_artifacts_are_rejected(trained_model, tmp_path, target):
    import shutil

    root = tmp_path / "models"
    shutil.copytree(trained_model[0], root)
    directory = root / json.loads((root / "current.json").read_text())["version"]
    path = root / target if target == "current.json" else directory / target
    path.write_bytes(b"corrupt untrusted artifact")
    with pytest.raises(ClassificationError) as caught:
        load_current(root)
    assert caught.value.code == "model_load_error"


def test_manifest_cannot_escape_trusted_model_directory(tmp_path):
    (tmp_path / "current.json").write_text(json.dumps({"version": "../../foreign"}))
    with pytest.raises(ClassificationError) as caught:
        load_current(tmp_path)
    assert caught.value.code == "model_load_error"


def test_unapproved_types_never_reach_deserialization(trained_model, monkeypatch):
    _deserialize.cache_clear()
    loader = Mock(side_effect=AssertionError("Untrusted loader must not execute"))
    monkeypatch.setattr("ml.artifacts.sio.get_untrusted_types", lambda **kwargs: ["foreign.run"])
    monkeypatch.setattr("ml.artifacts.sio.loads", loader)
    with pytest.raises(ClassificationError):
        load_current(trained_model[0])
    loader.assert_not_called()
    _deserialize.cache_clear()


def test_incompatible_dependencies_fail_safely(trained_model, monkeypatch):
    monkeypatch.setattr("ml.artifacts.dependency_versions", lambda: {"sklearn": "foreign-version"})
    with pytest.raises(ClassificationError) as caught:
        load_current(trained_model[0])
    assert caught.value.code == "model_load_error"
