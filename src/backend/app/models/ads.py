# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/models/ads.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Optional
from sqlalchemy import BigInteger, Boolean, Date, DateTime, Index, Integer, Numeric, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column
from app.db.base import Base
def _now() -> datetime:
    return datetime.now(timezone.utc)
class AdsCategory(Base):
    __tablename__ = 'ads_categories'
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=False)
    full_title: Mapped[str] = mapped_column(String(500), nullable=False, default='')
    watched: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    first_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_now)
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_now)
class AdsBidDay(Base):
    __tablename__ = 'ads_bid_days'
    __table_args__ = (UniqueConstraint('category_id', 'ad_date', 'offer_id', name='uq_ads_bid_days_cat_date_offer'), Index('ix_ads_bid_days_cat_date', 'category_id', 'ad_date'))
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    category_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    ad_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    offer_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    offer_title: Mapped[str] = mapped_column(String(500), nullable=False, default='')
    seller_id: Mapped[Optional[int]] = mapped_column(BigInteger, nullable=True, index=True)
    seller_name: Mapped[str] = mapped_column(String(255), nullable=False, default='')
    sum: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    is_own: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    captured_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_now)
class AdsBidSnapshot(Base):
    __tablename__ = 'ads_bid_snapshots'
    __table_args__ = (Index('ix_ads_bid_snapshots_cat_date', 'category_id', 'ad_date'),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    category_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    ad_date: Mapped[date] = mapped_column(Date, nullable=False)
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    offer_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    seller_id: Mapped[Optional[int]] = mapped_column(BigInteger, nullable=True)
    seller_name: Mapped[str] = mapped_column(String(255), nullable=False, default='')
    sum: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    is_own: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    captured_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_now, index=True)
class AdsCollectRun(Base):
    __tablename__ = 'ads_collect_runs'
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    ad_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    kind: Mapped[str] = mapped_column(String(20), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default='running')
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_now)
    finished_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    categories_ok: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    categories_failed: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    rows: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    error: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
class AdsDayCategory(Base):
    __tablename__ = 'ads_day_categories'
    ad_date: Mapped[date] = mapped_column(Date, primary_key=True)
    category_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=False)
    rows: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    captured_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_now)
class AdsCollectorState(Base):
    __tablename__ = 'ads_collector_state'
    key: Mapped[str] = mapped_column(String(50), primary_key=True)
    value: Mapped[str] = mapped_column(Text, nullable=False, default='')
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_now)
class AdsSearchTerm(Base):
    __tablename__ = 'ads_search_terms'
    term: Mapped[str] = mapped_column(String(100), primary_key=True)
    last_queried_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    results: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
class AdsPurchase(Base):
    __tablename__ = 'ads_purchases'
    __table_args__ = (UniqueConstraint('idempotency_key', name='uq_ads_purchases_key'),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    idempotency_key: Mapped[str] = mapped_column(String(120), nullable=False)
    offer_id: Mapped[int] = mapped_column(BigInteger, nullable=False, index=True)
    ggsel_id: Mapped[Optional[int]] = mapped_column(BigInteger, nullable=True)
    offer_title: Mapped[str] = mapped_column(String(500), nullable=False, default='')
    category_id: Mapped[Optional[int]] = mapped_column(BigInteger, nullable=True)
    date_from: Mapped[date] = mapped_column(Date, nullable=False)
    date_to: Mapped[date] = mapped_column(Date, nullable=False)
    daily_sum: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    total: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default='pending')
    error: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_now, index=True)
    finished_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
class AdsPackTemplate(Base):
    __tablename__ = 'ads_pack_templates'
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    rows: Mapped[str] = mapped_column(Text, nullable=False, default='[]')
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_now, onupdate=_now)