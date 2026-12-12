"""account_deleted_at

«Отключить аккаунт» is an archive: the account row stays with ``deleted_at`` so its id is never handed to a new
account (and with it the old chats, reviews and money operations).

Revision ID: d6a1f4b8c2e3
Revises: c5e9a3d7b1f2
Create Date: 2026-10-21 15:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "d6a1f4b8c2e3"
down_revision: Union[str, Sequence[str], None] = "c5e9a3d7b1f2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("marketplace_accounts") as batch:
        batch.add_column(sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True))
        batch.create_index("ix_marketplace_accounts_deleted_at", ["deleted_at"])


def downgrade() -> None:
    with op.batch_alter_table("marketplace_accounts") as batch:
        batch.drop_index("ix_marketplace_accounts_deleted_at")
        batch.drop_column("deleted_at")
