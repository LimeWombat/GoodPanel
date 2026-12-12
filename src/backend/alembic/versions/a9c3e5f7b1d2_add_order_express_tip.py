"""add express_paid and tip_rub to orders

Revision ID: a9c3e5f7b1d2
Revises: d4a8f1c6e2b9
Create Date: 2026-10-02 12:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

from app.services.order_extras import extract_paid_extras

# revision identifiers, used by Alembic.
revision: str = "a9c3e5f7b1d2"
down_revision: Union[str, Sequence[str], None] = "d4a8f1c6e2b9"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema; fill the new columns for existing orders from their saved option values."""
    with op.batch_alter_table("orders", schema=None) as batch_op:
        batch_op.add_column(sa.Column("express_paid", sa.Boolean(), server_default="0", nullable=False))
        batch_op.add_column(sa.Column("tip_rub", sa.Float(), server_default="0", nullable=False))

    conn = op.get_bind()
    rows = conn.execute(
        sa.text("SELECT id, subcategory FROM orders WHERE marketplace = 'ggsel' AND subcategory IS NOT NULL")
    ).fetchall()
    for order_id, subcategory in rows:
        express, tip = extract_paid_extras(str(subcategory).split(" | "))
        if express or tip:
            conn.execute(
                sa.text("UPDATE orders SET express_paid = :e, tip_rub = :t WHERE id = :i"),
                {"e": express, "t": tip, "i": order_id},
            )


def downgrade() -> None:
    """Downgrade schema."""
    with op.batch_alter_table("orders", schema=None) as batch_op:
        batch_op.drop_column("tip_rub")
        batch_op.drop_column("express_paid")
