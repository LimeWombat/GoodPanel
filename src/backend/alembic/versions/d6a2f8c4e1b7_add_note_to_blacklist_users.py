"""add_note_to_blacklist_users

Revision ID: d6a2f8c4e1b7
Revises: d6a1f3b8c2e7
Create Date: 2026-10-21 15:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "d6a2f8c4e1b7"
down_revision: Union[str, Sequence[str], None] = "d6a1f3b8c2e7"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("blacklist_users", schema=None) as batch_op:
        batch_op.add_column(sa.Column("note", sa.Text(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("blacklist_users", schema=None) as batch_op:
        batch_op.drop_column("note")
