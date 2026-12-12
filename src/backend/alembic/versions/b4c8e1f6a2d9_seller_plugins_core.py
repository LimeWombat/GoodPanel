"""seller plugins: a product delivered by a plugin, plugin secrets, plugin journal

Revision ID: b4c8e1f6a2d9
Revises: b5e2d8c1a4f7
Create Date: 2026-10-25 18:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "b4c8e1f6a2d9"
down_revision: Union[str, Sequence[str], None] = "b5e2d8c1a4f7"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("products") as batch:
        batch.add_column(sa.Column("delivery_source", sa.String(64), nullable=False, server_default="stock"))
        batch.add_column(sa.Column("plugin_config", sa.Text(), nullable=True))
    with op.batch_alter_table("plugin_configs") as batch:
        batch.add_column(sa.Column("secrets_encrypted", sa.Text(), nullable=True))
    op.create_table(
        "plugin_events",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("plugin_id", sa.String(64), nullable=False),
        sa.Column("order_id", sa.Integer(), nullable=True),
        sa.Column("level", sa.String(16), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_plugin_events_id", "plugin_events", ["id"])
    op.create_index("ix_plugin_events_plugin_id", "plugin_events", ["plugin_id"])
    op.create_index("ix_plugin_events_order_id", "plugin_events", ["order_id"])
    op.create_index("ix_plugin_events_created_at", "plugin_events", ["created_at"])


def downgrade() -> None:
    op.drop_table("plugin_events")
    with op.batch_alter_table("plugin_configs") as batch:
        batch.drop_column("secrets_encrypted")
    with op.batch_alter_table("products") as batch:
        batch.drop_column("plugin_config")
        batch.drop_column("delivery_source")
