"""Explicit isolated PostgreSQL verification server, never the default app factory."""

import json
import re
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from backend.app.core.config import PROJECT_ROOT, get_settings
from backend.app.db.session import get_db
from backend.app.main import create_app


def create_verification_app():
    config = json.loads((PROJECT_ROOT / "data/saas-redesign/runtime.json").read_text())
    schema = config["schema"]
    if not re.fullmatch(r"saas_verify_[0-9a-f]{32}", schema):
        raise RuntimeError("Invalid isolated verification schema.")
    settings = get_settings()
    settings.public_base_url = "http://127.0.0.1:8010"
    settings.uploads_dir = Path("data/saas-redesign/verification-uploads")
    settings.integration_credentials_dir = Path("data/saas-redesign/verification-keys")
    engine = create_engine(
        settings.database_url.set(database="documind_test"),
        connect_args={"options": "-csearch_path=" + schema, "connect_timeout": 5},
    )
    app = create_app()

    def database():
        with Session(engine) as db:
            yield db

    app.dependency_overrides[get_db] = database
    # Authentication is real; only the database connection points to test schema.
    return app
