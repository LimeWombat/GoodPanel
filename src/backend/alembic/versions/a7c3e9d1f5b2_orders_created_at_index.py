"""Index orders.created_at (the order list, analytics and the age sweeps sort and filter by it)

Revision ID: a7c3e9d1f5b2
Revises: f1a8d3c6e902
Create Date: 2026-10-15 20:30:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "a7c3e9d1f5b2"
down_revision: Union[str, Sequence[str], None] = "f1a8d3c6e902"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

INDEX = "ix_orders_created_at"


def upgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    if "orders" in insp.get_table_names() and INDEX not in {i["name"] for i in insp.get_indexes("orders")}:
        op.create_index(INDEX, "orders", ["created_at"])


def downgrade() -> None:
    op.drop_index(INDEX, table_name="orders")
