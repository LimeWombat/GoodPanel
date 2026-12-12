# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/plugin_inflight.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from __future__ import annotations
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.i18n import tr
from app.models.kosell import KosellRental, KosellRentalStatus
from app.models.order import Order, OrderStatus
from app.models.product import Product
from app.models.rent import RentSession, RentSessionStatus
from app.plugins.seller import PLUGIN_SOURCE_PREFIX
_ACTIVE_ORDER_STATUSES = (OrderStatus.RESERVING.value, OrderStatus.SUPPLIER_PROCESSING.value, OrderStatus.WAITING_BUYER_INPUT.value)
_ACTIVE_KOSELL_STATUSES = (KosellRentalStatus.PENDING.value, KosellRentalStatus.ACTIVE.value)
async def inflight_reason(db: AsyncSession, plugin_id: str) -> str:
    source = f'{PLUGIN_SOURCE_PREFIX}{plugin_id}'
    busy_order = (await db.execute(select(Order.id).join(Product, Order.product_id == Product.id).where(Product.delivery_source == source, Order.status.in_(_ACTIVE_ORDER_STATUSES)).limit(1))).scalar_one_or_none()
    if busy_order is not None:
        return tr('У плагина есть заказы в работе — дождитесь их завершения перед заменой')
    else:
        if plugin_id == 'steam_rent':
            busy_rent = (await db.execute(select(RentSession.id).where(RentSession.status == RentSessionStatus.ACTIVE.value).limit(1))).scalar_one_or_none()
            if busy_rent is not None:
                return tr('Есть активная аренда Steam — дождитесь окончания аренды перед заменой')
        if plugin_id == 'kosell_rent':
            busy_kosell = (await db.execute(select(KosellRental.id).where(KosellRental.status.in_(_ACTIVE_KOSELL_STATUSES)).limit(1))).scalar_one_or_none()
            if busy_kosell is not None:
                return tr('Есть активная аренда KOSell — дождитесь окончания аренды перед заменой')
        return ''