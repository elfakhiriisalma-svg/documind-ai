"""Exercise real authentication and ownership; no principal dependency override."""

from datetime import timedelta
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.core.config import get_settings
from backend.app.db.session import get_db
from backend.app.main import create_app
from backend.app.models.document import Document
from backend.app.models.identity import AccessToken, AuthSession, User
from backend.app.services.identity import PASSWORDS, hashed, now

PASSWORD = "Correct-Horse-Atlas-2026!"


@pytest.fixture(scope="module")
def password_hash():
    return PASSWORDS.hash(PASSWORD)


@pytest.fixture
def identity_app(migrated_engine, test_settings, password_hash):
    with Session(migrated_engine) as db:
        for name, role in [("admin", "admin"), ("alice", "user"), ("bob", "user")]:
            db.add(
                User(
                    email=name + "@example.test",
                    name=name.title(),
                    password_hash=password_hash,
                    role=role,
                )
            )
        db.commit()
    app = create_app()

    def database():
        with Session(migrated_engine) as db:
            yield db

    app.dependency_overrides[get_db] = database
    app.dependency_overrides[get_settings] = lambda: test_settings
    return app


def login(client, name="alice"):
    token = client.get("/api/auth/csrf").json()["csrf_token"]
    response = client.post(
        "/api/auth/login",
        json={"email": name + "@example.test", "password": PASSWORD},
        headers={"X-CSRF-Token": token},
    )
    assert response.status_code == 200, response.text
    client.headers["X-CSRF-Token"] = response.json()["csrf_token"]
    return response


@pytest.mark.parametrize(
    "path",
    [
        "/api/documents",
        "/api/workspace/summary",
        "/api/workspace/documents",
        "/api/platform/documents",
        "/api/platform/analytics",
        "/api/platform/jobs",
        "/api/platform/activity",
        "/api/platform/notifications",
        "/api/platform/admin/users",
        "/api/auth/me",
        "/docs",
        "/openapi.json",
    ],
)
def test_private_endpoints_require_login(identity_app, path):
    with TestClient(identity_app) as client:
        assert client.get(path).status_code == 401


def test_login_csrf_cookies_logout_revocation(identity_app, migrated_engine):
    with TestClient(identity_app) as c:
        assert (
            c.post(
                "/api/auth/login", json={"email": "alice@example.test", "password": PASSWORD}
            ).status_code
            == 403
        )
        response = login(c)
        assert "HttpOnly" in response.headers.get_list("set-cookie")[0]
        assert "SameSite=strict" in response.headers.get_list("set-cookie")[0]
        assert c.get("/api/auth/me").json()["user"]["role"] == "user"
        token = c.cookies["documind_session"]
        assert c.post("/api/auth/logout", headers={"X-CSRF-Token": "wrong"}).status_code == 403
        assert c.post("/api/auth/logout").status_code == 200
        assert c.get("/api/auth/me").status_code == 401
        with Session(migrated_engine) as db:
            assert db.get(AuthSession, hashed(token)) is None


def test_isolation_lists_stats_download_jobs_and_all_document_stages(identity_app, sample_files):
    with TestClient(identity_app) as alice, TestClient(identity_app) as bob:
        login(alice)
        login(bob, "bob")
        r = alice.post(
            "/api/documents",
            files={"file": ("private.pdf", sample_files["pdf"], "application/pdf")},
        )
        assert r.status_code == 201, r.text
        identifier = r.json()["id"]
        assert alice.get("/api/platform/analytics").json()["total_documents"] == 1
        assert bob.get("/api/documents").json()["total"] == 0
        assert bob.get("/api/workspace/summary").json()["total_documents"] == 0
        assert bob.get("/api/platform/documents").json()["total"] == 0
        for suffix in [
            "",
            "/text",
            "/classification",
            "/fields",
            "/preview",
            "/review",
            "/review/history",
            "/export/json",
            "/export/csv",
        ]:
            assert bob.get("/api/documents/" + identifier + suffix).status_code == 404, suffix
        assert bob.get("/api/platform/documents/" + identifier + "/original").status_code == 404
        for suffix in ["/extract", "/classify", "/extract-fields"]:
            assert bob.post("/api/documents/" + identifier + suffix).status_code == 404
        assert bob.post("/api/platform/documents/" + identifier + "/queue").status_code == 404
        assert (
            alice.get("/api/platform/documents/" + identifier + "/original").content
            == sample_files["pdf"]
        )


def test_admin_has_no_implicit_access_to_another_users_documents(identity_app, sample_files):
    with TestClient(identity_app) as alice, TestClient(identity_app) as admin:
        login(alice)
        login(admin, "admin")
        identifier = alice.post(
            "/api/documents",
            files={"file": ("private.pdf", sample_files["pdf"], "application/pdf")},
        ).json()["id"]
        assert admin.get("/api/documents/" + identifier).status_code == 404
        assert admin.get("/api/platform/analytics").json()["total_documents"] == 0
        assert admin.get("/api/platform/admin/users").status_code == 200
        assert alice.get("/api/platform/admin/users").status_code == 403


