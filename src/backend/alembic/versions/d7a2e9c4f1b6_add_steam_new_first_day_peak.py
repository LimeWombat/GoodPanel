"""add_steam_new_first_day_peak

Revision ID: d7a2e9c4f1b6
Revises: c4e8a1f2b7d9
Create Date: 2026-10-06 18:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "d7a2e9c4f1b6"
down_revision: Union[str, Sequence[str], None] = "c4e8a1f2b7d9"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    with op.batch_alter_table("steam_new_releases", schema=None) as batch_op:
        batch_op.add_column(sa.Column("first_day_peak", sa.Integer(), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    with op.batch_alter_table("steam_new_releases", schema=None) as batch_op:
        batch_op.drop_column("first_day_peak")
