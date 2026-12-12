"""add_buyer_input_msgs_seen

Revision ID: b9d3f6a1c742
Revises: a4c7e1b9d305
Create Date: 2026-10-05 21:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "b9d3f6a1c742"
down_revision: Union[str, Sequence[str], None] = "a4c7e1b9d305"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    with op.batch_alter_table("orders", schema=None) as batch_op:
        batch_op.add_column(sa.Column("buyer_input_msgs_seen", sa.Integer(), server_default="0", nullable=False))


def downgrade() -> None:
    """Downgrade schema."""
    with op.batch_alter_table("orders", schema=None) as batch_op:
        batch_op.drop_column("buyer_input_msgs_seen")