def test_invitation_only_registration_and_single_use(identity_app):
    with TestClient(identity_app) as admin, TestClient(identity_app) as guest:
        login(admin, "admin")
        token = guest.get("/api/auth/csrf").json()["csrf_token"]
        guest.headers["X-CSRF-Token"] = token
        assert (
            guest.post(
                "/api/auth/register", json={"name": "New", "password": PASSWORD, "token": "x" * 48}
            ).status_code
            == 400
        )
        link = admin.post(
            "/api/platform/admin/invitations", json={"email": "new@example.test"}
        ).json()["url"]
        body = {"name": "New", "password": PASSWORD, "token": link.split("token=")[1]}
        assert guest.post("/api/auth/register", json=body).status_code == 201
        assert guest.post("/api/auth/register", json=body).status_code == 400
        assert (
            guest.post(
                "/api/auth/login", json={"email": "new@example.test", "password": PASSWORD}
            ).json()["user"]["role"]
            == "user"
        )


def test_password_reset_revokes_sessions_and_cannot_be_reused(identity_app):
    with TestClient(identity_app) as admin, TestClient(identity_app) as alice:
        login(admin, "admin")
        login(alice)
        user = alice.get("/api/auth/me").json()["user"]
        link = admin.post("/api/platform/admin/users/" + user["id"] + "/reset-link").json()["url"]
        body = {"token": link.split("token=")[1], "password": "Another-Strong-Password-2026!"}
        assert alice.post("/api/auth/reset-password", json=body).status_code == 200
        assert alice.get("/api/auth/me").status_code == 401
        assert alice.post("/api/auth/reset-password", json=body).status_code == 400


def test_archive_is_reversible_and_preserves_original(identity_app, sample_files, migrated_engine):
    with TestClient(identity_app) as c, TestClient(identity_app) as other:
        login(c)
        login(other, "bob")
        identifier = c.post(
            "/api/documents", files={"file": ("keep.pdf", sample_files["pdf"], "application/pdf")}
        ).json()["id"]
        assert (
            c.request(
                "DELETE", "/api/platform/documents/" + identifier, json={"filename": "wrong"}
            ).status_code
            == 400
        )
        assert (
            c.request(
                "DELETE", "/api/platform/documents/" + identifier, json={"filename": "keep.pdf"}
            ).status_code
            == 200
        )
        assert c.get("/api/documents/" + identifier).status_code == 404
        assert c.get("/api/platform/archive").json()["items"][0]["id"] == identifier
        assert other.post("/api/platform/archive/" + identifier + "/restore").status_code == 404
        assert c.post("/api/platform/archive/" + identifier + "/restore").status_code == 200
        assert (
            c.get("/api/platform/documents/" + identifier + "/original").content
            == sample_files["pdf"]
        )


def test_login_rate_limit_is_persistent(identity_app):
    with TestClient(identity_app) as c:
        c.headers["X-CSRF-Token"] = c.get("/api/auth/csrf").json()["csrf_token"]
        for _ in range(8):
            assert (
                c.post(
                    "/api/auth/login", json={"email": "nobody@example.test", "password": "wrong"}
                ).status_code
                == 401
            )
        assert (
            c.post(
                "/api/auth/login", json={"email": "nobody@example.test", "password": "wrong"}
            ).status_code
            == 429
        )


def test_ingress_auth_idempotency_and_user_scope(identity_app, sample_files, test_settings):
    with TestClient(identity_app) as c, TestClient(identity_app) as native:
        login(c)
        import json

        result = c.post("/api/platform/workflow/ingress-key").json()
        assert "key" not in result
        user_id = c.get("/api/auth/me").json()["user"]["id"]
        private_file = next(test_settings.integration_credentials_dir.glob(user_id + "-*.json"))
        key = json.loads(private_file.read_text())["value"]
        headers = {"X-Integration-Key": key, "Idempotency-Key": "email-sample-0001"}

        def request():
            return native.post(
                "/api/integrations/documents",
                headers=headers,
                files={"file": ("external.pdf", sample_files["pdf"], "application/pdf")},
            )

        first = request()
        assert first.status_code == 200, first.text
        second = request()
        assert second.status_code == 200, second.text
        assert second.json()["cached"] is True
        assert first.json()["document_id"] == second.json()["document_id"]
        assert c.get("/api/documents").json()["total"] == 1
        assert c.get("/api/platform/jobs").json()["total"] == 1
        assert native.get("/api/documents").status_code == 401
        assert c.delete("/api/platform/workflow/ingress-key").status_code == 200
        assert request().status_code == 401


