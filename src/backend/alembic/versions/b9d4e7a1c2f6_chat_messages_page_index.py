"""chat_messages page index (conversation_id, created_at, id)

Revision ID: b9d4e7a1c2f6
Revises: a7c3e9d1b5f2
Create Date: 2026-11-25 12:00:00.000000

"""

from typing import Sequence, Union

from alembic import op

revision: str = "b9d4e7a1c2f6"
down_revision: Union[str, Sequence[str], None] = "a7c3e9d1b5f2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_index(
        "ix_chat_messages_conv_created_id", "chat_messages", ["conversation_id", "created_at", "id"], unique=False
    )


def downgrade() -> None:
    op.drop_index("ix_chat_messages_conv_created_id", table_name="chat_messages")
