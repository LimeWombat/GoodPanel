# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/models/cloned_lot.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from datetime import datetime, timezone
from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.db.base import Base
class ClonedLot(Base):
    __tablename__ = 'cloned_lots'
    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    nova_item_id: Mapped[str | None] = mapped_column(String(100), nullable=True, index=True)
    nova_key_id: Mapped[str | None] = mapped_column(String(100), nullable=True, index=True)
    game_name: Mapped[str] = mapped_column(String(255), nullable=False)
    image_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    source_marketplace: Mapped[str | None] = mapped_column(String(50), default='funpay')
    source_lot_title: Mapped[str] = mapped_column(String(255), nullable=False)
    source_description: Mapped[str | None] = mapped_column(Text, nullable=True)
    source_price_rub: Mapped[float | None] = mapped_column(Float, default=0.0)
    source_seller: Mapped[str | None] = mapped_column(String(100), nullable=True)
    wholesale_cost_usd: Mapped[float | None] = mapped_column(Float, default=0.0)
    wholesale_cost_rub: Mapped[float | None] = mapped_column(Float, default=0.0)
    selling_price_rub: Mapped[float] = mapped_column(Float, nullable=False)
    projected_margin_rub: Mapped[float | None] = mapped_column(Float, default=0.0)
    projected_margin_pct: Mapped[float | None] = mapped_column(Float, default=0.0)
    target_account_id: Mapped[int | None] = mapped_column(Integer, ForeignKey('marketplace_accounts.id', ondelete='SET NULL'), nullable=True)
    target_lot_id: Mapped[str | None] = mapped_column(String(100), nullable=True)
    status: Mapped[str | None] = mapped_column(String(50), default='draft')
    category_type: Mapped[str | None] = mapped_column(String(50), nullable=True)
    is_unit_rate: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, server_default='0')
    auto_delivery_template: Mapped[str | None] = mapped_column(Text, nullable=True)
    custom_options: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))
    target_account = relationship('MarketplaceAccount', foreign_keys=[target_account_id])