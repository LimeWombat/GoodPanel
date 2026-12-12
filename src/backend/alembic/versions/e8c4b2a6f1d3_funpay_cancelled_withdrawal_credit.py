"""finance_operations: FunPay «Отмена вывода денег» is the cancelled withdrawal, not «other»

Revision ID: e8c4b2a6f1d3
Revises: d5a9e3f1c7b2
Create Date: 2026-10-10 01:30:00.000000

"""

from typing import Sequence, Union

from alembic import op

revision: str = "e8c4b2a6f1d3"
down_revision: Union[str, Sequence[str], None] = "d5a9e3f1c7b2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # the first read stored these credits as «other / done»; their «Вывод денег» rows are already cancelled
    op.execute(
        "UPDATE finance_operations SET kind = 'withdrawal', status = 'cancelled' "
        "WHERE marketplace = 'funpay' AND title LIKE 'Отмена вывода%'"
    )


def downgrade() -> None:
    op.execute(
        "UPDATE finance_operations SET kind = 'other', status = 'done' "
        "WHERE marketplace = 'funpay' AND title LIKE 'Отмена вывода%'"
    )
