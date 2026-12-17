"""Audit pre-M8 records, files and published artifacts without changing them."""

import hashlib
import json
import sqlite3

from sqlalchemy import create_engine, text

from backend.app.core.config import PROJECT_ROOT, get_settings


def n8n_snapshot():
    path = PROJECT_ROOT / "data/n8n-home/.n8n/database.sqlite"
    with sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True) as db:
        db.row_factory = sqlite3.Row
        result = {}
        for table, fields in (
            (
                "workflow_entity",
                "id,name,active,nodes,connections,settings,versionId,activeVersionId",
            ),
            ("credentials_entity", "id,name,type,data"),
        ):
            result[table] = {}
            for row in db.execute(f"SELECT {fields} FROM {table}"):
                data = dict(row)
                for key in ("nodes", "connections", "settings"):
                    if isinstance(data.get(key), str):
                        data[key] = json.loads(data[key])
                result[table][str(row["id"])] = hashlib.sha256(
                    json.dumps(data, sort_keys=True).encode()
                ).hexdigest()
        return result


def verify():
    settings = get_settings()
    baseline = json.loads((PROJECT_ROOT / "data/milestone8-before.json").read_text())
    report = {}
    engine = create_engine(settings.database_url, connect_args={"connect_timeout": 5})
    with engine.connect() as connection:
        for table in (
            "documents",
            "document_reviews",
            "review_events",
            "automation_jobs",
            "automation_events",
        ):
            rows = {
                str(row["id"]): json.loads(json.dumps(dict(row), default=str))
                for row in connection.execute(text("SELECT * FROM " + table)).mappings()
            }
            changed = [key for key, row in baseline[table].items() if rows.get(key) != row]
            report[table] = {
                "before": len(baseline[table]),
                "after": len(rows),
                "changed_original_rows": len(changed),
            }
            assert not changed, f"Original {table} rows changed; investigate before proceeding."
        assert (
            connection.execute(text("SELECT version_num FROM alembic_version")).scalar()
            == (baseline["migration"])
        )
    for identifier, digest in baseline["file_hashes"].items():
        path = settings.upload_directory / baseline["documents"][identifier]["stored_path"]
        assert hashlib.sha256(path.read_bytes()).hexdigest() == digest, "Original upload changed."
    for name, digest in baseline["artifacts"].items():
        assert hashlib.sha256((PROJECT_ROOT / name).read_bytes()).hexdigest() == digest, (
            f"Published model/dataset/engine/workflow changed: {name}"
        )
    report["original_upload_hashes_checked"] = len(baseline["file_hashes"])
    report["artifact_hashes_checked"] = len(baseline["artifacts"])
    old_n8n = json.loads((PROJECT_ROOT / "data/milestone8-n8n-before.json").read_text())
    current = n8n_snapshot()
    for table, values in old_n8n.items():
        assert all(current[table].get(key) == value for key, value in values.items()), (
            f"Existing n8n {table} definition/credential changed."
        )
    report["n8n_definitions_and_credentials_preserved"] = True
    engine.dispose()
    return report


if __name__ == "__main__":
    print(json.dumps(verify(), indent=2))
