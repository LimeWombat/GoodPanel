# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/plugins/smm_stats.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from __future__ import annotations
from datetime import datetime, timedelta, timezone
from typing import Any, Dict
from sqlalchemy import case, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from app.models.order import Order
from app.models.smm_order import SmmOrder, SmmOrderState
async def stats(db: AsyncSession, days: int) -> Dict[str, Any]:
    # ***<module>.stats: Failure: Different bytecode
    since = datetime.now(timezone.utc) - timedelta(days=max(1, days))
    cost = func.coalesce(SmmOrder.charge_rub, Order.cost_rub, 0.0)
    kept = Order.total_price - SmmOrder.refunded_rub
    row = (await db.execute(select, func.count(SmmOrder.id), func.coalesce(func.sum(Order.total_price), 0.0), func.coalesce(func.sum(cost), 0.0), func.coalesce(func.sum(case((SmmOrder.refunded_rub > 0, 1), else_=0)), 0), func.coalesce(func.sum(case((SmmOrder.state == SmmOrderState.RUNNING.value, 1), else_=0)), 0)).join(Order, Order.id == SmmOrder.order_id).where(SmmOrder.created_at >= since, SmmOrder.panel_order_id.is_not(None))).one()
    orders, revenue, spent, refunded, refunds, fees, running, manual = row
    revenue, spent, refunded, fees = (round(float(x), 2) for x in (revenue, spent, refunded, fees))
    return {'days': days, 'orders': int(orders), 'revenue_rub': revenue, 'cost_rub': spent, 'refunded_rub': refunded, 'refunds': int(refunds), 'fees_rub': fees, 'profit_rub': round(revenue - refunded - fees - spent, 2), 'in_work': int(running), 'manual': int(manual)}