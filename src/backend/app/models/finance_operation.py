# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/models/finance_operation.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from datetime import datetime, timezone
from typing import Optional
from sqlalchemy import DateTime, Float, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column
from app.db.base import Base
def _now() -> datetime:
    return datetime.now(timezone.utc)
class FinanceOperation(Base):
    __tablename__ = 'finance_operations'
    __table_args__ = (UniqueConstraint('marketplace', 'platform_op_id', name='uq_finance_ops_marketplace_op'),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    marketplace: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    account_id: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    platform_op_id: Mapped[str] = mapped_column(String(64), nullable=False)
    kind: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default='done')
    title: Mapped[str] = mapped_column(String(255), nullable=False, default='')
    product_title: Mapped[str] = mapped_column(String(255), nullable=False, default='')
    amount: Mapped[float] = mapped_column(Float, nullable=False)
    currency: Mapped[str] = mapped_column(String(8), nullable=False)
    fee: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    external_order_id: Mapped[Optional[str]] = mapped_column(String(100), nullable=True, index=True)
    op_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    hold_until: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    first_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_now)