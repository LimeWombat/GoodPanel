# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/steam_rent_refunds.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from __future__ import annotations
from datetime import datetime, timedelta
from sqlalchemy import ColumnElement, case, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from app.models.order import Order, OrderStatus
from app.models.rent import RentExtension, RentSession, RentSessionStatus
TIME_REFUNDED = 'time_refunded'
def revenue_minus(price: float | None) -> ColumnElement[float]:
    amount = float(price or 0.0)
    return case((RentSession.revenue_rub < amount, 0.0), else_=RentSession.revenue_rub - amount)
async def refund_revenue_of_ended(db: AsyncSession, now: datetime) -> None:
    since = now - timedelta(days=30)
    rows = (await db.execute(select(RentExtension.id, RentExtension.session_id, Order.total_price).join(Order, Order.id == RentExtension.order_id).join(RentSession, RentSession.id == RentExtension.session_id).where(RentExtension.refunded_at.is_(None), Order.status == OrderStatus.REFUNDED.value, RentSession.status != RentSessionStatus.ACTIVE.value, RentSession.ended_at >= since))).all()
    for ext_id, session_id, price in rows:
        res = await db.execute(update(RentExtension).where(RentExtension.id == ext_id, RentExtension.refunded_at.is_(None)).values(refunded_at=now).execution_options(synchronize_session=False))
        if getattr(res, 'rowcount', 0) != 1:
            await db.rollback()
            continue
        else:
            await db.execute(update(RentSession).where(RentSession.id == session_id).values(revenue_rub=revenue_minus(price), updated_at=now).execution_options(synchronize_session=False))
            await db.commit()
    mains = (await db.execute(select(RentSession.id, Order.total_price).join(Order, Order.id == RentSession.order_id).where(Order.status == OrderStatus.REFUNDED.value, RentSession.status != RentSessionStatus.ACTIVE.value, RentSession.end_reason == 'time', RentSession.ended_at >= since))).all()
    for session_id, price in mains:
        res = await db.execute(update(RentSession).where(RentSession.id == session_id, RentSession.end_reason == 'time').values(end_reason=TIME_REFUNDED, revenue_rub=revenue_minus(price), updated_at=now).execution_options(synchronize_session=False))
        if getattr(res, 'rowcount', 0) != 1:
            await db.rollback()
        else:
            await db.commit()