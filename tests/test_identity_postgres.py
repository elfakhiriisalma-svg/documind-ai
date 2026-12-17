"""Run security scenarios against isolated native PostgreSQL schemas."""

import inspect
import json
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient

from tests import test_identity as scenarios

pytest_plugins = ["tests.test_identity"]

pytestmark = pytest.mark.integration


@pytest.fixture
def migrated_engine(postgres_engine):
    return postgres_engine


@pytest.mark.parametrize(
    "scenario",
    [
        "test_isolation_lists_stats_download_jobs_and_all_document_stages",
        "test_password_reset_revokes_sessions_and_cannot_be_reused",
        "test_ingress_auth_idempotency_and_user_scope",
        "test_archive_is_reversible_and_preserves_original",
    ],
)
def test_native_identity_scenarios(scenario, request):
    function = getattr(scenarios, scenario)
    arguments = {
        name: request.getfixturevalue(name) for name in inspect.signature(function).parameters
    }
    function(**arguments)


def test_native_ingress_duplicate_delivery_is_serialized(identity_app, sample_files, test_settings):
    with TestClient(identity_app) as owner:
        scenarios.login(owner)
        uid = owner.get("/api/auth/me").json()["user"]["id"]
        assert owner.post("/api/platform/workflow/ingress-key").status_code == 200
        key = json.loads(
            next(test_settings.integration_credentials_dir.glob(uid + "-*.json")).read_text()
        )["value"]

        def deliver():
            with TestClient(identity_app) as external:
                return external.post(
                    "/api/integrations/documents",
                    headers={"X-Integration-Key": key, "Idempotency-Key": "same-concurrent-event"},
                    files={"file": ("concurrent.pdf", sample_files["pdf"], "application/pdf")},
                )

        with ThreadPoolExecutor(max_workers=2) as workers:
            results = list(workers.map(lambda _: deliver(), range(2)))
        assert all(r.status_code == 200 for r in results), [r.status_code for r in results]
        assert len({r.json()["document_id"] for r in results}) == 1
        assert sorted(r.json()["cached"] for r in results) == [False, True]
        assert owner.get("/api/platform/documents").json()["total"] == 1
        assert owner.get("/api/platform/jobs").json()["total"] == 1


def test_native_folder_importer_recovers_lost_delivery_receipt(
    identity_app, sample_files, test_settings, tmp_path
):
    import httpx

    from scripts.folder_automation import FolderImporter, load_credential

    inbox = tmp_path / "inbox"
    inbox.mkdir()
    original = inbox / "fictional.pdf"
    original.write_bytes(sample_files["pdf"])
    with TestClient(identity_app) as owner, TestClient(identity_app) as ingress:
        scenarios.login(owner)
        uid = owner.get("/api/auth/me").json()["user"]["id"]
        owner.post("/api/platform/workflow/ingress-key").raise_for_status()
        credential_file = next(test_settings.integration_credentials_dir.glob(uid + "-*.json"))
        credential = load_credential(credential_file)
        deliveries = []

        def transport(request):
            response = ingress.request(
                request.method,
                str(request.url),
                headers=dict(request.headers),
                content=request.read(),
            )
            deliveries.append(response.status_code)
            response.raise_for_status()
            if len(deliveries) == 1:
                # PostgreSQL has committed. Deliberately discard the reply only.
                raise httpx.ReadTimeout("simulated lost reply", request=request)
            return httpx.Response(response.status_code, json=response.json())

        importer = FolderImporter(inbox, tmp_path / "state", credential)
        with (
            importer.open_ledger() as db,
            httpx.Client(
                base_url=credential["base_url"],
                headers={"X-Integration-Key": credential["value"]},
                transport=httpx.MockTransport(transport),
            ) as client,
        ):
            importer.scan(client, db, timestamp=0)
            assert importer.scan(client, db, timestamp=2)["retry"] == 1
            assert owner.get("/api/platform/jobs").json()["total"] == 1
            restarted = FolderImporter(inbox, tmp_path / "state", credential)
            restarted.scan(client, db, timestamp=7)
            assert restarted.scan(client, db, timestamp=9)["accepted"] == 1
            assert deliveries == [200, 200]
            assert owner.get("/api/platform/jobs").json()["total"] == 1
            assert owner.get("/api/platform/documents").json()["total"] == 1
            assert original.read_bytes() == sample_files["pdf"]
