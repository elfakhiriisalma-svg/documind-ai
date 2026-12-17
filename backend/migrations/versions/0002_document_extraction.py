"""Add nullable extraction fields without changing existing documents.

Revision ID: 0002_document_extraction
Revises: 0001_create_documents
"""

import sqlalchemy as sa
from alembic import op

revision = "0002_document_extraction"
down_revision = "0001_create_documents"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("documents", sa.Column("extracted_text", sa.Text(), nullable=True))
    op.add_column("documents", sa.Column("extraction_method", sa.String(10), nullable=True))
    op.add_column("documents", sa.Column("page_count", sa.Integer(), nullable=True))
    op.add_column("documents", sa.Column("ocr_page_count", sa.Integer(), nullable=True))
    op.add_column("documents", sa.Column("processing_time_seconds", sa.Float(), nullable=True))
    op.add_column("documents", sa.Column("extracted_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("documents", sa.Column("extraction_error", sa.String(512), nullable=True))
    op.add_column("documents", sa.Column("extraction_error_code", sa.String(40), nullable=True))


def downgrade() -> None:
    for name in (
        "extraction_error_code",
        "extraction_error",
        "extracted_at",
        "processing_time_seconds",
        "ocr_page_count",
        "page_count",
        "extraction_method",
        "extracted_text",
    ):
        op.drop_column("documents", name)
