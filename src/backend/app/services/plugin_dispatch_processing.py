# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/plugin_dispatch_processing.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from __future__ import annotations
from typing import Awaitable, Callable
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.i18n import tr
from app.models.order import Order
from app.models.plugin_event import PluginEvent
Sender = Callable[[AsyncSession, Order, str], Awaitable[bool]]
async def processing_accepted(db: AsyncSession, plugin_id: str, order: Order, message: str, send: Sender) -> bool:
    db.add(PluginEvent(plugin_id=plugin_id, order_id=order.id, level='info', text=tr('Поставщик принял заказ, выполняется')))
    await db.commit()
    if message.strip() and (not await send(db, order, message)):
            db.add(PluginEvent(plugin_id=plugin_id, order_id=order.id, level='warning', text=tr('Заказ принят, но сообщение покупателю не ушло')))
            await db.commit()
    return True