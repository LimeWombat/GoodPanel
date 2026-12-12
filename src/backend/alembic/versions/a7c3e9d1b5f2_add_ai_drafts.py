"""add ai_drafts: AI plugin drafts and answers, one row per source message/review

Revision ID: a7c3e9d1b5f2
Revises: d4f8b2c6a1e9
Create Date: 2026-11-24 00:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "a7c3e9d1b5f2"
down_revision: Union[str, Sequence[str], None] = "d4f8b2c6a1e9"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    insp = sa.inspect(op.get_bind())
    if "ai_drafts" in insp.get_table_names():
        return
    op.create_table(
        "ai_drafts",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("kind", sa.String(length=16), nullable=False),
        sa.Column("target_id", sa.Integer(), nullable=False),
        sa.Column("source_key", sa.String(length=64), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("error", sa.String(length=200), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("kind", "source_key", name="uq_ai_drafts_kind_source"),
    )
    op.create_index("ix_ai_drafts_id", "ai_drafts", ["id"])
    op.create_index("ix_ai_drafts_kind", "ai_drafts", ["kind"])
    op.create_index("ix_ai_drafts_target_id", "ai_drafts", ["target_id"])
    op.create_index("ix_ai_drafts_status", "ai_drafts", ["status"])
    op.create_index("ix_ai_drafts_created_at", "ai_drafts", ["created_at"])


def downgrade() -> None:
    op.drop_table("ai_drafts")
