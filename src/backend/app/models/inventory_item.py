# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/models/inventory_item.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from datetime import datetime
from enum import Enum
from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.db.base import Base, TimestampMixin
class ItemStatus(str, Enum):
    AVAILABLE = 'available'
    RESERVED = 'reserved'
    SOLD = 'sold'
    ARCHIVED = 'archived'
class ItemType(str, Enum):
    KEY = 'key'
    ACCOUNT = 'account'
    TEXT = 'text'
    FILE = 'file'
class InventoryItem(Base, TimestampMixin):
    __tablename__ = 'inventory_items'
    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    product_id: Mapped[int] = mapped_column(Integer, ForeignKey('products.id', ondelete='CASCADE'), nullable=False, index=True)
    item_type: Mapped[str] = mapped_column(String(50), default=ItemType.KEY.value, nullable=False)
    data_encrypted: Mapped[str] = mapped_column(Text, nullable=False)
    is_reusable: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    status: Mapped[str] = mapped_column(String(50), default=ItemStatus.AVAILABLE.value, nullable=False, index=True)
    reserved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    sold_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    product = relationship('Product', back_populates='inventory_items')
    order = relationship('Order', back_populates='delivered_item', uselist=False)