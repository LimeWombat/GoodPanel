# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/models/rent.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from datetime import datetime
from enum import Enum
from sqlalchemy import DateTime, Float, ForeignKey, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column
from app.db.base import Base, TimestampMixin
class RentAccountStatus(str, Enum):
    FREE = 'free'
    RENTED = 'rented'
    RESETTING = 'resetting'
    NEEDS_RESET = 'needs_reset'
    PAUSED = 'paused'
class RentSessionStatus(str, Enum):
    ACTIVE = 'active'
    ENDED = 'ended'
class RentAccount(Base, TimestampMixin):
    __tablename__ = 'rent_accounts'
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    title: Mapped[str] = mapped_column(String(128), nullable=False, default='')
    login_encrypted: Mapped[str] = mapped_column(Text, nullable=False)
    password_encrypted: Mapped[str] = mapped_column(Text, nullable=False)
    pending_password_encrypted: Mapped[str | None] = mapped_column(Text, nullable=True)
    mafile_encrypted: Mapped[str | None] = mapped_column(Text, nullable=True)
    proxy_encrypted: Mapped[str | None] = mapped_column(Text, nullable=True)
    games: Mapped[str] = mapped_column(String(255), nullable=False, default='')
    note: Mapped[str] = mapped_column(Text, nullable=False, default='')
    status: Mapped[str] = mapped_column(String(16), nullable=False, default=RentAccountStatus.FREE.value, index=True)
    reset_attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    next_reset_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, index=True)
    last_password_changed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_reset_error: Mapped[str] = mapped_column(String(500), nullable=False, default='')
class RentAccountProduct(Base):
    __tablename__ = 'rent_account_products'
    __table_args__ = (UniqueConstraint('account_id', 'product_id', name='uq_rent_account_products'),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    account_id: Mapped[int] = mapped_column(Integer, ForeignKey('rent_accounts.id', ondelete='CASCADE'), nullable=False, index=True)
    product_id: Mapped[int] = mapped_column(Integer, ForeignKey('products.id', ondelete='CASCADE'), nullable=False, index=True)
class RentSession(Base, TimestampMixin):
    __tablename__ = 'rent_sessions'
    __table_args__ = (Index('ix_rent_sessions_status_ends', 'status', 'ends_at'),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    account_id: Mapped[int | None] = mapped_column(Integer, ForeignKey('rent_accounts.id', ondelete='SET NULL'), nullable=True, index=True)
    product_id: Mapped[int | None] = mapped_column(Integer, ForeignKey('products.id', ondelete='SET NULL'), nullable=True, index=True)
    order_id: Mapped[int] = mapped_column(Integer, ForeignKey('orders.id', ondelete='CASCADE'), nullable=False, unique=True)
    marketplace: Mapped[str] = mapped_column(String(20), nullable=False, default='')
    buyer: Mapped[str] = mapped_column(String(150), nullable=False, default='', index=True)
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    ends_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    hours: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    bonus_hours: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default=RentSessionStatus.ACTIVE.value)
    warned_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    end_reason: Mapped[str] = mapped_column(String(16), nullable=False, default='')
    reset_status: Mapped[str] = mapped_column(String(16), nullable=False, default='none')
    guard_codes_issued: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    revenue_rub: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
class RentExtension(Base):
    __tablename__ = 'rent_extensions'
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    session_id: Mapped[int] = mapped_column(Integer, ForeignKey('rent_sessions.id', ondelete='CASCADE'), nullable=False, index=True)
    order_id: Mapped[int] = mapped_column(Integer, ForeignKey('orders.id', ondelete='CASCADE'), nullable=False, unique=True)
    hours: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    refunded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)