# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/models/smm_order.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from datetime import datetime
from enum import Enum
from sqlalchemy import DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column
from app.db.base import Base, TimestampMixin
class SmmOrderState(str, Enum):
    WAITING_LINK = 'waiting_link'
    SUBMITTING = 'submitting'
    RUNNING = 'running'
    REFUSED = 'refused'
    UNKNOWN = 'unknown'
    DONE = 'done'
class SmmOrder(Base, TimestampMixin):
    __tablename__ = 'smm_orders'
    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    order_id: Mapped[int] = mapped_column(Integer, ForeignKey('orders.id', ondelete='CASCADE'), unique=True, nullable=False)
    panel: Mapped[str] = mapped_column(String(8), default='1', server_default='1', nullable=False)
    service_id: Mapped[str] = mapped_column(String(64), nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    link: Mapped[str] = mapped_column(Text, nullable=False)
    state: Mapped[str] = mapped_column(String(20), default=SmmOrderState.SUBMITTING.value, nullable=False)
    panel_order_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    charge_rub: Mapped[float | None] = mapped_column(Float, nullable=True)
    status: Mapped[str | None] = mapped_column(String(32), nullable=True)
    remains: Mapped[int | None] = mapped_column(Integer, nullable=True)
    checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    error_since: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    refill_count: Mapped[int] = mapped_column(Integer, default=0, server_default='0', nullable=False)
    refilled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    refunded_rub: Mapped[float] = mapped_column(Float, default=0.0, server_default='0', nullable=False)
    settled: Mapped[str | None] = mapped_column(String(16), nullable=True)
    rule: Mapped[str | None] = mapped_column(String(16), nullable=True)