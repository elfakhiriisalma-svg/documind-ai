"""Add nullable structured extraction metadata and JSONB, preserving prior stages."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0004_structured_fields"
down_revision = "0003_document_classification"
branch_labels = None
depends_on = None

COLUMNS = (
    ("fields_status", sa.String(20)),
    ("fields_category", sa.String(20)),
    ("fields_payload", sa.JSON().with_variant(JSONB(), "postgresql")),
    ("fields_extracted_at", sa.DateTime(timezone=True)),
    ("fields_extractor_version", sa.String(40)),
    ("fields_processing_time_seconds", sa.Float()),
    ("fields_source_sha256", sa.String(64)),
    ("fields_classification_fingerprint", sa.String(64)),
    ("fields_error", sa.String(512)),
    ("fields_error_code", sa.String(40)),
)


def upgrade() -> None:
    for name, kind in COLUMNS:
        op.add_column("documents", sa.Column(name, kind, nullable=True))


def downgrade() -> None:
    for name, _ in reversed(COLUMNS):
        op.drop_column("documents", name)
