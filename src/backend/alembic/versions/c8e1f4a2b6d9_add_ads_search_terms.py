"""add ads_search_terms for GGsel category discovery

Revision ID: c8e1f4a2b6d9
Revises: b5d2e8f1a3c7
Create Date: 2026-09-25 14:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "c8e1f4a2b6d9"
down_revision: Union[str, Sequence[str], None] = "b5d2e8f1a3c7"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "ads_search_terms",
        sa.Column("term", sa.String(length=100), nullable=False),
        sa.Column("last_queried_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("results", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("term"),
    )


def downgrade() -> None:
    op.drop_table("ads_search_terms")
