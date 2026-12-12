"""add_is_purchase_to_chat_conversations

Revision ID: a7c4e9d2b1f0
Revises: f3b8c2d1e0a4
Create Date: 2026-09-24 12:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "a7c4e9d2b1f0"
down_revision: Union[str, Sequence[str], None] = "f3b8c2d1e0a4"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    with op.batch_alter_table("chat_conversations", schema=None) as batch_op:
        batch_op.add_column(sa.Column("is_purchase", sa.Boolean(), server_default=sa.false(), nullable=False))


def downgrade() -> None:
    """Downgrade schema."""
    with op.batch_alter_table("chat_conversations", schema=None) as batch_op:
        batch_op.drop_column("is_purchase")
