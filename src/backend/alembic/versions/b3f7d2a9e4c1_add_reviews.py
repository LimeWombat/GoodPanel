"""add reviews: buyer reviews from every marketplace

Revision ID: b3f7d2a9e4c1
Revises: a8f3c1d6e2b4
Create Date: 2026-10-09 12:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "b3f7d2a9e4c1"
down_revision: Union[str, Sequence[str], None] = "a8f3c1d6e2b4"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "reviews",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("marketplace", sa.String(length=20), nullable=False),
        sa.Column("account_id", sa.Integer(), nullable=False),
        sa.Column("platform_order_id", sa.String(length=64), nullable=False),
        sa.Column("external_order_id", sa.String(length=100), nullable=False),
        sa.Column("rating", sa.Integer(), nullable=True),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("buyer_name", sa.String(length=150), nullable=False),
        sa.Column("product_title", sa.String(length=255), nullable=False),
        sa.Column("review_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("answer_text", sa.Text(), nullable=True),
        sa.Column("answer_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("first_seen_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("removed", sa.Boolean(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("marketplace", "platform_order_id", name="uq_reviews_marketplace_order"),
    )
    with op.batch_alter_table("reviews", schema=None) as batch_op:
        batch_op.create_index("ix_reviews_marketplace", ["marketplace"], unique=False)
        batch_op.create_index("ix_reviews_account_id", ["account_id"], unique=False)
        batch_op.create_index("ix_reviews_external_order_id", ["external_order_id"], unique=False)
        batch_op.create_index("ix_reviews_review_at", ["review_at"], unique=False)


def downgrade() -> None:
    op.drop_table("reviews")
