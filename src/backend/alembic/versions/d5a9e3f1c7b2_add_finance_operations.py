"""add finance_operations: balance history from every marketplace

Revision ID: d5a9e3f1c7b2
Revises: b3f7d2a9e4c1
Create Date: 2026-10-09 18:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "d5a9e3f1c7b2"
down_revision: Union[str, Sequence[str], None] = "b3f7d2a9e4c1"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "finance_operations",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("marketplace", sa.String(length=20), nullable=False),
        sa.Column("account_id", sa.Integer(), nullable=False),
        sa.Column("platform_op_id", sa.String(length=64), nullable=False),
        sa.Column("kind", sa.String(length=20), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("product_title", sa.String(length=255), nullable=False),
        sa.Column("amount", sa.Float(), nullable=False),
        sa.Column("currency", sa.String(length=8), nullable=False),
        sa.Column("fee", sa.Float(), nullable=True),
        sa.Column("external_order_id", sa.String(length=100), nullable=True),
        sa.Column("op_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("hold_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("first_seen_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("marketplace", "platform_op_id", name="uq_finance_ops_marketplace_op"),
    )
    with op.batch_alter_table("finance_operations", schema=None) as batch_op:
        batch_op.create_index("ix_finance_operations_marketplace", ["marketplace"], unique=False)
        batch_op.create_index("ix_finance_operations_account_id", ["account_id"], unique=False)
        batch_op.create_index("ix_finance_operations_kind", ["kind"], unique=False)
        batch_op.create_index("ix_finance_operations_external_order_id", ["external_order_id"], unique=False)
        batch_op.create_index("ix_finance_operations_op_at", ["op_at"], unique=False)


def downgrade() -> None:
    op.drop_table("finance_operations")
