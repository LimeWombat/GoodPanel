"""add_supplier_order_ledger_to_orders

Revision ID: f3b8c2d1e0a4
Revises: e27fe904eb5e
Create Date: 2026-09-24 02:55:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "f3b8c2d1e0a4"
down_revision: Union[str, Sequence[str], None] = "e27fe904eb5e"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    with op.batch_alter_table("orders", schema=None) as batch_op:
        batch_op.add_column(sa.Column("supplier_order_id", sa.Text(), nullable=True))
        batch_op.add_column(sa.Column("supplier_payload_encrypted", sa.Text(), nullable=True))
        batch_op.create_index(batch_op.f("ix_orders_supplier_order_id"), ["supplier_order_id"], unique=False)


def downgrade() -> None:
    """Downgrade schema."""
    with op.batch_alter_table("orders", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_orders_supplier_order_id"))
        batch_op.drop_column("supplier_payload_encrypted")
        batch_op.drop_column("supplier_order_id")
