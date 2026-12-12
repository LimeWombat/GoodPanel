"""product_own_stock

Revision ID: c6e1a8f3b2d9
Revises: a1d4f7b2c9e6
Create Date: 2026-11-03 12:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "c6e1a8f3b2d9"
down_revision: Union[str, Sequence[str], None] = "a1d4f7b2c9e6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("products", schema=None) as batch_op:
        batch_op.add_column(sa.Column("own_stock", sa.Boolean(), nullable=False, server_default=sa.false()))
    # the stock the seller already has: rows in it, a plugin, a lot linked from «Лоты» (FunPay title, «Свой склад»),
    # a product added on «Склад» by hand (its default category, even with a lot id typed in or picked in «Новый лот»,
    # unless the cloner made that lot); mirrors of lots (account sync, cloner) stay out
    op.execute(
        """
        UPDATE products SET own_stock = 1
        WHERE id IN (SELECT DISTINCT product_id FROM inventory_items WHERE product_id IS NOT NULL)
           OR COALESCE(delivery_source, 'stock') != 'stock'
           OR hidden_by_stock = 1
           OR plugin_config = '{"after_plugin": true}'
           OR funpay_title IS NOT NULL
           OR category IN ('Свой склад', 'Own stock')
           OR (category IN ('Игры / Ключи', 'Games / Keys')
               AND NOT EXISTS (SELECT 1 FROM cloned_lots c WHERE c.target_lot_id IS NOT NULL
                   AND c.target_lot_id IN (funpay_lot_id, ggsel_offer_id, digiseller_id)))
        """
    )


def downgrade() -> None:
    with op.batch_alter_table("products", schema=None) as batch_op:
        batch_op.drop_column("own_stock")
