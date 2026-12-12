# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/models/order.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from datetime import datetime
from enum import Enum
from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.db.base import Base, TimestampMixin
class OrderStatus(str, Enum):
    PENDING = 'pending'
    PAID = 'paid'
    RESERVING = 'reserving'
    WAITING_BUYER_INPUT = 'waiting_buyer_input'
    SUPPLIER_PROCESSING = 'supplier_processing'
    DELIVERED = 'delivered'
    COMPLETED = 'completed'
    REFUNDED = 'refunded'
    FAILED = 'failed'
    REQUIRES_MANUAL = 'requires_manual'
class Order(Base, TimestampMixin):
    __tablename__ = 'orders'
    __table_args__ = (Index('idx_orders_external_marketplace', 'external_order_id', 'marketplace'), Index('ix_orders_created_at', 'created_at'))
    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    external_order_id: Mapped[str] = mapped_column(String(100), unique=True, index=True, nullable=False)
    marketplace: Mapped[str] = mapped_column(String(50), index=True, nullable=False)
    marketplace_account_id: Mapped[int | None] = mapped_column(Integer, ForeignKey('marketplace_accounts.id', ondelete='SET NULL'), nullable=True)
    product_id: Mapped[int | None] = mapped_column(Integer, ForeignKey('products.id', ondelete='SET NULL'), nullable=True)
    external_product_id: Mapped[str | None] = mapped_column(String(100), nullable=True)
    delivered_item_id: Mapped[int | None] = mapped_column(Integer, ForeignKey('inventory_items.id', ondelete='SET NULL'), nullable=True, unique=True)
    customer_id: Mapped[str | None] = mapped_column(String(100), nullable=True)
    customer_name: Mapped[str | None] = mapped_column(String(150), nullable=True)
    product_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    product_image_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    subcategory: Mapped[str | None] = mapped_column(String(255), nullable=True)
    order_date_str: Mapped[str | None] = mapped_column(String(100), nullable=True)
    total_price: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    currency: Mapped[str] = mapped_column(String(10), default='RUB', nullable=False)
    status: Mapped[str] = mapped_column(String(50), default=OrderStatus.PENDING.value, index=True, nullable=False)
    delivery_payload_delivered: Mapped[str | None] = mapped_column(Text, nullable=True)
    supplier_order_id: Mapped[str | None] = mapped_column(Text, index=True, nullable=True)
    supplier_payload_encrypted: Mapped[str | None] = mapped_column(Text, nullable=True)
    delivered_by_hand: Mapped[bool] = mapped_column(Boolean, default=False, server_default='0', nullable=False)
    cost_rub: Mapped[float | None] = mapped_column(Float, nullable=True)
    fx_rate: Mapped[float | None] = mapped_column(Float, nullable=True)
    fee_share: Mapped[float | None] = mapped_column(Float, nullable=True)
    net_rub: Mapped[float | None] = mapped_column(Float, nullable=True)
    profit_rub: Mapped[float | None] = mapped_column(Float, nullable=True)
    express_paid: Mapped[bool] = mapped_column(Boolean, default=False, server_default='0', nullable=False)
    tip_rub: Mapped[float] = mapped_column(Float, default=0.0, server_default='0', nullable=False)
    error_message: Mapped[str | None] = mapped_column(String(500), nullable=True)
    retry_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    requires_manual: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    buyer_notified_low_balance: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    buyer_notified_delay: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    buyer_input_reminders: Mapped[int] = mapped_column(Integer, default=0, server_default='0', nullable=False)
    buyer_input_reminded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    buyer_input_msgs_seen: Mapped[int] = mapped_column(Integer, default=0, server_default='0', nullable=False)
    product = relationship('Product', back_populates='orders')
    delivered_item = relationship('InventoryItem', back_populates='order')
    marketplace_account = relationship('MarketplaceAccount', back_populates='orders')