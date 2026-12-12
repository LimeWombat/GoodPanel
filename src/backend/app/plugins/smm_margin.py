# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/plugins/smm_margin.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from __future__ import annotations
from typing import Any, Dict, Optional, Tuple
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.i18n import tr
from app.models.order import Order
def cost_detail(bought: int, info: Optional[Dict[str, Any]]) -> str:
    if not info or 'rate' not in info:
        return ''
    else:
        rate = f"{info['rate']:g}"
        if info.get('per_unit') is None:
            text = tr('{total} по {rate} за 1000', total=info['total'], rate=rate)
        else:
            text = tr('{bought} шт. × {per_unit} = {total} по {rate} за 1000', bought=bought, per_unit=info['per_unit'], total=info['total'], rate=rate)
        if info.get('fx'):
            text += tr(', курс $ {fx}', fx=f"{info['fx']:g}")
        return f' ({text})'
async def margin_ok(db: AsyncSession, order: Order, quantity: int, cost_rub: float, min_margin: float, info: Optional[Dict[str, Any]]) -> Tuple[str, float, float]:
    from app.services import marketplace_fee
    fee_share = await marketplace_fee.order_fee_share(db, order, our_price_rub=order.total_price, quantity=quantity)
    net_rub = order.total_price * (1 - fee_share)
    if net_rub - cost_rub < min_margin:
        why = tr('маржа заказа мала: выручка {net} ₽, себестоимость {cost} ₽{detail} — проверьте цену лота и «Сколько отправить за 1 шт. лота»', net=round(net_rub, 2), cost=round(cost_rub, 2), detail=cost_detail(quantity, info))
        return (why, fee_share, net_rub)
    else:
        return ('', fee_share, net_rub)