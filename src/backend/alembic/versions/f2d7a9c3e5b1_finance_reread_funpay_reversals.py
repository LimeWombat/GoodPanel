"""finance_operations: re-read FunPay — «Отменено» is a reversed operation that moved money

Revision ID: f2d7a9c3e5b1
Revises: e8c4b2a6f1d3
Create Date: 2026-10-10 02:00:00.000000

"""

from typing import Sequence, Union

from alembic import op

revision: str = "f2d7a9c3e5b1"
down_revision: Union[str, Sequence[str], None] = "e8c4b2a6f1d3"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # the rows were read with the wrong meaning of «Отменено»; with none left the next sync of the account
    # reads the whole FunPay history again (app/services/finance_sync.py)
    op.execute("DELETE FROM finance_operations WHERE marketplace = 'funpay'")


def downgrade() -> None:
    pass
