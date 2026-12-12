"""drop GGsel auto-bid tables: the ads section only advises, the seller bids by hand

Revision ID: e6b2c8d4f7a3
Revises: d4a7b9c3e5f1
Create Date: 2026-09-25 20:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "e6b2c8d4f7a3"
down_revision: Union[str, Sequence[str], None] = "d4a7b9c3e5f1"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # On prod (2026-09-25) they held no rules and no journal rows, only the default settings row
    op.drop_table("ads_autobid_actions")
    op.drop_table("ads_autobid_rules")
    op.drop_table("ads_autobid_settings")


def downgrade() -> None:
    op.create_table(
        "ads_autobid_settings",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column("daily_budget", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("monthly_budget", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("balance_reserve", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("check_interval_min", sa.Integer(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_table(
        "ads_autobid_rules",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("category_id", sa.BigInteger(), nullable=False),
        sa.Column("offer_id", sa.BigInteger(), nullable=False),
        sa.Column("offer_title", sa.String(length=500), nullable=False),
        sa.Column("target_position", sa.Integer(), nullable=False),
        sa.Column("max_bid_per_day", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("best_effort", sa.Boolean(), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column("mode", sa.String(length=10), nullable=False),
        sa.Column("date_from", sa.Date(), nullable=True),
        sa.Column("date_to", sa.Date(), nullable=True),
        sa.Column("error_streak", sa.Integer(), nullable=False),
        sa.Column("last_checked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_decision", sa.String(length=20), nullable=True),
        sa.Column("last_message", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("category_id", "offer_id", name="uq_ads_autobid_rules_cat_offer"),
    )
    op.create_index("ix_ads_autobid_rules_category_id", "ads_autobid_rules", ["category_id"])
    op.create_table(
        "ads_autobid_actions",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("rule_id", sa.Integer(), nullable=False),
        sa.Column("ad_date", sa.Date(), nullable=False),
        sa.Column("mode", sa.String(length=10), nullable=False),
        sa.Column("decision", sa.String(length=20), nullable=False),
        sa.Column("current_sum", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("target_sum", sa.Numeric(precision=12, scale=2), nullable=True),
        sa.Column("competitor_sum", sa.Numeric(precision=12, scale=2), nullable=True),
        sa.Column("cost", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("position_before", sa.Integer(), nullable=True),
        sa.Column("position_after", sa.Integer(), nullable=True),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("idempotency_key", sa.String(length=120), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("idempotency_key", name="uq_ads_autobid_actions_key"),
    )
    op.create_index("ix_ads_autobid_actions_rule_id", "ads_autobid_actions", ["rule_id"])
    op.create_index("ix_ads_autobid_actions_ad_date", "ads_autobid_actions", ["ad_date"])
    op.create_index("ix_ads_autobid_actions_created_at", "ads_autobid_actions", ["created_at"])
