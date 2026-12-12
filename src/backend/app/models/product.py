# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/models/product.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from datetime import datetime
from sqlalchemy import Boolean, DateTime, Float, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.sql import func
from app.db.base import Base
def _default_delivery_template() -> str:
    from app.core.i18n import owner_lang, tr, use_lang
    with use_lang(owner_lang()):
        return tr('Спасибо за покупку!\nВаш лицензионный ключ:\n{data}\n\nАктивация в Steam.')
class Product(Base):
    __tablename__ = 'products'
    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    category: Mapped[str | None] = mapped_column(String(100), default='General', index=True)
    price: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    min_price: Mapped[float | None] = mapped_column(Float, nullable=True)
    currency: Mapped[str | None] = mapped_column(String(10), default='RUB')
    is_active: Mapped[bool | None] = mapped_column(Boolean, default=True)
    auto_delivery: Mapped[bool | None] = mapped_column(Boolean, default=True)
    min_stock_alert: Mapped[int | None] = mapped_column(Integer, default=3)
    hidden_by_stock: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default='0')
    own_stock: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default='0')
    delivery_template: Mapped[str | None] = mapped_column(Text, default=_default_delivery_template)
    funpay_lot_id: Mapped[str | None] = mapped_column(String(100), nullable=True)
    funpay_node_id: Mapped[str | None] = mapped_column(String(100), nullable=True)
    funpay_title: Mapped[str | None] = mapped_column(String(255), nullable=True)
    funpay_account_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    digiseller_id: Mapped[str | None] = mapped_column(String(100), nullable=True)
    ggsel_offer_id: Mapped[str | None] = mapped_column(String(100), nullable=True)
    delivery_source: Mapped[str] = mapped_column(String(64), nullable=False, default='stock', server_default='stock')
    plugin_config: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), onupdate=func.now())
    inventory_items = relationship('InventoryItem', back_populates='product', cascade='all, delete-orphan')
    orders = relationship('Order', back_populates='product')