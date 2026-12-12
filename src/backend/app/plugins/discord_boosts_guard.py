# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/plugins/discord_boosts_guard.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from __future__ import annotations
import logging
from typing import Any, Dict
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.i18n import tr
from app.models.plugin_event import PluginEvent
from app.plugins.buyer_wait import STATE_LEVEL
from app.plugins.discord_boosts_helpers import parse_float, product_cfg
logger = logging.getLogger(__name__)
OVERRUN_PCT = 10.0
def over_plan(actual: float, planned: float, net_rub: float) -> bool:
    if actual <= 0:
        return False
    else:
        return actual > net_rub or (planned > 0 and actual > planned * (1 + OVERRUN_PCT / 100))
HOLD_PREFIX = 'hold:'
_OFF = ':off'
async def hold_lot(holds: Dict[int, float], db: AsyncSession, plugin_id: str, product: Any, reason: str, p_settings: Dict[str, Any]) -> None:
    cost = parse_float(p_settings.get('cost_rub'), (-1.0))
    holds[int(product.id)] = cost
    db.add(PluginEvent(plugin_id=plugin_id, level=STATE_LEVEL, text=f'{HOLD_PREFIX}{int(product.id)}:{cost}'))
    db.add(PluginEvent(plugin_id=plugin_id, level='warning', text=tr('Лоты товара «{name}» сняты с продажи: {reason}', name=product.name, reason=reason)))
    try:
        await db.commit()
    except Exception:
        await db.rollback()
        logger.exception('[HoldBoost] could not record the hold of product %s', product.id)
async def is_held(holds: Dict[int, float], db: AsyncSession, plugin_id: str, product: Any) -> bool:
    key = int(product.id)
    if key not in holds:
        text = await db.scalar(select(PluginEvent.text).where(PluginEvent.plugin_id == plugin_id, PluginEvent.level == STATE_LEVEL, PluginEvent.text.like(f'{HOLD_PREFIX}{key}:%')).order_by(PluginEvent.id.desc()).limit(1))
        if not isinstance(text, str) or text.endswith(_OFF):
            return False
        else:
            holds[key] = parse_float(text.rsplit(':', 1)[(-1)], (-1.0))
    if parse_float(product_cfg(product).get('cost_rub'), (-1.0)) != holds[key]:
        holds.pop(key, None)
        db.add(PluginEvent(plugin_id=plugin_id, level=STATE_LEVEL, text=f'{HOLD_PREFIX}{key}{_OFF}'))
        await db.commit()
        return False
    else:
        return True