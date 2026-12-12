# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/plugins/smm_manual_close.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from __future__ import annotations
from sqlalchemy import func, update
from sqlalchemy.ext.asyncio import AsyncSession
from app.models.smm_order import SmmOrder, SmmOrderState
async def close_by_hand(db: AsyncSession, order_id: int) -> None:
    await db.execute(update(SmmOrder).where(SmmOrder.order_id == order_id, SmmOrder.state == SmmOrderState.RUNNING.value).values(state=SmmOrderState.DONE.value, settled=func.coalesce(SmmOrder.settled, 'manual')))