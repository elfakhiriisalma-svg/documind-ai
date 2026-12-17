"""Add identity and ownership without changing existing OCR/review data.

Revision ID: 0007_identity_ownership
Revises: 0006_automation_jobs
"""

import sqlalchemy as sa
from alembic import op

revision = "0007_identity_ownership"
down_revision = "0006_automation_jobs"
branch_labels = None
depends_on = None


def upgrade():
    from backend.app.models.identity import (
        AccessToken,
        AuthAttempt,
        AuthSession,
        IngressReceipt,
        SecurityEvent,
        User,
        WorkflowConfig,
    )

    bind = op.get_bind()
    User.__table__.create(bind)
    with op.batch_alter_table("documents") as batch:
        batch.add_column(sa.Column("owner_id", sa.Uuid(), nullable=True))
        batch.add_column(sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True))
        batch.create_foreign_key("fk_documents_owner", "users", ["owner_id"], ["id"])
        batch.create_index("ix_documents_owner_id", ["owner_id"])
    for model in (
        AuthSession,
        AccessToken,
        AuthAttempt,
        SecurityEvent,
        WorkflowConfig,
        IngressReceipt,
    ):
        model.__table__.create(bind)


def downgrade():
    for name in (
        "ingress_receipts",
        "workflow_configs",
        "security_events",
        "auth_attempts",
        "access_tokens",
        "auth_sessions",
    ):
        op.drop_table(name)
    with op.batch_alter_table("documents") as batch:
        batch.drop_index("ix_documents_owner_id")
        batch.drop_constraint("fk_documents_owner", type_="foreignkey")
        batch.drop_column("archived_at")
        batch.drop_column("owner_id")
    op.drop_table("users")
