"""login 2FA secret on users; marketplace keys no longer kept in plain text there

users.funpay_golden_key / ggsel_api_key / plati_api_key held copies of keys in the clear (written by the old
/auth/credentials); the working copies are encrypted in marketplace_accounts. The columns stay (SQLite), emptied.

Revision ID: d8f2b6a4c1e9
Revises: c3e9a1f7b5d2
Create Date: 2026-10-12 02:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "d8f2b6a4c1e9"
down_revision: Union[str, Sequence[str], None] = "c3e9a1f7b5d2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("users") as batch:
        batch.add_column(sa.Column("totp_secret", sa.String(length=255), nullable=True))
    op.execute("UPDATE users SET funpay_golden_key = NULL, ggsel_api_key = NULL, plati_api_key = NULL")


def downgrade() -> None:
    with op.batch_alter_table("users") as batch:
        batch.drop_column("totp_secret")
