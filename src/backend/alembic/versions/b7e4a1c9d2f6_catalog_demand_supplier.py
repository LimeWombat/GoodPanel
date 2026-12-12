"""catalog_demand.supplier: coverage per supplier (Nova today, more later)

Revision ID: b7e4a1c9d2f6
Revises: a3d9f6c1e7b2
Create Date: 2026-09-28 16:30:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "b7e4a1c9d2f6"
down_revision: Union[str, Sequence[str], None] = "a3d9f6c1e7b2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("catalog_demand") as batch:
        batch.add_column(sa.Column("supplier", sa.String(length=20), nullable=False, server_default="nova"))


def downgrade() -> None:
    with op.batch_alter_table("catalog_demand") as batch:
        batch.drop_column("supplier")
