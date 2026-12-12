# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/plugins/supplier_stuck.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from __future__ import annotations
from datetime import datetime, timedelta, timezone
from typing import Any, Optional
from sqlalchemy import select
from app.core.i18n import tr
from app.models.plugin_event import PluginEvent
from app.plugins.buyer_wait import STATE_LEVEL
STUCK_AFTER_HOURS = 72
async def _sent_at(db: Any, plugin_id: str, order: Any) -> Optional[datetime]:
    order_id = getattr(order, 'id', None)
    if order_id is None:
        return
    else:
        sent = await db.scalar(select(PluginEvent.created_at).where(PluginEvent.plugin_id == plugin_id, PluginEvent.order_id == order_id, PluginEvent.level == STATE_LEVEL, PluginEvent.text == 'done').order_by(PluginEvent.id.desc()).limit(1))
        return sent if isinstance(sent, datetime) else None
async def is_stuck(db: Any, plugin_id: str, order: Any, now: Optional[datetime]=None) -> bool:
    created = await _sent_at(db, plugin_id, order) or getattr(order, 'created_at', None)
    if not isinstance(created, datetime):
        return False
    else:
        if created.tzinfo is None:
            created = created.replace(tzinfo=timezone.utc)
        return (now or datetime.now(timezone.utc)) - created > timedelta(hours=STUCK_AFTER_HOURS)
def stuck_reason(supplier: str, detail: str='') -> str:
    base = tr('заказ у поставщика {supplier} не завершён дольше {hours} ч, проверьте его в кабинете поставщика', supplier=supplier, hours=STUCK_AFTER_HOURS)
    if detail:
        return f'{base}: {detail}'
    else:
        return base