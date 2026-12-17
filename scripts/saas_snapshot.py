"""Private before/after preservation evidence, no secrets printed."""

import hashlib
import json
import zipfile

from sqlalchemy import create_engine, inspect, text

from backend.app.core.config import PROJECT_ROOT, get_settings
from scripts.local_stack import ensure_database

DEST = PROJECT_ROOT / "data/saas-redesign"


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def snapshot():
    DEST.mkdir(parents=True, exist_ok=True)
    target = DEST / "before.json"
    if target.exists():
        print("Existing preservation baseline retained.")
        return
    ensure_database(get_settings())
    result = {"rows": {}, "files": {}}
    with create_engine(get_settings().database_url).connect() as db:
        for name in inspect(db).get_table_names():
            if name == "alembic_version":
                continue
            result["rows"][name] = [
                dict(r) for r in db.execute(text("SELECT * FROM " + name)).mappings()
            ]
    for folder in ("uploads", "models", "datasets"):
        for path in (PROJECT_ROOT / folder).rglob("*"):
            if path.is_file():
                result["files"][path.relative_to(PROJECT_ROOT).as_posix()] = digest(path)
    result["env_sha256"] = digest(PROJECT_ROOT / ".env")
    with zipfile.ZipFile(DEST / "source-before.zip", "w", zipfile.ZIP_DEFLATED) as archive:
        for folder in ("backend", "frontend", "ml", "scripts", "tests", "requirements"):
            for path in (PROJECT_ROOT / folder).rglob("*"):
                if path.is_file() and "__pycache__" not in path.parts:
                    archive.write(path, path.relative_to(PROJECT_ROOT))
        archive.write(PROJECT_ROOT / ".env", ".env")
    target.write_text(json.dumps(result, default=str, indent=2), encoding="utf-8")
    print("Preservation baseline:", {k: len(v) for k, v in result["rows"].items()})


if __name__ == "__main__":
    snapshot()
