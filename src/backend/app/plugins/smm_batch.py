# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/plugins/smm_batch.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from __future__ import annotations
import time
from typing import Any, Dict, Tuple
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.connectors.smm_panel import SmmPanelClient, SmmPanelRefused
from app.models.smm_order import SmmOrder, SmmOrderState
from app.plugins.smm_panels import Panel
BATCH_MAX = 100
ANSWER_TTL = 20.0
NO_BATCH_SECONDS = 3600.0
_ANSWERS: Dict[str, Tuple[float, Dict[str, Dict[str, Any]], frozenset]] = {}
_NO_BATCH: Dict[str, float] = {}
def clear_caches() -> None:
    _ANSWERS.clear()
    _NO_BATCH.clear()
async def status_of(db: AsyncSession, panel: Panel, client: SmmPanelClient, row: SmmOrder) -> Dict[str, Any]:
    key, now = (panel.cache_key(), time.monotonic())
    oid = str(row.panel_order_id)
    hit = _ANSWERS.get(key)
    fresh = hit is not None and now - hit[0] < ANSWER_TTL
    if fresh and oid in hit[1]:
        return hit[1][oid]
    else:
        if fresh and oid in hit[2]:
            return await client.status(oid)
        else:
            if now >= _NO_BATCH.get(key, 0.0):
                others = (await db.execute(select(SmmOrder.panel_order_id).where(SmmOrder.panel == row.panel, SmmOrder.state == SmmOrderState.RUNNING.value, SmmOrder.panel_order_id.is_not(None), SmmOrder.settled.is_(None), SmmOrder.id != row.id).order_by(SmmOrder.checked_at.asc().nulls_first(), SmmOrder.id).limit(BATCH_MAX - 1))).scalars().all()
                if others:
                    asked = [oid, *[str(o) for o in others]]
                    try:
                        got = await client.status_many(asked)
                    except SmmPanelRefused:
                        _NO_BATCH[key] = now + NO_BATCH_SECONDS
                    else:
                        for old in [k for k, v in _ANSWERS.items() if now - v[0] > ANSWER_TTL]:
                            del _ANSWERS[old]
                        _ANSWERS[key] = (now, got, frozenset(asked))
                        if oid in got:
                            return got[oid]
            return await client.status(oid)