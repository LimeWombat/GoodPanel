"""Steam gift farm: bots, tasks, wallet top-ups

Revision ID: d8f2b6a4c1e7
Revises: c7e3a9d1f5b2
Create Date: 2026-10-05 12:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "d8f2b6a4c1e7"
down_revision: Union[str, Sequence[str], None] = "c7e3a9d1f5b2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "farm_bots",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=50), nullable=False),
        sa.Column("login", sa.String(length=100), nullable=False),
        sa.Column("email", sa.String(length=200), nullable=False),
        sa.Column("steamid64", sa.String(length=30), nullable=True),
        sa.Column("region", sa.String(length=5), nullable=False),
        sa.Column("currency", sa.String(length=5), nullable=False),
        sa.Column("proxy", sa.String(length=300), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("status_note", sa.String(length=500), nullable=True),
        sa.Column("balance", sa.Float(), nullable=True),
        sa.Column("balance_checked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("daily_limit", sa.Integer(), nullable=False),
        sa.Column("gifts_day", sa.Date(), nullable=True),
        sa.Column("gifts_today", sa.Integer(), nullable=False),
        sa.Column("gifts_total", sa.Integer(), nullable=False),
        sa.Column("last_gift_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("errors_in_row", sa.Integer(), nullable=False),
        sa.Column("last_error", sa.String(length=500), nullable=True),
        sa.Column("onboarding_checked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("name"),
    )
    op.create_index("ix_farm_bots_status", "farm_bots", ["status"])
    op.create_table(
        "farm_tasks",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("ref", sa.String(length=200), nullable=False),
        sa.Column("bot_id", sa.Integer(), nullable=True),
        sa.Column("app_id", sa.Integer(), nullable=False),
        sa.Column("sub_id", sa.Integer(), nullable=False),
        sa.Column("region", sa.String(length=5), nullable=False),
        sa.Column("invite_url", sa.String(length=500), nullable=False),
        sa.Column("buyer_steamid", sa.String(length=30), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("price_local", sa.Float(), nullable=True),
        sa.Column("paid_local", sa.Float(), nullable=True),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("friends_before", sa.Integer(), nullable=True),
        sa.Column("friend_sent_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("friend_ok_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("reminded_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("purchased_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("next_try_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("error", sa.String(length=1000), nullable=True),
        sa.Column("log", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["bot_id"], ["farm_bots.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("ref"),
    )
    op.create_index("ix_farm_tasks_status", "farm_tasks", ["status"])
    op.create_table(
        "farm_fills",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("bot_id", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("source", sa.String(length=30), nullable=False),
        sa.Column("rub_spent", sa.Float(), nullable=False),
        sa.Column("wallet_received", sa.Float(), nullable=False),
        sa.Column("note", sa.String(length=300), nullable=True),
        sa.ForeignKeyConstraint(["bot_id"], ["farm_bots.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_farm_fills_bot_id", "farm_fills", ["bot_id"])


def downgrade() -> None:
    # f1a8d3c6e902 already dropped them (the farm was removed): drop only what is still there
    existing = set(sa.inspect(op.get_bind()).get_table_names())
    for table in ("farm_fills", "farm_tasks", "farm_bots"):
        if table in existing:
            op.drop_table(table)
