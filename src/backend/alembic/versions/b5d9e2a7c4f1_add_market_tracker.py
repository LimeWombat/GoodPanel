"""market tracker: public GGSel categories, last seen lots, sales growth per day

Revision ID: b5d9e2a7c4f1
Revises: a9c3e5f7b1d2
Create Date: 2026-10-02 18:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "b5d9e2a7c4f1"
down_revision: Union[str, Sequence[str], None] = "a9c3e5f7b1d2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "market_categories",
        sa.Column("slug", sa.String(length=200), nullable=False),
        sa.Column("root", sa.String(length=100), nullable=False),
        sa.Column("title", sa.String(length=300), nullable=False),
        sa.Column("first_seen_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("gone_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_visited_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("visits", sa.Integer(), nullable=False),
        sa.Column("lots_total", sa.Integer(), nullable=False),
        sa.Column("sold_total", sa.BigInteger(), nullable=False),
        sa.Column("sold_7d", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("slug"),
    )
    op.create_index("ix_market_categories_last_visited_at", "market_categories", ["last_visited_at"])
    op.create_table(
        "market_lots",
        sa.Column("offer_id", sa.BigInteger(), autoincrement=False, nullable=False),
        sa.Column("category_slug", sa.String(length=200), nullable=False),
        sa.Column("seller_id", sa.BigInteger(), nullable=True),
        sa.Column("cnt_sell", sa.Integer(), nullable=False),
        sa.Column("price_rub", sa.Float(), nullable=True),
        sa.Column("seen_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("offer_id"),
    )
    op.create_index("ix_market_lots_category", "market_lots", ["category_slug"])
    op.create_table(
        "market_category_days",
        sa.Column("day", sa.Date(), nullable=False),
        sa.Column("category_slug", sa.String(length=200), nullable=False),
        sa.Column("sold_delta", sa.Integer(), nullable=False),
        sa.Column("span_days", sa.Integer(), nullable=False),
        sa.Column("lots", sa.Integer(), nullable=False),
        sa.Column("sellers", sa.Integer(), nullable=False),
        sa.Column("median_price", sa.Float(), nullable=True),
        sa.PrimaryKeyConstraint("day", "category_slug"),
    )


def downgrade() -> None:
    op.drop_table("market_category_days")
    op.drop_index("ix_market_lots_category", table_name="market_lots")
    op.drop_table("market_lots")
    op.drop_index("ix_market_categories_last_visited_at", table_name="market_categories")
    op.drop_table("market_categories")
