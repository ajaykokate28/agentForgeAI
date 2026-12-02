"""Add policy chunks for vector retrieval.

Revision ID: 0002_policy_chunks
Revises: 0001_business_tables
"""
from alembic import op
import sqlalchemy as sa
from pgvector.sqlalchemy import Vector

revision = "0002_policy_chunks"
down_revision = "0001_business_tables"
branch_labels = None
depends_on = None


def upgrade() -> None:
    dialect_name = op.get_context().dialect.name
    if dialect_name == "postgresql":
        op.execute("CREATE EXTENSION IF NOT EXISTS vector")
        embedding_type = Vector(1536)
    else:
        embedding_type = sa.JSON()

    op.create_table(
        "policy_chunks",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("source", sa.String(length=255), nullable=False),
        sa.Column("chunk_index", sa.Integer(), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("embedding", embedding_type, nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "source",
            "chunk_index",
            name="uq_policy_chunks_source_index",
        ),
    )
    op.create_index("ix_policy_chunks_source", "policy_chunks", ["source"])


def downgrade() -> None:
    op.drop_index("ix_policy_chunks_source", table_name="policy_chunks")
    op.drop_table("policy_chunks")
