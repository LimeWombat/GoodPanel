# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/models/money_event.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from datetime import datetime, timezone
from typing import Optional
from sqlalchemy import DateTime, Float, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column
from app.db.base import Base
def _now() -> datetime:
    return datetime.now(timezone.utc)
class MoneyEvent(Base):
    __tablename__ = 'money_journal'
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_now, index=True)
    kind: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default='ok')
    by: Mapped[str] = mapped_column(String(10), nullable=False, default='auto')
    title: Mapped[str] = mapped_column(String(300), nullable=False, default='')
    amount: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    currency: Mapped[str] = mapped_column(String(8), nullable=False, default='RUB')
    marketplace: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    supplier: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    order_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True, index=True)
    external_order_id: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    ref: Mapped[Optional[str]] = mapped_column(String(120), nullable=True, unique=True, index=True)
    details: Mapped[Optional[str]] = mapped_column(Text, nullable=True)