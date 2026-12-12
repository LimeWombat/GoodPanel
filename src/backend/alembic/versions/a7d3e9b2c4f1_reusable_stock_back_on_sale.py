"""inventory_items: a reusable item (one text for every buyer) is on sale again after its first sale

Revision ID: a7d3e9b2c4f1
Revises: e2b6a8d4c1f7
Create Date: 2026-10-25 06:00:00.000000

"""

from typing import Sequence, Union

from alembic import op

revision: str = "a7d3e9b2c4f1"
down_revision: Union[str, Sequence[str], None] = "e2b6a8d4c1f7"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # until 25.10 the first sale moved a reusable item to «reserved» and nothing ever gave it back, so the next
    # buyer found the stock empty (app/services/inventory_service.py now leaves it available)
    op.execute("UPDATE inventory_items SET status = 'available' WHERE is_reusable = 1 AND status = 'reserved'")


def downgrade() -> None:
    pass
