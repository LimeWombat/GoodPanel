"""add ggsel ads statistics tables

Revision ID: b5d2e8f1a3c7
Revises: a7c4e9d2b1f0
Create Date: 2026-09-25 12:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "b5d2e8f1a3c7"
down_revision: Union[str, Sequence[str], None] = "a7c4e9d2b1f0"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "ads_categories",
        sa.Column("id", sa.BigInteger(), autoincrement=False, nullable=False),
        sa.Column("full_title", sa.String(length=500), nullable=False),
        sa.Column("watched", sa.Boolean(), nullable=False),
        sa.Column("first_seen_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_table(
        "ads_bid_days",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("category_id", sa.BigInteger(), nullable=False),
        sa.Column("ad_date", sa.Date(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("offer_id", sa.BigInteger(), nullable=False),
        sa.Column("offer_title", sa.String(length=500), nullable=False),
        sa.Column("seller_id", sa.BigInteger(), nullable=True),
        sa.Column("seller_name", sa.String(length=255), nullable=False),
        sa.Column("sum", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("is_own", sa.Boolean(), nullable=False),
        sa.Column("captured_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("category_id", "ad_date", "offer_id", name="uq_ads_bid_days_cat_date_offer"),
    )
    op.create_index("ix_ads_bid_days_cat_date", "ads_bid_days", ["category_id", "ad_date"])
    op.create_index("ix_ads_bid_days_ad_date", "ads_bid_days", ["ad_date"])
    op.create_index("ix_ads_bid_days_seller_id", "ads_bid_days", ["seller_id"])
    op.create_table(
        "ads_bid_snapshots",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("category_id", sa.BigInteger(), nullable=False),
        sa.Column("ad_date", sa.Date(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("offer_id", sa.BigInteger(), nullable=False),
        sa.Column("seller_id", sa.BigInteger(), nullable=True),
        sa.Column("seller_name", sa.String(length=255), nullable=False),
        sa.Column("sum", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("is_own", sa.Boolean(), nullable=False),
        sa.Column("captured_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_ads_bid_snapshots_cat_date", "ads_bid_snapshots", ["category_id", "ad_date"])
    op.create_index("ix_ads_bid_snapshots_captured_at", "ads_bid_snapshots", ["captured_at"])
    op.create_table(
        "ads_collect_runs",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("ad_date", sa.Date(), nullable=False),
        sa.Column("kind", sa.String(length=20), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("categories_ok", sa.Integer(), nullable=False),
        sa.Column("categories_failed", sa.Integer(), nullable=False),
        sa.Column("rows", sa.Integer(), nullable=False),
        sa.Column("error", sa.Text(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_ads_collect_runs_ad_date", "ads_collect_runs", ["ad_date"])


def downgrade() -> None:
    op.drop_table("ads_collect_runs")
    op.drop_table("ads_bid_snapshots")
    op.drop_table("ads_bid_days")
    op.drop_table("ads_categories")
