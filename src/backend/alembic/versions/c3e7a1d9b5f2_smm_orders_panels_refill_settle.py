"""smm_orders: panel, status-error tracking, refill counters, refunded sum (AutoSMM stage С2)

Revision ID: c3e7a1d9b5f2
Revises: c3e9a1f5b7d2
Create Date: 2026-11-07 00:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "c3e7a1d9b5f2"
down_revision: Union[str, Sequence[str], None] = "c3e9a1f5b7d2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _columns() -> list[sa.Column]:
    return [
        sa.Column("panel", sa.String(length=8), nullable=False, server_default="1"),
        sa.Column("error_since", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column("refill_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("refilled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("refunded_rub", sa.Float(), nullable=False, server_default="0"),
        sa.Column("settled", sa.String(length=16), nullable=True),
        sa.Column("rule", sa.String(length=16), nullable=True),
    ]


def _present() -> set[str]:
    """Columns `smm_orders` has now: a run that stopped halfway (or a database that already has them) is finished, not
    repeated."""
    insp = sa.inspect(op.get_bind())
    if "smm_orders" not in insp.get_table_names():
        return set()
    return {c["name"] for c in insp.get_columns("smm_orders")}


def upgrade() -> None:
    present = _present()
    missing = [c for c in _columns() if c.name not in present]
    if not missing or not present:
        return
    with op.batch_alter_table("smm_orders") as batch:
        for column in missing:
            batch.add_column(column)


def downgrade() -> None:
    present = _present()
    found = [c.name for c in reversed(_columns()) if c.name in present]
    if not found:
        return
    with op.batch_alter_table("smm_orders") as batch:
        for name in found:
            batch.drop_column(name)
