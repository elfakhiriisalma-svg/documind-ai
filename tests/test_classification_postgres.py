"""Real PostgreSQL durability, cross-operation row locks, and OCR plus ML tests."""

import shutil
from concurrent.futures import ThreadPoolExecutor
from threading import Event
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from backend.app.core.config import get_settings
from backend.app.models.document import Document
from backend.app.services import classifications
from scripts.verify_classification import CERTIFICATE
from scripts.verify_ocr import INVOICE, invoice_image
from tests.test_classification_api import ready_document
from tests.test_extraction_postgres import build_app

pytestmark = pytest.mark.integration


def test_classification_survives_postgres_pool_and_app_restart(
    postgres_engine,
    test_settings,
    trained_model,
):
    test_settings.classification_model_dir = trained_model[0]
    with TestClient(build_app(postgres_engine, test_settings)) as client:
        path = ready_document(client)
        assert client.post(path + "/classify").status_code == 200
        before = client.get(path + "/classification").json()
        text_before = client.get(path + "/text").json()
    with Session(postgres_engine) as db:
        record = db.get(Document, UUID(path.rsplit("/", 1)[1]))
        assert record.classification_category == "invoice"
        assert record.classified_at.tzinfo is not None
        assert record.classification_source_sha256
    postgres_engine.dispose()
    with TestClient(build_app(postgres_engine, test_settings)) as restarted:
        assert restarted.get(path + "/classification").json() == before
        assert restarted.get(path + "/text").json() == text_before


def test_concurrent_classification_and_extraction_share_row_lock(
    postgres_engine,
    test_settings,
    trained_model,
    monkeypatch,
):
    test_settings.classification_model_dir = trained_model[0]
    entered, release = Event(), Event()
    actual = classifications.predict

    def pause_prediction(*args):
        entered.set()
        assert release.wait(timeout=15)
        return actual(*args)

    monkeypatch.setattr(classifications, "predict", pause_prediction)
    with TestClient(build_app(postgres_engine, test_settings)) as client:
        path = ready_document(client)
        with ThreadPoolExecutor(max_workers=1) as workers:
            first = workers.submit(client.post, path + "/classify")
            try:
                assert entered.wait(timeout=15)
                assert client.post(path + "/classify").status_code == 409
                assert client.post(path + "/extract?reprocess=true").status_code == 409
            finally:
                release.set()
            assert first.result(timeout=15).status_code == 200


@pytest.mark.ocr_integration
@pytest.mark.parametrize(("text", "expected"), [(INVOICE, "invoice"), (CERTIFICATE, "certificate")])
def test_real_ocr_then_trained_ml_then_postgres(
    postgres_engine,
    test_settings,
    trained_model,
    text,
    expected,
):
    test_settings.tesseract_cmd = get_settings().tesseract_cmd
    if not shutil.which(test_settings.tesseract_cmd):
        pytest.skip("Native Tesseract is required for this real OCR integration test.")
    test_settings.classification_model_dir = trained_model[0]
    with TestClient(build_app(postgres_engine, test_settings)) as client:
        document = client.post(
            "/api/documents",
            files={"file": (f"real-{expected}.png", invoice_image(text), "image/png")},
        ).json()
        path = f"/api/documents/{document['id']}"
        extracted = client.post(path + "/extract")
        assert extracted.status_code == 200 and extracted.json()["method"] == "ocr"
        response = client.post(path + "/classify")
        assert response.status_code == 200, response.text
        assert response.json()["category"] == expected
        assert response.json()["status"] == "classified"
        assert (
            client.get(path + "/text").json()["extracted_text"]
            == extracted.json()["extracted_text"]
        )
        assert client.get(path + "/classification").json()["category"] == expected
    with Session(postgres_engine) as db:
        record = db.get(Document, UUID(document["id"]))
        assert record.classification_category == expected and record.status == "processed"
