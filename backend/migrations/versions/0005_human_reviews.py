"""Separate source-generation reviews and append-only application audit events."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0005_human_reviews"
down_revision = "0004_structured_fields"
branch_labels = None
depends_on = None


def upgrade() -> None:
    json_type = sa.JSON().with_variant(JSONB(), "postgresql")
    op.create_table(
        "document_reviews",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "document_id",
            sa.Uuid(),
            sa.ForeignKey("documents.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("generation", sa.Integer(), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("source_fingerprint", sa.String(64), nullable=False),
        sa.Column("machine_snapshot", json_type, nullable=False),
        sa.Column("field_reviews", json_type, nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("approved_at", sa.DateTime(timezone=True)),
        sa.UniqueConstraint("document_id", "generation", name="uq_review_generation"),
        sa.CheckConstraint("revision >= 1 AND generation >= 1", name="ck_review_revision"),
        sa.CheckConstraint(
            "status IN ('in_review', 'needs_review', 'approved')", name="ck_review_status"
        ),
    )
    op.create_index("ix_reviews_document_revision", "document_reviews", ["document_id", "revision"])
    op.create_table(
        "review_events",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "document_id",
            sa.Uuid(),
            sa.ForeignKey("documents.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "review_id",
            sa.Uuid(),
            sa.ForeignKey("document_reviews.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("action", sa.String(30), nullable=False),
        sa.Column("field", sa.String(80)),
        sa.Column("previous", json_type),
        sa.Column("new", json_type),
        sa.Column("note", sa.String(1000)),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint("revision >= 1", name="ck_review_event_revision"),
    )
    op.create_index(
        "ix_review_events_document_revision", "review_events", ["document_id", "revision"]
    )


def downgrade() -> None:
    op.drop_table("review_events")
    op.drop_table("document_reviews")
