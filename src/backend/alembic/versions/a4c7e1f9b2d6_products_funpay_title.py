"""products: FunPay section + «Краткое описание» of the linked lot (orders are matched by them)

Revision ID: a4c7e1f9b2d6
Revises: f2d7a9c3e5b1
Create Date: 2026-10-09 09:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "a4c7e1f9b2d6"
down_revision: Union[str, Sequence[str], None] = "f2d7a9c3e5b1"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("products", schema=None) as batch_op:
        batch_op.add_column(sa.Column("funpay_title", sa.String(length=255), nullable=True))
        batch_op.add_column(sa.Column("funpay_account_id", sa.Integer(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("products", schema=None) as batch_op:
        batch_op.drop_column("funpay_account_id")
        batch_op.drop_column("funpay_title")
