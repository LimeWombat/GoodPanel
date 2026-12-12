# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/models/marketplace_account.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from datetime import datetime
from enum import Enum
from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.db.base import Base, TimestampMixin
class MarketplaceType(str, Enum):
    FUNPAY = 'funpay'
    DIGISELLER = 'digiseller'
    TELEGRAM = 'telegram'
    CUSTOM = 'custom'
class MarketplaceAccount(Base, TimestampMixin):
    __tablename__ = 'marketplace_accounts'
    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    marketplace: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    credentials_encrypted: Mapped[str | None] = mapped_column(Text, nullable=True)
    seller_id: Mapped[str | None] = mapped_column(String(100), nullable=True)
    avatar_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    proxy_id: Mapped[int | None] = mapped_column(Integer, ForeignKey('proxies.id', ondelete='SET NULL'), nullable=True)
    proxy = relationship('Proxy', back_populates='marketplace_accounts')
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, index=True)
    auto_raise_lots: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    auto_delivery_enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    auto_response_enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    balance: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    currency: Mapped[str] = mapped_column(String(10), default='RUB', nullable=False)
    status_message: Mapped[str | None] = mapped_column(String(255), nullable=True)
    last_sync_at: Mapped[str | None] = mapped_column(String(50), nullable=True)
    orders = relationship('Order', back_populates='marketplace_account')