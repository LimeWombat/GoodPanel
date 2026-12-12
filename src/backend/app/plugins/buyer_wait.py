# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/plugins/buyer_wait.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from __future__ import annotations
from typing import Optional
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.models.plugin_event import PluginEvent
STATE_LEVEL = 'state'
_WAIT = 'wait:'
_DONE = 'done'
async def mark_wait(db: AsyncSession, plugin_id: str, order_id: int, quantity: int) -> None:
    db.add(PluginEvent(plugin_id=plugin_id, order_id=order_id, level=STATE_LEVEL, text=f'{_WAIT}{max(1, int(quantity))}'))
async def close_wait(db: AsyncSession, plugin_id: str, order_id: int) -> None:
    if await waiting_quantity(db, plugin_id, order_id) is not None:
        db.add(PluginEvent(plugin_id=plugin_id, order_id=order_id, level=STATE_LEVEL, text=_DONE))
async def waiting_quantity(db: AsyncSession, plugin_id: str, order_id: int) -> Optional[int]:
    text = await db.scalar(select(PluginEvent.text).where(PluginEvent.plugin_id == plugin_id, PluginEvent.order_id == order_id, PluginEvent.level == STATE_LEVEL).order_by(PluginEvent.id.desc()).limit(1))
    if not text or not text.startswith(_WAIT):
        return None
    else:
        try:
            return max(1, int(text[len(_WAIT):]))
        except ValueError:
            return 1