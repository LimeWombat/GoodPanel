"""add catalog_demand: GGSel demand for Nova catalog items (tab «Покрытие каталога»)

Revision ID: a3d9f6c1e7b2
Revises: e1f8a2c3b4d5
Create Date: 2026-09-27 20:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "a3d9f6c1e7b2"
down_revision: Union[str, Sequence[str], None] = "e1f8a2c3b4d5"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "catalog_demand",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("snapshot_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("category", sa.String(length=20), nullable=False),
        sa.Column("nova_id", sa.String(length=120), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("group_name", sa.String(length=255), nullable=False),
        sa.Column("region", sa.String(length=20), nullable=False),
        sa.Column("in_stock", sa.Boolean(), nullable=False),
        sa.Column("region_ok", sa.Boolean(), nullable=False),
        sa.Column("region_note", sa.String(length=255), nullable=False),
        sa.Column("wholesale_rub", sa.Float(), nullable=True),
        sa.Column("sold", sa.Integer(), nullable=True),
        sa.Column("offers", sa.Integer(), nullable=True),
        sa.Column("median_rub", sa.Float(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_catalog_demand_snapshot_at", "catalog_demand", ["snapshot_at"])
    op.create_index("ix_catalog_demand_snapshot_cat", "catalog_demand", ["snapshot_at", "category"])


def downgrade() -> None:
    op.drop_table("catalog_demand")
