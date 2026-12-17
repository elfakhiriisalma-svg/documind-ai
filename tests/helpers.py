"""Apply real Alembic migrations to an explicitly supplied test connection."""

from alembic import command
from alembic.config import Config

from backend.app.core.config import PROJECT_ROOT


def migrate(engine, revision="head") -> None:
    config = Config(str(PROJECT_ROOT / "alembic.ini"))
    with engine.begin() as connection:
        config.attributes["connection"] = connection
        command.upgrade(config, revision)
