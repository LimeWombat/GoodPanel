# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/models/claude_ops.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from sqlalchemy import Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column
from app.db.base import Base, TimestampMixin
class ClaudeMailAccount(Base, TimestampMixin):
    __tablename__ = 'claude_mail_accounts'
    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    email: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    provider: Mapped[str] = mapped_column(String(32), nullable=False, default='outlook_oauth2')
    password_encrypted: Mapped[str | None] = mapped_column(Text, nullable=True)
    refresh_token_encrypted: Mapped[str | None] = mapped_column(Text, nullable=True)
    client_id: Mapped[str | None] = mapped_column(String(120), nullable=True)
    imap_host: Mapped[str | None] = mapped_column(String(255), nullable=True)
    imap_port: Mapped[int] = mapped_column(Integer, nullable=False, default=993)
    label: Mapped[str | None] = mapped_column(String(120), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
class ClaudeGoogleAccount(Base, TimestampMixin):
    __tablename__ = 'claude_google_accounts'
    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    email: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    password_encrypted: Mapped[str | None] = mapped_column(Text, nullable=True)
    totp_secret_encrypted: Mapped[str | None] = mapped_column(Text, nullable=True)
    recovery_email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default='warming', index=True)
    busy_until: Mapped[str | None] = mapped_column(String(20), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
class ClaudeProAccount(Base, TimestampMixin):
    __tablename__ = 'claude_pro_accounts'
    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    country: Mapped[str] = mapped_column(String(16), nullable=False, default='NL')
    proxy_uri_encrypted: Mapped[str | None] = mapped_column(Text, nullable=True)
    email: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    password_encrypted: Mapped[str | None] = mapped_column(Text, nullable=True)
    mail_account_id: Mapped[int | None] = mapped_column(Integer, ForeignKey('claude_mail_accounts.id', ondelete='SET NULL'), nullable=True, index=True)
    google_account_id: Mapped[int | None] = mapped_column(Integer, ForeignKey('claude_google_accounts.id', ondelete='SET NULL'), nullable=True, index=True)
    drop_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    kyc_cost: Mapped[float | None] = mapped_column(Float, nullable=True)
    paid_at: Mapped[str | None] = mapped_column(String(20), nullable=True)
    expires_at: Mapped[str | None] = mapped_column(String(20), nullable=True)
    order_ref: Mapped[str | None] = mapped_column(String(120), nullable=True)
    marketplace: Mapped[str | None] = mapped_column(String(20), nullable=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default='new', index=True)
    checklist_json: Mapped[str] = mapped_column(Text, nullable=False, default='{}')
    buyer_token_hash: Mapped[str | None] = mapped_column(String(64), nullable=True, unique=True, index=True)
    buyer_token_encrypted: Mapped[str | None] = mapped_column(Text, nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
class ClaudeOpsSettings(Base, TimestampMixin):
    __tablename__ = 'claude_ops_settings'
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    darkstore_api_key_encrypted: Mapped[str | None] = mapped_column(Text, nullable=True)
    darkstore_pinned_json: Mapped[str] = mapped_column(Text, nullable=False, default='[]')