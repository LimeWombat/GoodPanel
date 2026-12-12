"""add kosell_rentals table for KOSell rent plugin

Revision ID: d4f8b2c6a1e9
Revises: c3e7a1d9b5f2
Create Date: 2026-11-19 00:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "d4f8b2c6a1e9"
down_revision: Union[str, Sequence[str], None] = "c3e7a1d9b5f2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    insp = sa.inspect(op.get_bind())
    if "kosell_rentals" in insp.get_table_names():
        return
    op.create_table(
        "kosell_rentals",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("order_id", sa.Integer(), nullable=False),
        sa.Column("parent_id", sa.Integer(), nullable=True),
        sa.Column("kind", sa.String(length=16), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("product_id", sa.Integer(), nullable=True),
        sa.Column("kosell_product_id", sa.Integer(), nullable=False),
        sa.Column("hours", sa.Integer(), nullable=False),
        sa.Column("marketplace", sa.String(length=20), nullable=False),
        sa.Column("buyer", sa.String(length=150), nullable=False),
        sa.Column("rental_uid", sa.String(length=128), nullable=True),
        sa.Column("steam_login", sa.String(length=128), nullable=True),
        sa.Column("password_encrypted", sa.Text(), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("cost_rub", sa.Float(), nullable=True),
        sa.Column("warned_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("ended_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("end_reason", sa.String(length=32), nullable=False),
        sa.Column("error", sa.String(length=500), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["order_id"], ["orders.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["parent_id"], ["kosell_rentals.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["product_id"], ["products.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("order_id", name="uq_kosell_rentals_order_id"),
    )
    op.create_index("ix_kosell_rentals_parent_id", "kosell_rentals", ["parent_id"])
    op.create_index("ix_kosell_rentals_product_id", "kosell_rentals", ["product_id"])
    op.create_index("ix_kosell_rentals_kosell_product_id", "kosell_rentals", ["kosell_product_id"])
    op.create_index("ix_kosell_rentals_buyer", "kosell_rentals", ["buyer"])
    op.create_index("ix_kosell_rentals_rental_uid", "kosell_rentals", ["rental_uid"])
    op.create_index("ix_kosell_rentals_status_expires", "kosell_rentals", ["status", "expires_at"])


def downgrade() -> None:
    insp = sa.inspect(op.get_bind())
    if "kosell_rentals" not in insp.get_table_names():
        return
    op.drop_table("kosell_rentals")
