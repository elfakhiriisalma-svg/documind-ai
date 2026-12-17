"""Lazy SQLAlchemy engine and a reusable FastAPI session dependency."""

from collections.abc import Generator
from functools import lru_cache

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session

from backend.app.core.config import get_settings


@lru_cache
def get_engine() -> Engine:
    # /health remains available even when PostgreSQL is offline.
    return create_engine(
        get_settings().database_url,
        pool_pre_ping=True,
        connect_args={"connect_timeout": 5},
    )


def get_db() -> Generator[Session, None, None]:
    """Close sessions automatically; write operations must commit explicitly."""
    with Session(get_engine()) as session:
        yield session
