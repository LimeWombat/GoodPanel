"""add_is_unit_rate_to_cloned_lots

Revision ID: e1f8a2c3b4d5
Revises: a7c4e9d2b1f0
Create Date: 2026-09-26 14:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "e1f8a2c3b4d5"
down_revision: Union[str, Sequence[str], None] = "f1c5a9e2d8b4"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    with op.batch_alter_table("cloned_lots", schema=None) as batch_op:
        batch_op.add_column(sa.Column("is_unit_rate", sa.Boolean(), server_default=sa.false(), nullable=False))


def downgrade() -> None:
    """Downgrade schema."""
    with op.batch_alter_table("cloned_lots", schema=None) as batch_op:
        batch_op.drop_column("is_unit_rate")
