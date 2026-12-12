"""market tracker: revenue estimate per category day, baseline visits cover no day, popular flag

Revision ID: c7e3a9d1f5b2
Revises: b5d9e2a7c4f1
Create Date: 2026-10-03 10:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "c7e3a9d1f5b2"
down_revision: Union[str, Sequence[str], None] = "b5d9e2a7c4f1"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("market_category_days") as batch:
        batch.add_column(sa.Column("revenue_rub", sa.Float(), nullable=False, server_default="0"))
    with op.batch_alter_table("market_categories") as batch:
        batch.add_column(sa.Column("popular", sa.Boolean(), nullable=False, server_default="0"))
    # Rows written by the first visit of a category (visits = 1 so far, no growth) were stored as «1 day with
    # 0 sales»: they are baselines and must not count as an observed day.
    op.execute(
        "UPDATE market_category_days SET span_days = 0 WHERE sold_delta = 0 AND category_slug IN "
        "(SELECT slug FROM market_categories WHERE visits = 1)"
    )


def downgrade() -> None:
    with op.batch_alter_table("market_categories") as batch:
        batch.drop_column("popular")
    with op.batch_alter_table("market_category_days") as batch:
        batch.drop_column("revenue_rub")
