"""chat_conversations.unread_found_by_read: GGSel unread found by reading the debate must survive a restart

Revision ID: c1e8a5d3b7f9
Revises: b9d4e7a1c2f6
Create Date: 2026-11-30 12:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "c1e8a5d3b7f9"
down_revision: Union[str, Sequence[str], None] = "b9d4e7a1c2f6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("chat_conversations", schema=None) as batch_op:
        batch_op.add_column(sa.Column("unread_found_by_read", sa.Boolean(), server_default=sa.false(), nullable=False))


def downgrade() -> None:
    with op.batch_alter_table("chat_conversations", schema=None) as batch_op:
        batch_op.drop_column("unread_found_by_read")
