"""Alembic reuses application settings and supports isolated test connections."""

from logging.config import fileConfig

from alembic import context

from backend.app.core.config import get_settings
from backend.app.db.base import Base
from backend.app.db.session import get_engine
from backend.app.models import Document  # noqa: F401 — register model metadata

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name, disable_existing_loggers=False)
target_metadata = Base.metadata


def run_migrations_offline() -> None:
    context.configure(
        url=get_settings().database_url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def migrate_connection(connection) -> None:
    context.configure(connection=connection, target_metadata=target_metadata, compare_type=True)
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    # Used by tests without changing the production PostgreSQL configuration.
    connection = config.attributes.get("connection")
    if connection is not None:
        migrate_connection(connection)
    else:
        with get_engine().connect() as connection:
            migrate_connection(connection)


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
