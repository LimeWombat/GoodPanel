# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/models/review.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from datetime import datetime, timezone
from typing import Optional
from sqlalchemy import Boolean, DateTime, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column
from app.db.base import Base
def _now() -> datetime:
    return datetime.now(timezone.utc)
class Review(Base):
    __tablename__ = 'reviews'
    __table_args__ = (UniqueConstraint('marketplace', 'platform_order_id', name='uq_reviews_marketplace_order'),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    marketplace: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    account_id: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    platform_order_id: Mapped[str] = mapped_column(String(64), nullable=False)
    external_order_id: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    rating: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    text: Mapped[str] = mapped_column(Text, nullable=False, default='')
    buyer_name: Mapped[str] = mapped_column(String(150), nullable=False, default='')
    product_title: Mapped[str] = mapped_column(String(255), nullable=False, default='')
    review_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True, index=True)
    answer_text: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    answer_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    first_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_now)
    removed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)