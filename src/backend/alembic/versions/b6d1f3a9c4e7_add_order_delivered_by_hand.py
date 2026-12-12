"""orders.delivered_by_hand: the seller closed or issued the order himself

The heartbeat counts «orders the panel delivered itself» (services/hub_report.py). The seller's «Выдать со склада» goes
through the same DeliveryEngine as the automatic delivery and `confirm-manual` with a text sets the same
`delivery_payload_delivered`, so the order itself must say who delivered it. New code sets the mark; here the old
orders that were closed by hand are marked: done, and nothing of the panel's own delivery on them — no stock item, no
supplier order id, no Nova journal, no plugin journal entry. (An old «Выдать со склада» has a stock item and cannot
be told from an automatic one; it leaves the 30-day window by itself.)

Revision ID: b6d1f3a9c4e7
Revises: d7b2e4f1a8c3
Create Date: 2026-11-09 18:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "b6d1f3a9c4e7"
down_revision: Union[str, Sequence[str], None] = "d7b2e4f1a8c3"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("orders", schema=None) as batch_op:
        batch_op.add_column(sa.Column("delivered_by_hand", sa.Boolean(), server_default="0", nullable=False))
    op.execute(
        "UPDATE orders SET delivered_by_hand = 1"
        " WHERE status IN ('delivered', 'completed')"
        " AND delivered_item_id IS NULL"
        " AND COALESCE(supplier_order_id, '') = ''"
        " AND supplier_payload_encrypted IS NULL"
        " AND id NOT IN (SELECT order_id FROM plugin_events WHERE order_id IS NOT NULL)"
    )


def downgrade() -> None:
    with op.batch_alter_table("orders", schema=None) as batch_op:
        batch_op.drop_column("delivered_by_hand")
