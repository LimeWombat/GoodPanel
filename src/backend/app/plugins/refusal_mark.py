# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/plugins/refusal_mark.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from __future__ import annotations
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession
from app.models.plugin_event import PluginEvent
from app.plugins.buyer_wait import STATE_LEVEL
_REFUSED = 'refused'
async def mark_refused(db: AsyncSession, plugin_id: str, order_id: int) -> None:
    if await was_refused(db, plugin_id, order_id):
        return
    else:
        db.add(PluginEvent(plugin_id=plugin_id, order_id=order_id, level=STATE_LEVEL, text=_REFUSED))
async def was_refused(db: AsyncSession, plugin_id: str, order_id: int) -> bool:
    found = await db.scalar(select(PluginEvent.id).where(PluginEvent.plugin_id == plugin_id, PluginEvent.order_id == order_id, PluginEvent.level == STATE_LEVEL, PluginEvent.text == _REFUSED).limit(1))
    return found is not None
async def clear_refused(db: AsyncSession, plugin_id: str, order_id: int) -> None:
    await db.execute(delete(PluginEvent).where(PluginEvent.plugin_id == plugin_id, PluginEvent.order_id == order_id, PluginEvent.level == STATE_LEVEL, PluginEvent.text == _REFUSED))