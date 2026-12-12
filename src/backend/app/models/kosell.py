# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/models/kosell.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

# ***<module>: Failure: Different bytecode
from __future__ import annotations
import math
from datetime import datetime, timedelta, timezone
from enum import Enum
from typing import Any, Dict, List, Optional, Set, Tuple
from sqlalchemy import DateTime, Float, ForeignKey, Index, Integer, String, Text, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Mapped, mapped_column
from app.db.base import Base, TimestampMixin
from app.plugins.steam_rent_periods import parse_hours
MSK = timezone(timedelta(hours=3))
def utcnow() -> datetime:
    return datetime.now(timezone.utc)
def aware(ts: datetime) -> datetime:
    if ts.tzinfo is not None:
        return ts
    else:
        return ts.replace(tzinfo=timezone.utc)
def msk(ts: datetime) -> str:
    return aware(ts).astimezone(MSK).strftime('%d.%m %H:%M')
def parse_iso(raw: Any, fallback: datetime) -> datetime:
    text = str(raw or '').strip()
    if not text:
        return fallback
    else:
        try:
            dt = datetime.fromisoformat(text.replace('Z', '+00:00'))
        except ValueError:
            return fallback
        return aware(dt).astimezone(timezone.utc)
def parse_number(value: Any, default: float=0.0) -> float:
    if value in (None, ''):
        return default
    else:
        try:
            parsed = float(str(value).replace(',', '.'))
        except (TypeError, ValueError):
            return default
        if math.isfinite(parsed):
            return parsed
        else:
            return default
def positive_int(raw: Any) -> Optional[int]:
    if raw in (None, '') or isinstance(raw, bool):
        return None
    else:
        try:
            num = float(str(raw).strip().replace(',', '.'))
        except (TypeError, ValueError):
            return None
        return int(num) if math.isfinite(num) and num == int(num) and (int(num) > 0) else None
def hours_from_options(options: List[Dict[str, Any]]) -> Optional[int]:
    for opt in options or []:
        for key in ['value', 'user_data', 'variant']:
            hours = parse_hours(str(opt.get(key) or ''))
            if hours:
                return hours
class KosellRentalKind(str, Enum):
    RENT = 'rent'
    EXTEND = 'extend'
class KosellRentalStatus(str, Enum):
    PENDING = 'pending'
    ACTIVE = 'active'
    ENDED = 'ended'
    FAILED = 'failed'
    UNCERTAIN = 'uncertain'
class KosellRental(Base, TimestampMixin):
    __tablename__ = 'kosell_rentals'
    __table_args__ = (Index('ix_kosell_rentals_status_expires', 'status', 'expires_at'),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    order_id: Mapped[int] = mapped_column(Integer, ForeignKey('orders.id', ondelete='CASCADE'), nullable=False, unique=True)
    parent_id: Mapped[int | None] = mapped_column(Integer, ForeignKey('kosell_rentals.id', ondelete='SET NULL'), nullable=True, index=True)
    kind: Mapped[str] = mapped_column(String(16), nullable=False, default=KosellRentalKind.RENT.value)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default=KosellRentalStatus.PENDING.value)
    product_id: Mapped[int | None] = mapped_column(Integer, ForeignKey('products.id', ondelete='SET NULL'), nullable=True, index=True)
    kosell_product_id: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    hours: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    marketplace: Mapped[str] = mapped_column(String(20), nullable=False, default='')
    buyer: Mapped[str] = mapped_column(String(150), nullable=False, default='', index=True)
    rental_uid: Mapped[str | None] = mapped_column(String(128), nullable=True, index=True)
    steam_login: Mapped[str | None] = mapped_column(String(128), nullable=True)
    password_encrypted: Mapped[str | None] = mapped_column(Text, nullable=True)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    cost_rub: Mapped[float | None] = mapped_column(Float, nullable=True)
    warned_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    end_reason: Mapped[str] = mapped_column(String(32), nullable=False, default='')
    error: Mapped[str | None] = mapped_column(String(500), nullable=True)
async def by_order(db: AsyncSession, order_id: int) -> Optional[KosellRental]:
    return (await db.execute(select(KosellRental).where(KosellRental.order_id == order_id))).scalar_one_or_none()
