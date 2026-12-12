"""rent accounts and sessions of the Steam rent plugin; drop the unused steam_rental_accounts / rental_sessions

The old tables came with the schema baseline and never had logic or rows (prod checked read-only 07.11: 0 and 0).
The new ones keep the login, the password, the pending password, the .maFile and the proxy encrypted (since 16.11 the
panel signs in with the .maFile and returns the access by itself; plan docs/plans/plugin-steam-rent-return.md).

Revision ID: c3e9a1f5b7d2
Revises: c9a4e2d7b1f3
Create Date: 2026-11-07 00:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "c3e9a1f5b7d2"
down_revision: Union[str, Sequence[str], None] = "c9a4e2d7b1f3"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.drop_table("rental_sessions")
    op.drop_table("steam_rental_accounts")
    op.create_table(
        "rent_accounts",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(length=128), nullable=False),
        sa.Column("login_encrypted", sa.Text(), nullable=False),
        sa.Column("password_encrypted", sa.Text(), nullable=False),
        sa.Column("pending_password_encrypted", sa.Text(), nullable=True),
        sa.Column("mafile_encrypted", sa.Text(), nullable=True),
        sa.Column("proxy_encrypted", sa.Text(), nullable=True),
        sa.Column("games", sa.String(length=255), nullable=False),
        sa.Column("note", sa.Text(), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("reset_attempts", sa.Integer(), nullable=False),
        sa.Column("next_reset_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_password_changed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_reset_error", sa.String(length=500), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_rent_accounts_status", "rent_accounts", ["status"])
    op.create_index("ix_rent_accounts_next_reset_at", "rent_accounts", ["next_reset_at"])
    op.create_table(
        "rent_account_products",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("account_id", sa.Integer(), nullable=False),
        sa.Column("product_id", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(["account_id"], ["rent_accounts.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["product_id"], ["products.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("account_id", "product_id", name="uq_rent_account_products"),
    )
    op.create_index("ix_rent_account_products_account_id", "rent_account_products", ["account_id"])
    op.create_index("ix_rent_account_products_product_id", "rent_account_products", ["product_id"])
    op.create_table(
        "rent_sessions",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("account_id", sa.Integer(), nullable=True),
        sa.Column("product_id", sa.Integer(), nullable=True),
        sa.Column("order_id", sa.Integer(), nullable=False),
        sa.Column("marketplace", sa.String(length=20), nullable=False),
        sa.Column("buyer", sa.String(length=150), nullable=False),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ends_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("hours", sa.Integer(), nullable=False),
        sa.Column("bonus_hours", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("warned_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("ended_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("end_reason", sa.String(length=16), nullable=False),
        sa.Column("reset_status", sa.String(length=16), nullable=False),
        sa.Column("guard_codes_issued", sa.Integer(), nullable=False),
        sa.Column("revenue_rub", sa.Float(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["account_id"], ["rent_accounts.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["product_id"], ["products.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["order_id"], ["orders.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("order_id", name="uq_rent_sessions_order_id"),
    )
    op.create_index("ix_rent_sessions_account_id", "rent_sessions", ["account_id"])
    op.create_index("ix_rent_sessions_product_id", "rent_sessions", ["product_id"])
    op.create_index("ix_rent_sessions_buyer", "rent_sessions", ["buyer"])
    op.create_index("ix_rent_sessions_status_ends", "rent_sessions", ["status", "ends_at"])
    op.create_table(
        "rent_extensions",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("session_id", sa.Integer(), nullable=False),
        sa.Column("order_id", sa.Integer(), nullable=False),
        sa.Column("hours", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("refunded_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["session_id"], ["rent_sessions.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["order_id"], ["orders.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("order_id", name="uq_rent_extensions_order_id"),
    )
    op.create_index("ix_rent_extensions_session_id", "rent_extensions", ["session_id"])


def downgrade() -> None:
    op.drop_table("rent_extensions")
    op.drop_table("rent_sessions")
    op.drop_table("rent_account_products")
    op.drop_table("rent_accounts")
    op.create_table(
        "steam_rental_accounts",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("login", sa.String(length=128), nullable=False),
        sa.Column("password_encrypted", sa.String(length=512), nullable=False),
        sa.Column("shared_secret", sa.String(length=256), nullable=True),
        sa.Column("mafile_json", sa.Text(), nullable=True),
        sa.Column("game", sa.String(length=64), nullable=True),
        sa.Column("status", sa.String(length=32), nullable=True),
        sa.Column("hourly_price", sa.Float(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=True),
        sa.Column("updated_at", sa.DateTime(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_steam_rental_accounts_game", "steam_rental_accounts", ["game"], unique=False)
    op.create_index("ix_steam_rental_accounts_id", "steam_rental_accounts", ["id"], unique=False)
    op.create_index("ix_steam_rental_accounts_login", "steam_rental_accounts", ["login"], unique=False)
    op.create_index("ix_steam_rental_accounts_status", "steam_rental_accounts", ["status"], unique=False)
    op.create_table(
        "rental_sessions",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("account_id", sa.Integer(), nullable=False),
        sa.Column("buyer_id", sa.String(length=64), nullable=False),
        sa.Column("buyer_username", sa.String(length=128), nullable=False),
        sa.Column("order_id", sa.String(length=64), nullable=True),
        sa.Column("duration_hours", sa.Integer(), nullable=True),
        sa.Column("started_at", sa.DateTime(), nullable=True),
        sa.Column("expires_at", sa.DateTime(), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=True),
        sa.Column("temporary_password", sa.String(length=128), nullable=True),
        sa.ForeignKeyConstraint(["account_id"], ["steam_rental_accounts.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_rental_sessions_buyer_id", "rental_sessions", ["buyer_id"], unique=False)
    op.create_index("ix_rental_sessions_id", "rental_sessions", ["id"], unique=False)
    op.create_index("ix_rental_sessions_order_id", "rental_sessions", ["order_id"], unique=False)
    op.create_index("ix_rental_sessions_status", "rental_sessions", ["status"], unique=False)
