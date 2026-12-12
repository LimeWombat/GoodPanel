"""settle_chat_made_ggsel_orders

Orders the GGSel chat poll used to make from old conversations (status «paid», amount 0, no payment date, no
supplier purchase) are history, not unserved sales: close them so the panel does not write to their buyers.

Revision ID: c5e9a3d7b1f2
Revises: b4d8e2f6a1c3
Create Date: 2026-10-21 12:00:00.000000

"""

from typing import Sequence, Union

from alembic import op

revision: str = "c5e9a3d7b1f2"
down_revision: Union[str, Sequence[str], None] = "b4d8e2f6a1c3"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(
        """
        UPDATE orders
        SET status = 'completed',
            requires_manual = 0,
            buyer_notified_delay = 1,
            buyer_notified_low_balance = 1,
            error_message = 'Запись по переписке, не продажа — панель её не выдавала'
        WHERE marketplace = 'ggsel'
          AND total_price = 0
          AND order_date_str IS NULL
          AND supplier_order_id IS NULL
          AND delivery_payload_delivered IS NULL
          AND delivered_item_id IS NULL
          AND status IN ('paid', 'pending', 'reserving', 'waiting_buyer_input', 'requires_manual')
        """
    )


def downgrade() -> None:
    pass
