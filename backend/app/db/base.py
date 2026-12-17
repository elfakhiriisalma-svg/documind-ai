"""Shared model metadata, used by SQLAlchemy and Alembic."""

from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    pass
