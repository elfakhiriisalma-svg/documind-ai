"""Human values are stored separately; source generations and events are retained."""

import uuid
from datetime import datetime

from sqlalchemy import (
    JSON,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
    Uuid,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from backend.app.db.base import Base


class DocumentReview(Base):
    __tablename__ = "document_reviews"
    __table_args__ = (
        UniqueConstraint("document_id", "generation", name="uq_review_generation"),
        CheckConstraint("revision >= 1 AND generation >= 1", name="ck_review_revision"),
        CheckConstraint(
            "status IN ('in_review', 'needs_review', 'approved')", name="ck_review_status"
        ),
        Index("ix_reviews_document_revision", "document_id", "revision"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    document_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("documents.id", ondelete="RESTRICT"))
    generation: Mapped[int] = mapped_column(Integer)
    revision: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(20))
    source_fingerprint: Mapped[str] = mapped_column(String(64))
    machine_snapshot: Mapped[dict] = mapped_column(JSON().with_variant(JSONB(), "postgresql"))
    field_reviews: Mapped[dict] = mapped_column(JSON().with_variant(JSONB(), "postgresql"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ReviewEvent(Base):
    """Application code only inserts events; there is no update/delete API."""

    __tablename__ = "review_events"
    __table_args__ = (
        CheckConstraint("revision >= 1", name="ck_review_event_revision"),
        Index("ix_review_events_document_revision", "document_id", "revision"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    document_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("documents.id", ondelete="RESTRICT"))
    review_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("document_reviews.id", ondelete="RESTRICT")
    )
    revision: Mapped[int] = mapped_column(Integer)
    action: Mapped[str] = mapped_column(String(30))
    field: Mapped[str | None] = mapped_column(String(80))
    previous: Mapped[dict | None] = mapped_column(JSON().with_variant(JSONB(), "postgresql"))
    new: Mapped[dict | None] = mapped_column(JSON().with_variant(JSONB(), "postgresql"))
    note: Mapped[str | None] = mapped_column(String(1000))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
