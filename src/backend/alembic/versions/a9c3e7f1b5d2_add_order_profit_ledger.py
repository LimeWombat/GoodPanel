"""add_order_profit_ledger

Revision ID: a9c3e7f1b5d2
Revises: c2d7e5a9f1b3
Create Date: 2026-09-30 18:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "a9c3e7f1b5d2"
down_revision: Union[str, Sequence[str], None] = "c2d7e5a9f1b3"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

COLUMNS = ("cost_rub", "fx_rate", "fee_share", "net_rub", "profit_rub")


def upgrade() -> None:
    with op.batch_alter_table("orders", schema=None) as batch_op:
        for name in COLUMNS:
            batch_op.add_column(sa.Column(name, sa.Float(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("orders", schema=None) as batch_op:
        for name in reversed(COLUMNS):
            batch_op.drop_column(name)
