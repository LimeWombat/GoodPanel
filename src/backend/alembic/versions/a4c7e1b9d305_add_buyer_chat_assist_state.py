"""add_buyer_chat_assist_state

Revision ID: a4c7e1b9d305
Revises: d8f2b6a4c1e7
Create Date: 2026-10-05 20:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "a4c7e1b9d305"
down_revision: Union[str, Sequence[str], None] = "d8f2b6a4c1e7"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    with op.batch_alter_table("orders", schema=None) as batch_op:
        batch_op.add_column(sa.Column("buyer_input_reminders", sa.Integer(), server_default="0", nullable=False))
        batch_op.add_column(sa.Column("buyer_input_reminded_at", sa.DateTime(timezone=True), nullable=True))
    with op.batch_alter_table("chat_conversations", schema=None) as batch_op:
        batch_op.add_column(sa.Column("presale_greeted_at", sa.DateTime(timezone=True), nullable=True))
        batch_op.add_column(sa.Column("call_seller_alerted_at", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    with op.batch_alter_table("chat_conversations", schema=None) as batch_op:
        batch_op.drop_column("call_seller_alerted_at")
        batch_op.drop_column("presale_greeted_at")
    with op.batch_alter_table("orders", schema=None) as batch_op:
        batch_op.drop_column("buyer_input_reminded_at")
        batch_op.drop_column("buyer_input_reminders")
