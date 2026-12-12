# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/plugins/margin.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from __future__ import annotations
from typing import Any
from sqlalchemy.ext.asyncio import AsyncSession
from app.models.order import Order
from app.services import marketplace_fee
async def net_revenue(db: AsyncSession, order: Order, quantity: int) -> float:
    fee_share = await marketplace_fee.order_fee_share(db, order, our_price_rub=order.total_price, quantity=max(1, quantity))
    return float(order.total_price) * (1.0 - fee_share)
def margin_pct(net_rub: float, cost_rub: float) -> float:
    if net_rub <= 0:
        return (-100.0)
    else:
        return (net_rub - cost_rub) / net_rub * 100.0
def min_margin_setting(raw: Any, default: float) -> float:
    if raw in (None, ''):
        return default
    else:
        try:
            value = float(raw)
        except (TypeError, ValueError):
            return default
        if value != value or value in (float('inf'), float('-inf')) or value < 0:
            return default
        else:
            return value
def is_negative_margin_setting(raw: Any) -> bool:
    try:
        return float(raw) < 0
    except (TypeError, ValueError):
        return False