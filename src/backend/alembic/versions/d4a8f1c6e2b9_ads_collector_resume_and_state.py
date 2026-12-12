"""ads collector: resume a day after a restart, state that survives a restart

Revision ID: d4a8f1c6e2b9
Revises: a9c3e7f1b5d2
Create Date: 2026-10-01 12:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "d4a8f1c6e2b9"
down_revision: Union[str, Sequence[str], None] = "a9c3e7f1b5d2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "ads_day_categories",
        sa.Column("ad_date", sa.Date(), nullable=False),
        sa.Column("category_id", sa.BigInteger(), autoincrement=False, nullable=False),
        sa.Column("rows", sa.Integer(), nullable=False),
        sa.Column("captured_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("ad_date", "category_id"),
    )
    op.create_table(
        "ads_collector_state",
        sa.Column("key", sa.String(length=50), nullable=False),
        sa.Column("value", sa.Text(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("key"),
    )
    # Categories already saved for a date count as done, so an unfinished day carries on from there.
    op.execute(
        "INSERT INTO ads_day_categories (ad_date, category_id, rows, captured_at) "
        "SELECT ad_date, category_id, COUNT(*), MAX(captured_at) FROM ads_bid_days GROUP BY ad_date, category_id"
    )
    # Days lost to a dead cookie (401) used up their 3 attempts within minutes; they were never really tried.
    op.execute(
        "UPDATE ads_collect_runs SET status = 'auth_error' "
        "WHERE status = 'error' AND (error LIKE '%HTTP 401%' OR error LIKE '%cookie%')"
    )
    # Runs left «running» by a restart.
    op.execute(
        "UPDATE ads_collect_runs SET status = 'interrupted', "
        "error = 'Прервано перезапуском сервиса; день будет продолжен' WHERE status = 'running'"
    )


def downgrade() -> None:
    op.execute("UPDATE ads_collect_runs SET status = 'error' WHERE status = 'auth_error'")
    op.execute("UPDATE ads_collect_runs SET status = 'partial' WHERE status = 'interrupted'")
    op.drop_table("ads_collector_state")
    op.drop_table("ads_day_categories")
