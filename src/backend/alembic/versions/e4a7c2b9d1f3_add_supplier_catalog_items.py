"""supplier_catalog_items: the supplier catalog as last seen, for the catalog sync (new / removed / changed items)

Revision ID: e4a7c2b9d1f3
Revises: d8f2b6a4c1e9
Create Date: 2026-10-13 18:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "e4a7c2b9d1f3"
down_revision: Union[str, Sequence[str], None] = "d8f2b6a4c1e9"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "supplier_catalog_items",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("supplier", sa.String(length=20), nullable=False),
        sa.Column("kind", sa.String(length=20), nullable=False),
        sa.Column("item_id", sa.String(length=160), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("region", sa.String(length=40), nullable=False),
        sa.Column("raw_json", sa.Text(), nullable=False),
        sa.Column("digest", sa.String(length=64), nullable=False),
        sa.Column("first_seen_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("changed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("removed_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("supplier", "kind", "item_id", name="uq_supplier_catalog_item"),
    )
    op.create_index("ix_supplier_catalog_kind", "supplier_catalog_items", ["supplier", "kind"])


def downgrade() -> None:
    op.drop_index("ix_supplier_catalog_kind", table_name="supplier_catalog_items")
    op.drop_table("supplier_catalog_items")
