"""UI interaction tests against real isolated API and trained local model."""

from unittest.mock import Mock

import httpx
import pytest
from streamlit.testing.v1 import AppTest

from backend.app.core.config import PROJECT_ROOT
from backend.app.services import classifications
from frontend.api import ApiError, classify_document
from ml.model import ClassificationError
from tests.test_classification_api import ready_document


def dashboard(client, monkeypatch):
    path = ready_document(client)

    def request(method, url, **kwargs):
        kwargs.pop("timeout", None)
        return client.request(method, httpx.URL(url).raw_path.decode(), **kwargs)

    monkeypatch.setattr(httpx, "request", request)
    app = AppTest.from_file(str(PROJECT_ROOT / "frontend/app.py")).run(timeout=20)
    assert not app.exception
    return app, path


def click_classify(app):
    next(button for button in app.button if button.label == "Classify Document").click().run(
        timeout=20
    )
    assert not app.exception


def test_classification_ui_actual_prediction_metadata_and_history(
    classification_client, monkeypatch
):
    app, path = dashboard(classification_client, monkeypatch)
    click_classify(app)
    result = classification_client.get(path + "/classification").json()
    assert any("Invoice" in item.value for item in app.success)
    confidence = next(item for item in app.metric if item.label == "Model confidence estimate")
    assert confidence.value == f"{result['confidence']:.1%}"
    assert any(result["model_version"] in item.value for item in app.caption)
    assert any("Classified (UTC)" in item.value for item in app.caption)
    assert app.dataframe[0].value.iloc[0]["Classification"] == "invoice"
    assert app.code and app.get("download_button")  # Existing extraction display remains.
    click_classify(app)
    assert any("Stored classification loaded" in item.value for item in app.success)


def test_low_confidence_warning_does_not_present_candidate_as_fact(
    classification_client,
    test_settings,
    monkeypatch,
):
    test_settings.classification_confidence_threshold = 0.99
    app, _ = dashboard(classification_client, monkeypatch)
    click_classify(app)
    assert any("Unknown" in item.value and "review" in item.value for item in app.warning)
    assert not any("Predicted category:" in item.value for item in app.success)
    assert app.dataframe[0].value.iloc[0]["Classification"] == "unknown"


def test_ui_failed_reclassification_retains_saved_result(classification_client, monkeypatch):
    app, _ = dashboard(classification_client, monkeypatch)
    click_classify(app)
    monkeypatch.setattr(
        classifications,
        "load_current",
        Mock(side_effect=ClassificationError("model_missing", "No model available.")),
    )
    next(box for box in app.checkbox if box.label.startswith("Reclassify")).check().run()
    click_classify(app)
    assert any(
        "previous successful classification is preserved" in item.value for item in app.error
    )
    assert any("Predicted category: Invoice" in item.value for item in app.success)


def test_classification_timeout_explains_unknown_outcome(monkeypatch):
    request = Mock(side_effect=httpx.ReadTimeout("timeout"))
    monkeypatch.setattr(httpx, "request", request)
    with pytest.raises(ApiError, match="Classification outcome is unknown"):
        classify_document("http://test", "id")
    assert request.call_count == 1
