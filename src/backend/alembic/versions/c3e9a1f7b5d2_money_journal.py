"""money_journal: what the panel did with the seller's money (Финансы → Журнал) + the daily supplier limit

Revision ID: c3e9a1f7b5d2
Revises: a4c7e1f9b2d6
Create Date: 2026-10-11 18:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "c3e9a1f7b5d2"
down_revision: Union[str, Sequence[str], None] = "a4c7e1f9b2d6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "money_journal",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("kind", sa.String(length=20), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("by", sa.String(length=10), nullable=False),
        sa.Column("title", sa.String(length=300), nullable=False),
        sa.Column("amount", sa.Float(), nullable=True),
        sa.Column("currency", sa.String(length=8), nullable=False),
        sa.Column("marketplace", sa.String(length=20), nullable=True),
        sa.Column("supplier", sa.String(length=20), nullable=True),
        sa.Column("order_id", sa.Integer(), nullable=True),
        sa.Column("external_order_id", sa.String(length=100), nullable=True),
        sa.Column("ref", sa.String(length=120), nullable=True),
        sa.Column("details", sa.Text(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_money_journal_at", "money_journal", ["at"], unique=False)
    op.create_index("ix_money_journal_kind", "money_journal", ["kind"], unique=False)
    op.create_index("ix_money_journal_order_id", "money_journal", ["order_id"], unique=False)
    op.create_index("ix_money_journal_ref", "money_journal", ["ref"], unique=True)


def downgrade() -> None:
    op.drop_index("ix_money_journal_ref", table_name="money_journal")
    op.drop_index("ix_money_journal_order_id", table_name="money_journal")
    op.drop_index("ix_money_journal_kind", table_name="money_journal")
    op.drop_index("ix_money_journal_at", table_name="money_journal")
    op.drop_table("money_journal")
