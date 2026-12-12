"""add funpay_auth_states table for persistent golden_key alert state

Revision ID: d4f9a2c8e1b0
Revises: c1e8a5d3b7f9
Create Date: 2026-12-02 20:20:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "d4f9a2c8e1b0"
down_revision: Union[str, Sequence[str], None] = "c1e8a5d3b7f9"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "funpay_auth_states",
        sa.Column("account_id", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False, server_default="ok"),
        sa.Column("first_fail_at", sa.Float(), nullable=True),
        sa.Column("fail_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("lost_at", sa.Float(), nullable=True),
        sa.Column("last_alert_at", sa.Float(), nullable=True),
        sa.Column("pending_alert", sa.String(length=16), nullable=True),
        sa.ForeignKeyConstraint(["account_id"], ["marketplace_accounts.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("account_id"),
    )


def downgrade() -> None:
    op.drop_table("funpay_auth_states")
