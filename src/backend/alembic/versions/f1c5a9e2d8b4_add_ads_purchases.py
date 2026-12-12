"""add ads_purchases: bids bought from the panel, with an idempotency key

Revision ID: f1c5a9e2d8b4
Revises: e6b2c8d4f7a3
Create Date: 2026-09-25 22:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "f1c5a9e2d8b4"
down_revision: Union[str, Sequence[str], None] = "e6b2c8d4f7a3"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "ads_purchases",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("idempotency_key", sa.String(length=120), nullable=False),
        sa.Column("offer_id", sa.BigInteger(), nullable=False),
        sa.Column("ggsel_id", sa.BigInteger(), nullable=True),
        sa.Column("offer_title", sa.String(length=500), nullable=False),
        sa.Column("category_id", sa.BigInteger(), nullable=True),
        sa.Column("date_from", sa.Date(), nullable=False),
        sa.Column("date_to", sa.Date(), nullable=False),
        sa.Column("daily_sum", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("total", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("idempotency_key", name="uq_ads_purchases_key"),
    )
    op.create_index("ix_ads_purchases_offer_id", "ads_purchases", ["offer_id"])
    op.create_index("ix_ads_purchases_created_at", "ads_purchases", ["created_at"])


def downgrade() -> None:
    op.drop_table("ads_purchases")
