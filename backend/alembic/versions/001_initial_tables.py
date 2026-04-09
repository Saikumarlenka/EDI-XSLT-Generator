"""initial tables

Revision ID: 001_initial
Revises:
Create Date: 2025-01-01 00:00:00
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID

revision = "001_initial"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Create enums first
    jobstatus = sa.Enum(
        "pending", "processing", "retrying", "completed", "failed",
        name="jobstatus"
    )
    transactiontype = sa.Enum(
        "210", "214", "990",
        name="transactiontype"
    )
    jobstatus.create(op.get_bind(), checkfirst=True)
    transactiontype.create(op.get_bind(), checkfirst=True)

    # generation_jobs — one row per pipeline run
    op.create_table(
        "generation_jobs",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column("status", sa.Enum("pending","processing","retrying","completed","failed", name="jobstatus"), nullable=False, server_default="pending"),
        sa.Column("transaction_type", sa.Enum("210","214","990", name="transactiontype"), nullable=True),
        sa.Column("requirement_text", sa.Text, nullable=True),
        sa.Column("requirement_filename", sa.String(255), nullable=True),
        sa.Column("extracted_intent", sa.Text, nullable=True),
        sa.Column("rag_snippets_used", sa.Integer, nullable=True),
        sa.Column("generated_xslt", sa.Text, nullable=True),
        sa.Column("validation_passed", sa.Boolean, nullable=True),
        sa.Column("validation_error", sa.Text, nullable=True),
        sa.Column("retry_count", sa.Integer, nullable=False, server_default="0"),
        sa.Column("celery_task_id", sa.String(255), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_jobs_status", "generation_jobs", ["status"])
    op.create_index("ix_jobs_created_at", "generation_jobs", ["created_at"])

    # schema_documents — one row per uploaded knowledge base file
    op.create_table(
        "schema_documents",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column("filename", sa.String(255), nullable=False),
        sa.Column("doc_type", sa.String(50), nullable=False),
        sa.Column("transaction_type", sa.String(10), nullable=True),
        sa.Column("chunk_count", sa.Integer, nullable=False, server_default="0"),
        sa.Column("chroma_ids", sa.Text, nullable=True),
        sa.Column("indexed_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_schema_doc_type", "schema_documents", ["doc_type"])


def downgrade() -> None:
    op.drop_index("ix_schema_doc_type", "schema_documents")
    op.drop_table("schema_documents")
    op.drop_index("ix_jobs_created_at", "generation_jobs")
    op.drop_index("ix_jobs_status", "generation_jobs")
    op.drop_table("generation_jobs")
    op.execute("DROP TYPE IF EXISTS jobstatus")
    op.execute("DROP TYPE IF EXISTS transactiontype")