def test_origin_guard_and_session_revocation_on_disabled_user(identity_app):
    with TestClient(identity_app) as admin, TestClient(identity_app) as user:
        login(admin, "admin")
        login(user)
        uid = user.get("/api/auth/me").json()["user"]["id"]
        assert (
            user.patch(
                "/api/auth/profile",
                json={"name": "A"},
                headers={"Origin": "https://attacker.example"},
            ).status_code
            == 403
        )
        assert (
            admin.patch("/api/platform/admin/users/" + uid, json={"active": False}).status_code
            == 200
        )
        assert user.get("/api/auth/me").status_code == 401


def test_expired_invitation_is_rejected(identity_app, migrated_engine):
    with Session(migrated_engine) as db:
        db.add(
            AccessToken(
                id=hashed("x" * 40),
                email="expired@example.test",
                purpose="invite",
                expires_at=now() - timedelta(minutes=1),
            )
        )
        db.commit()
    with TestClient(identity_app) as c:
        c.headers["X-CSRF-Token"] = c.get("/api/auth/csrf").json()["csrf_token"]
        assert (
            c.post(
                "/api/auth/register",
                json={"name": "Expired", "password": PASSWORD, "token": "x" * 40},
            ).status_code
            == 400
        )


def test_expired_session_and_sensitive_profile_validation(identity_app, migrated_engine):
    with TestClient(identity_app) as c:
        login(c)
        assert c.patch("/api/auth/profile", json={"name": "   "}).status_code == 422
        assert c.patch("/api/auth/profile", json={"name": "A\u0000B"}).status_code == 422
        token = c.cookies["documind_session"]
        with Session(migrated_engine) as db:
            db.get(AuthSession, hashed(token)).expires_at = now() - timedelta(seconds=1)
            db.commit()
        assert c.get("/api/auth/me").status_code == 401


def test_ingress_cannot_read_regular_upload_or_other_users_receipt(
    identity_app, sample_files, test_settings
):
    import json

    with (
        TestClient(identity_app) as alice,
        TestClient(identity_app) as bob,
        TestClient(identity_app) as external,
    ):
        login(alice)
        login(bob, "bob")
        uid = alice.get("/api/auth/me").json()["user"]["id"]
        alice.post("/api/platform/workflow/ingress-key")
        path = next(test_settings.integration_credentials_dir.glob(uid + "-*.json"))
        key = json.loads(path.read_text())["value"]
        regular = alice.post(
            "/api/documents",
            files={"file": ("private.pdf", sample_files["pdf"], "application/pdf")},
        ).json()["id"]
        other = bob.post(
            "/api/documents", files={"file": ("other.pdf", sample_files["pdf"], "application/pdf")}
        ).json()["id"]
        headers = {"X-Integration-Key": key, "Idempotency-Key": "event-status-test"}
        result = external.post(
            "/api/integrations/documents",
            headers=headers,
            files={"file": ("received.pdf", sample_files["pdf"], "application/pdf")},
        )
        assert result.status_code == 200
        received = result.json()["document_id"]
        assert (
            external.get("/api/integrations/documents/" + regular, headers=headers).status_code
            == 404
        )
        assert (
            external.get("/api/integrations/documents/" + other, headers=headers).status_code == 404
        )
        status = external.get("/api/integrations/documents/" + received, headers=headers)
        assert status.status_code == 200 and status.json()["provenance"] == "machine"
        assert alice.patch("/api/platform/workflow", json={"enabled": False}).status_code == 200
        assert (
            external.get("/api/integrations/documents/" + received, headers=headers).status_code
            == 200
        )
        assert (
            external.post(
                "/api/integrations/documents",
                headers=headers,
                files={"file": ("x.pdf", sample_files["pdf"], "application/pdf")},
            ).status_code
            == 403
        )


def test_first_admin_assigns_legacy_ownership_without_rewriting_text(migrated_engine, monkeypatch):
    from scripts import init_admin

    with Session(migrated_engine) as db:
        record = Document(
            id=uuid4(),
            original_filename="legacy.pdf",
            content_type="application/pdf",
            file_size=10,
            stored_path="legacy.pdf",
            status="processed",
            extracted_text="Keep original OCR",
        )
        db.add(record)
        db.commit()
        identifier = record.id
    answers = iter(["owner@example.test", "Owner"])
    monkeypatch.setattr(init_admin, "get_engine", lambda: migrated_engine)
    monkeypatch.setattr("builtins.input", lambda prompt: next(answers))
    monkeypatch.setattr(init_admin.getpass, "getpass", lambda prompt: PASSWORD)
    init_admin.main()
    with Session(migrated_engine) as db:
        owner = db.scalar(select(User).where(User.role == "admin"))
        assert owner.password_hash.startswith("$argon2id$")
        record = db.get(Document, identifier)
        assert record.owner_id == owner.id and record.extracted_text == "Keep original OCR"
    with pytest.raises(SystemExit, match="already exists"):
        init_admin.main()
