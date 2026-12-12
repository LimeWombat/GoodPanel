"""Drop the Steam gift farm tables (the integration was removed)

Revision ID: f1a8d3c6e902
Revises: e4a7c2b9d1f3
Create Date: 2026-10-15 12:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "f1a8d3c6e902"
down_revision: Union[str, Sequence[str], None] = "e4a7c2b9d1f3"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    existing = set(sa.inspect(bind).get_table_names())
    for table in ("farm_fills", "farm_tasks", "farm_bots"):
        if table in existing:
            op.drop_table(table)


def downgrade() -> None:
    # the farm is gone for good: nothing to restore
    pass
