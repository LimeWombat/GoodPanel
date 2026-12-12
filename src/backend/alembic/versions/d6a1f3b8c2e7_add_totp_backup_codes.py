"""add_totp_backup_codes

One-time backup codes for the panel's 2FA login (a lost phone): sha256 hashes as a JSON list.

Revision ID: d6a1f3b8c2e7
Revises: d6a1f4b8c2e3
Create Date: 2026-10-21 14:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "d6a1f3b8c2e7"
down_revision: Union[str, Sequence[str], None] = "d6a1f4b8c2e3"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("users") as batch:
        batch.add_column(sa.Column("totp_backup_codes", sa.Text(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("users") as batch:
        batch.drop_column("totp_backup_codes")
