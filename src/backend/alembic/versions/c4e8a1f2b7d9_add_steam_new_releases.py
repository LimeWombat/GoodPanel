"""add_steam_new_releases

Revision ID: c4e8a1f2b7d9
Revises: b9d3f6a1c742
Create Date: 2026-10-06 12:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "c4e8a1f2b7d9"
down_revision: Union[str, Sequence[str], None] = "b9d3f6a1c742"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "steam_new_releases",
        sa.Column("appid", sa.Integer(), autoincrement=False, nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("image_url", sa.String(length=500), nullable=False),
        sa.Column("release_text", sa.String(length=60), nullable=False),
        sa.Column("release_date", sa.Date(), nullable=True),
        sa.Column("upcoming", sa.Boolean(), nullable=False),
        sa.Column("lists_json", sa.Text(), nullable=False),
        sa.Column("reviews", sa.Integer(), nullable=True),
        sa.Column("players", sa.Integer(), nullable=True),
        sa.Column("suppliers_json", sa.Text(), nullable=False),
        sa.Column("first_seen_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("checked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("notified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("hidden", sa.Boolean(), nullable=False),
        sa.PrimaryKeyConstraint("appid"),
    )
    op.create_index("ix_steam_new_releases_last_seen_at", "steam_new_releases", ["last_seen_at"], unique=False)


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index("ix_steam_new_releases_last_seen_at", table_name="steam_new_releases")
    op.drop_table("steam_new_releases")
