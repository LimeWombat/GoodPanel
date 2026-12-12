"""own_stock_auto_delivery_back

The FunPay lot sync copied FunPay's own auto-delivery icon into products.auto_delivery, also of a «Склад» product
linked to a lot. The panel delivers those keys in the chat, so the lot has no icon, the flag went False and
stock_visibility stopped hiding the lot when its keys ran out. Nothing else sets the flag False on own stock (the
«Склад» screen and link_lot create it True), so it is turned back on; NULL (old raw-SQL rows) counts as off too.
The GGSel sync copied a paused offer's status into products.is_active, also when the panel itself had paused an
empty own-stock offer (hidden_by_stock): such a product never came back after a refill, so it is switched on again.

Revision ID: d7b2e4f1a8c3
Revises: c6e1a8f3b2d9
Create Date: 2026-11-03 21:00:00.000000

"""

from typing import Sequence, Union

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "d7b2e4f1a8c3"
down_revision: Union[str, Sequence[str], None] = "c6e1a8f3b2d9"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(
        "UPDATE products SET auto_delivery = 1 WHERE own_stock = 1 AND (auto_delivery = 0 OR auto_delivery IS NULL)"
    )
    op.execute(
        "UPDATE products SET is_active = 1 WHERE own_stock = 1 AND hidden_by_stock = 1 AND is_active = 0"
        " AND ggsel_offer_id IS NOT NULL AND ggsel_offer_id != ''"
    )


def downgrade() -> None:
    # which rows the sync had turned off is not known any more; the flag stays on
    pass
