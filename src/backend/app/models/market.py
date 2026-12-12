# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/models/market.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from datetime import date, datetime, timezone
from typing import Optional
from sqlalchemy import BigInteger, Boolean, Date, DateTime, Float, Index, Integer, String
from sqlalchemy.orm import Mapped, mapped_column
from app.db.base import Base
def _now() -> datetime:
    return datetime.now(timezone.utc)
class MarketCategory(Base):
    __tablename__ = 'market_categories'
    slug: Mapped[str] = mapped_column(String(200), primary_key=True)
    root: Mapped[str] = mapped_column(String(100), nullable=False, default='')
    title: Mapped[str] = mapped_column(String(300), nullable=False, default='')
    first_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_now)
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_now)
    gone_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    last_visited_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True, index=True)
    visits: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    lots_total: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    sold_total: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    sold_7d: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    popular: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default='0')
class MarketLot(Base):
    __tablename__ = 'market_lots'
    __table_args__ = (Index('ix_market_lots_category', 'category_slug'),)
    offer_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=False)
    category_slug: Mapped[str] = mapped_column(String(200), nullable=False)
    seller_id: Mapped[Optional[int]] = mapped_column(BigInteger, nullable=True)
    cnt_sell: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    price_rub: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_now)
class MarketCategoryDay(Base):
    __tablename__ = 'market_category_days'
    day: Mapped[date] = mapped_column(Date, primary_key=True)
    category_slug: Mapped[str] = mapped_column(String(200), primary_key=True)
    sold_delta: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    span_days: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    revenue_rub: Mapped[float] = mapped_column(Float, nullable=False, default=0.0, server_default='0')
    lots: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    sellers: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    median_price: Mapped[Optional[float]] = mapped_column(Float, nullable=True)