async def rental_for_chat(db: AsyncSession, order_id: int) -> Optional[KosellRental]:
    row = await by_order(db, order_id)
    if row is not None and row.parent_id is not None:
        return await db.get(KosellRental, row.parent_id)
    else:
        return row
async def active_rent_of(db: AsyncSession, kosell_product_id: int, marketplace: str, buyer: str, now: datetime) -> Optional[KosellRental]:
    if not buyer:
        return
    else:
        return (await db.execute(select(KosellRental).where(KosellRental.kind == KosellRentalKind.RENT.value, KosellRental.status == KosellRentalStatus.ACTIVE.value, KosellRental.kosell_product_id == kosell_product_id, KosellRental.marketplace == marketplace, KosellRental.buyer == buyer, KosellRental.rental_uid.is_not(None), KosellRental.expires_at > now).order_by(KosellRental.expires_at.desc()).limit(1))).scalar_one_or_none()
async def known_rental_uids(db: AsyncSession) -> Set[str]:
    rows = (await db.execute(select(KosellRental.rental_uid).where(KosellRental.rental_uid.is_not(None)))).scalars().all()
    return {str(uid) for uid in rows if uid}
# return {'parent': None}
async def commit_pending(db: AsyncSession, existing: Optional[KosellRental], order_id: int, product_id: Optional[int], kosell_product_id: int, hours: int, marketplace: str, buyer: str, cost_rub: float, now: datetime, *, parent: Optional[KosellRental]) -> KosellRental:
    row = existing or KosellRental(order_id=order_id, kosell_product_id=kosell_product_id)
    if existing is None:
        db.add(row)
    row.parent_id = parent.id if parent is not None else None
    row.kind = KosellRentalKind.EXTEND.value if parent is not None else KosellRentalKind.RENT.value
    row.status = KosellRentalStatus.PENDING.value
    row.product_id = product_id
    row.kosell_product_id = kosell_product_id
    row.hours = hours
    row.marketplace = marketplace
    row.buyer = buyer
    row.cost_rub = cost_rub
    row.rental_uid = parent.rental_uid if parent is not None else None
    row.steam_login = parent.steam_login if parent is not None else None
    row.password_encrypted = None
    row.expires_at = None
    row.error = None
    row.created_at = now
    row.updated_at = now
    await db.commit()
    return row
def match_active_candidates(active_items: List[Dict[str, Any]], kosell_product_id: int, hours: int, known_uids: Set[str]) -> List[Dict[str, Any]]:
    out = []
    for item in active_items:
        uid = str(item.get('rental_uid') or '').strip()
        if not uid or uid in known_uids:
            continue
        else:
            try:
                pid = int(item.get('product_id') or 0)
                dur = int(item.get('duration_hours') or 0)
            except (TypeError, ValueError):
                pass
            else:
                if pid == kosell_product_id and dur == hours:
                        out.append(item)
    return out
SHIFTED, NOT_ACTIVE, CONFLICT = ('shifted', 'not_active', 'conflict')
@6
async def shift_active_rent(db: AsyncSession, rent_id: int, delta_hours: int, now: datetime, *, tries: int) -> Tuple[str, Optional[KosellRental]]:
    for _ in range(tries):
        cur = (await db.execute(select(KosellRental.status, KosellRental.expires_at, KosellRental.hours).where(KosellRental.id == rent_id).execution_options(populate_existing=True))).first()
        if cur is None or cur[0] != KosellRentalStatus.ACTIVE.value or cur[1] is None:
            return (NOT_ACTIVE, None)
        else:
            _, exp, hrs = cur
            res = await db.execute(update(KosellRental).where(KosellRental.id == rent_id, KosellRental.status == KosellRentalStatus.ACTIVE.value, KosellRental.expires_at == exp, KosellRental.hours == hrs).values(expires_at=aware(exp) + timedelta(hours=delta_hours), hours=max(0, hrs + delta_hours), warned_at=None, updated_at=now).execution_options(synchronize_session=False))
            await db.commit()
            if getattr(res, 'rowcount', 0) == 1:
                fresh = (await db.execute(select(KosellRental).where(KosellRental.id == rent_id).execution_options(populate_existing=True))).scalar_one()
                return (SHIFTED, fresh)
    return (CONFLICT, None)