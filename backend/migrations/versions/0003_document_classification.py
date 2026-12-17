"""Add independent nullable classification fields; preserve all existing records."""

import sqlalchemy as sa
from alembic import op

revision = "0003_document_classification"
down_revision = "0002_document_extraction"
branch_labels = None
depends_on = None

COLUMNS = (
    ("classification_category", sa.String(20)),
    ("classification_candidate", sa.String(20)),
    ("classification_confidence", sa.Float()),
    ("classification_status", sa.String(20)),
    ("classification_model_version", sa.String(64)),
    ("classified_at", sa.DateTime(timezone=True)),
    ("classification_reason", sa.String(40)),
    ("classification_error", sa.String(512)),
    ("classification_error_code", sa.String(40)),
    ("classification_source_sha256", sa.String(64)),
)


def upgrade() -> None:
    for name, kind in COLUMNS:
        op.add_column("documents", sa.Column(name, kind, nullable=True))


def downgrade() -> None:
    for name, _ in reversed(COLUMNS):
        op.drop_column("documents", name)
