"""users.ui_language: the language of the panel's own texts (Telegram, notifications)

Revision ID: e2b6a8d4c1f7
Revises: d6a2f8c4e1b7
Create Date: 2026-10-23 12:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "e2b6a8d4c1f7"
down_revision: Union[str, Sequence[str], None] = "d6a2f8c4e1b7"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("users", schema=None) as batch_op:
        batch_op.add_column(sa.Column("ui_language", sa.String(length=5), nullable=False, server_default="ru"))


def downgrade() -> None:
    with op.batch_alter_table("users", schema=None) as batch_op:
        batch_op.drop_column("ui_language")
