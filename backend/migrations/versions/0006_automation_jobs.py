"""Durable automation queue and minimal attempt/status history."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0006_automation_jobs"
down_revision = "0005_human_reviews"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "automation_jobs",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "document_id",
            sa.Uuid(),
            sa.ForeignKey("documents.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("generation_key", sa.String(64), nullable=False),
        sa.Column("source_signature", sa.String(64), nullable=False),
        sa.Column("status", sa.String(30), nullable=False),
        sa.Column("current_step", sa.String(20), nullable=False),
        sa.Column("completed_steps", sa.JSON().with_variant(JSONB(), "postgresql"), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("max_attempts", sa.Integer(), nullable=False),
        sa.Column("worker_id", sa.String(64)),
        sa.Column("lease_hash", sa.String(64)),
        sa.Column("lease_expires_at", sa.DateTime(timezone=True)),
        sa.Column("next_attempt_at", sa.DateTime(timezone=True)),
        sa.Column("last_error", sa.String(512)),
        sa.Column("error_code", sa.String(50)),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True)),
        sa.Column("completed_at", sa.DateTime(timezone=True)),
        sa.UniqueConstraint("document_id", "generation_key", name="uq_automation_generation"),
        sa.CheckConstraint("attempts >= 0 AND max_attempts >= 1", name="ck_automation_attempts"),
        sa.CheckConstraint(
            "status IN ('pending','processing','retry_pending','failed',"
            "'ready_for_review','needs_review')",
            name="ck_automation_status",
        ),
    )
    op.create_index("ix_automation_jobs_document_id", "automation_jobs", ["document_id"])
    op.create_index(
        "ix_automation_pending", "automation_jobs", ["status", "next_attempt_at", "created_at"]
    )
    op.create_table(
        "automation_events",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "job_id",
            sa.Uuid(),
            sa.ForeignKey("automation_jobs.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("attempt", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(30), nullable=False),
        sa.Column("step", sa.String(20), nullable=False),
        sa.Column("code", sa.String(50)),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
    )
    op.create_index("ix_automation_events_job", "automation_events", ["job_id", "id"])


def downgrade() -> None:
    op.drop_table("automation_events")
    op.drop_table("automation_jobs")
