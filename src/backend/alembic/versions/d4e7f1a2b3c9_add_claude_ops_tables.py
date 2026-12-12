"""add_claude_ops_tables

Revision ID: d4e7f1a2b3c9
Revises: d4f9a2c8e1b0
Create Date: 2026-12-03 10:05:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "d4e7f1a2b3c9"
down_revision: Union[str, Sequence[str], None] = "d4f9a2c8e1b0"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Create owner-only Claude ops, mail receiver, Google Play KZ pool, and settings tables."""
    op.create_table(
        "claude_mail_accounts",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("provider", sa.String(length=32), nullable=False),
        sa.Column("password_encrypted", sa.Text(), nullable=True),
        sa.Column("refresh_token_encrypted", sa.Text(), nullable=True),
        sa.Column("client_id", sa.String(length=120), nullable=True),
        sa.Column("imap_host", sa.String(length=255), nullable=True),
        sa.Column("imap_port", sa.Integer(), nullable=False),
        sa.Column("label", sa.String(length=120), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_claude_mail_accounts_id"), "claude_mail_accounts", ["id"], unique=False)
    op.create_index(op.f("ix_claude_mail_accounts_email"), "claude_mail_accounts", ["email"], unique=False)

    op.create_table(
        "claude_google_accounts",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("password_encrypted", sa.Text(), nullable=True),
        sa.Column("totp_secret_encrypted", sa.Text(), nullable=True),
        sa.Column("recovery_email", sa.String(length=255), nullable=True),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("busy_until", sa.String(length=20), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_claude_google_accounts_id"), "claude_google_accounts", ["id"], unique=False)
    op.create_index(op.f("ix_claude_google_accounts_email"), "claude_google_accounts", ["email"], unique=False)
    op.create_index(op.f("ix_claude_google_accounts_status"), "claude_google_accounts", ["status"], unique=False)

    op.create_table(
        "claude_pro_accounts",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("country", sa.String(length=16), nullable=False),
        sa.Column("proxy_uri_encrypted", sa.Text(), nullable=True),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("password_encrypted", sa.Text(), nullable=True),
        sa.Column("mail_account_id", sa.Integer(), nullable=True),
        sa.Column("google_account_id", sa.Integer(), nullable=True),
        sa.Column("drop_name", sa.String(length=120), nullable=True),
        sa.Column("kyc_cost", sa.Float(), nullable=True),
        sa.Column("paid_at", sa.String(length=20), nullable=True),
        sa.Column("expires_at", sa.String(length=20), nullable=True),
        sa.Column("order_ref", sa.String(length=120), nullable=True),
        sa.Column("marketplace", sa.String(length=20), nullable=True),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("checklist_json", sa.Text(), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["google_account_id"], ["claude_google_accounts.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["mail_account_id"], ["claude_mail_accounts.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_claude_pro_accounts_id"), "claude_pro_accounts", ["id"], unique=False)
    op.create_index(op.f("ix_claude_pro_accounts_email"), "claude_pro_accounts", ["email"], unique=False)
    op.create_index(
        op.f("ix_claude_pro_accounts_mail_account_id"), "claude_pro_accounts", ["mail_account_id"], unique=False
    )
    op.create_index(
        op.f("ix_claude_pro_accounts_google_account_id"), "claude_pro_accounts", ["google_account_id"], unique=False
    )
    op.create_index(op.f("ix_claude_pro_accounts_status"), "claude_pro_accounts", ["status"], unique=False)

    op.create_table(
        "claude_ops_settings",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("darkstore_api_key_encrypted", sa.Text(), nullable=True),
        sa.Column("darkstore_pinned_json", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )


def downgrade() -> None:
    """Drop Claude ops tables."""
    op.drop_table("claude_ops_settings")
    op.drop_index(op.f("ix_claude_pro_accounts_status"), table_name="claude_pro_accounts")
    op.drop_index(op.f("ix_claude_pro_accounts_google_account_id"), table_name="claude_pro_accounts")
    op.drop_index(op.f("ix_claude_pro_accounts_mail_account_id"), table_name="claude_pro_accounts")
    op.drop_index(op.f("ix_claude_pro_accounts_email"), table_name="claude_pro_accounts")
    op.drop_index(op.f("ix_claude_pro_accounts_id"), table_name="claude_pro_accounts")
    op.drop_table("claude_pro_accounts")
    op.drop_index(op.f("ix_claude_google_accounts_status"), table_name="claude_google_accounts")
    op.drop_index(op.f("ix_claude_google_accounts_email"), table_name="claude_google_accounts")
    op.drop_index(op.f("ix_claude_google_accounts_id"), table_name="claude_google_accounts")
    op.drop_table("claude_google_accounts")
    op.drop_index(op.f("ix_claude_mail_accounts_email"), table_name="claude_mail_accounts")
    op.drop_index(op.f("ix_claude_mail_accounts_id"), table_name="claude_mail_accounts")
    op.drop_table("claude_mail_accounts")
