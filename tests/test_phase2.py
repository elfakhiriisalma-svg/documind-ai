"""Regression tests for the local worker and frozen benchmark protocol."""

import os
import time
from unittest.mock import Mock

import httpx
import pytest
from PIL import Image

from backend.app.services import text_extraction
from backend.app.services.field_extraction import extract_fields
from benchmarks.corpus import leakage_audit, load_split
from benchmarks.metrics import edit_distance, recognition_counts, recognition_rates
from scripts.automation_worker import local_url, process_pending
from tests.test_automation import automation_client as automation_client
from tests.test_automation import claim, expire, queue, stage, upload


@pytest.mark.parametrize(
    "url",
    [
        "https://127.0.0.1:8000",
        "http://example.com",
        "http://user:secret@localhost",
        "http://localhost/a",
        "http://localhost?token=x",
    ],
)
def test_worker_rejects_remote_or_credential_urls(url):
    with pytest.raises(ValueError):
        local_url(url)


def test_worker_runs_existing_services_without_human_approval(automation_client):
    client = automation_client
    identifier = upload(client)
    job = queue(client, identifier)["job"]
    ready = Mock()
    assert process_pending(client, "python-test", on_ready=ready) == 1
    ready.assert_called_once()
    saved = client.get(f"/api/automation/jobs/{job['id']}").json()
    assert saved["status"] == "ready_for_review"
    assert client.get(f"/api/documents/{identifier}/review").json()["revision"] == 0
    assert process_pending(client, "python-test") == 0
    assert (
        client.get(f"/api/documents/{identifier}/fields").json()["data"]["total_amount"] == "2500"
    )


def test_worker_handles_unknown_without_inventing_fields(automation_client):
    identifier = upload(automation_client, "ABC 123")
    job = queue(automation_client, identifier)["job"]
    process_pending(automation_client, "python-test")
    assert (
        automation_client.get(f"/api/automation/jobs/{job['id']}").json()["status"]
        == "needs_review"
    )
    assert automation_client.get(f"/api/documents/{identifier}/fields").json()["data"] is None


def test_worker_recovers_expired_lease_and_saved_ocr(
    automation_client, migrated_engine, monkeypatch
):
    client = automation_client
    identifier = upload(client)
    job_id = queue(client, identifier)["job"]["id"]
    token = claim(client, job_id)["lease_token"]
    assert stage(client, job_id, token, "extract").json()["ok"]
    before = client.get(f"/api/documents/{identifier}/text").json()
    expire(migrated_engine, job_id, lease=True)
    from backend.app.services import extractions

    forbidden = Mock(side_effect=AssertionError("Completed OCR must not rerun"))
    monkeypatch.setattr(extractions, "extract_text", forbidden)
    assert process_pending(client, "replacement-worker") == 1
    assert client.get(f"/api/automation/jobs/{job_id}").json()["attempts"] == 2
    assert client.get(f"/api/documents/{identifier}/text").json() == before
    forbidden.assert_not_called()


def test_worker_readiness_requires_authenticated_valid_queue():
    ready = Mock()
    for status, payload in [(401, {}), (200, {"jobs": "wrong"})]:
        with httpx.Client(
            base_url="http://localhost",
            transport=httpx.MockTransport(lambda r: httpx.Response(status, json=payload)),
        ) as client:
            with pytest.raises((httpx.HTTPError, ValueError)):
                process_pending(client, "test", on_ready=ready)
    ready.assert_not_called()


def test_edit_metrics_are_micro_counts_and_keep_punctuation():
    assert edit_distance("kitten", "sitting") == 3
    assert edit_distance([], ["insertion"]) == 1
    counts = recognition_counts("cafe\u0301  total: 100", "café total 100")
    assert counts["character_errors"] == 1
    assert counts["word_errors"] == 1
    assert recognition_rates(counts)["wer"] == pytest.approx(1 / 3)
    assert recognition_rates(recognition_counts("", "")) == {"cer": 0, "wer": 0}


def test_optional_ocr_example_configuration_accepts_blank_values():
    from backend.app.core.config import Settings

    settings = Settings(_env_file=None, ocr_additional_language="", ocr_tessdata_dir="")
    assert settings.ocr_additional_language is None
    assert settings.ocr_tessdata_dir is None


def test_frozen_corpus_has_complete_annotations_and_no_old_duplicates():
    assert len(load_split("development")) == 20
    assert len(load_split("test")) == 30
    assert leakage_audit()["exact_duplicates"] == 0
    with pytest.raises(ValueError):
        load_split("train")


def test_semicolon_change_has_an_explicit_baseline():
    text = "INVOICE\nInvoice Date; 2026-03-19"
    assert extract_fields(text, "invoice", allow_semicolon=False).data.invoice_date is None
    assert str(extract_fields(text, "invoice").data.invoice_date) == "2026-03-19"


@pytest.mark.parametrize("fails", [False, True])
def test_ocr_languages_and_windows_prefix_restore(test_settings, monkeypatch, tmp_path, fails):
    monkeypatch.setattr(text_extraction.shutil, "which", lambda command: command)
    directory = tmp_path / "language data"
    test_settings.ocr_tessdata_dir = directory
    test_settings.ocr_language = "eng+fra"
    test_settings.ocr_additional_language = "fra"
    monkeypatch.setenv("TESSDATA_PREFIX", "old-prefix")

    def recognize(image, **kwargs):
        assert kwargs["lang"] == "eng+fra"
        assert os.environ["TESSDATA_PREFIX"] == str(directory.resolve())
        if fails:
            raise RuntimeError("timeout")
        return "école"

    monkeypatch.setattr(text_extraction.pytesseract, "image_to_string", recognize)
    with Image.new("L", (10, 10)) as image:
        if fails:
            with pytest.raises(text_extraction.ExtractionError):
                text_extraction.recognize_image(image, test_settings, time.monotonic() + 10)
        else:
            assert (
                text_extraction.recognize_image(image, test_settings, time.monotonic() + 10)
                == "école"
            )
    assert os.environ["TESSDATA_PREFIX"] == "old-prefix"
