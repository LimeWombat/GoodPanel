"""add_claude_buyer_inbox_token

Revision ID: e5f8a2b3c4d1
Revises: d4e7f1a2b3c9
Create Date: 2026-12-03 12:50:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "e5f8a2b3c4d1"
down_revision: Union[str, Sequence[str], None] = "d4e7f1a2b3c9"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Add buyer read-only inbox token hash and encrypted token columns to claude_pro_accounts."""
    with op.batch_alter_table("claude_pro_accounts", schema=None) as batch_op:
        batch_op.add_column(sa.Column("buyer_token_hash", sa.String(length=64), nullable=True))
        batch_op.add_column(sa.Column("buyer_token_encrypted", sa.Text(), nullable=True))
        batch_op.create_index(
            batch_op.f("ix_claude_pro_accounts_buyer_token_hash"),
            ["buyer_token_hash"],
            unique=True,
        )


def downgrade() -> None:
    """Drop buyer inbox token columns from claude_pro_accounts."""
    with op.batch_alter_table("claude_pro_accounts", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_claude_pro_accounts_buyer_token_hash"))
        batch_op.drop_column("buyer_token_encrypted")
        batch_op.drop_column("buyer_token_hash")
