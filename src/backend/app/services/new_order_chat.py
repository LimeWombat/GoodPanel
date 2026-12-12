# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/new_order_chat.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import asyncio
import logging
from typing import Any, Dict
from sqlalchemy import select
from app.api.websocket import ws_manager
from app.core.background import spawn
from app.db.session import async_session_factory
from app.models.marketplace_account import MarketplaceAccount
from app.models.order import Order, OrderStatus
logger = logging.getLogger(__name__)
_UNDECIDED = (OrderStatus.PENDING.value, OrderStatus.PAID.value, OrderStatus.RESERVING.value)
DELIVERY_WAIT_SECONDS = 90.0
DELIVERY_POLL_SECONDS = 3.0
async def _wait_for_delivery_attempt(order_id: int) -> None:
    # ***<module>._wait_for_delivery_attempt: Failure: Different control flow
    waited = 0.0
    while waited < DELIVERY_WAIT_SECONDS:
        while True:
            await asyncio.sleep(DELIVERY_POLL_SECONDS)
            waited += DELIVERY_POLL_SECONDS
            async with async_session_factory() as db:
                status = (await db.execute(select(Order.status).where(Order.id == order_id))).scalar()
            if status not in _UNDECIDED:
                pass
async def read_new_order_chat(order_id: int, account_id: int, marketplace: str, invoice_id: Any) -> None:
    # irreducible cflow, using cdg fallback
    # ***<module>.read_new_order_chat: Failure: Compilation Error
    from app.services.chat_sync_service import ChatSyncService
    from app.services.plati_chats import NUDGE_COOLDOWN_SECONDS, PlatiChats
        await _wait_for_delivery_attempt(order_id)
        if marketplace == 'ggsel':
            async with async_session_factory() as db:
                order = await db.get(Order, order_id)
                account = await db.get(MarketplaceAccount, account_id)
                if order and account and account.is_active:
                            await ChatSyncService.resync_ggsel_invoice(db, order, account)
            if marketplace == 'digiseller':
                invoice = int(invoice_id)
                before = PlatiChats._last_read.get(invoice)
                await PlatiChats.resync_invoice(invoice)
                after = PlatiChats._last_read.get(invoice)
                if after is not None and after != before:
                        PlatiChats._last_read[invoice] = after - NUDGE_COOLDOWN_SECONDS
                except Exception as e:
                        logger.warning(f'[NewOrderChat] {marketplace} order #{invoice_id}: chat not read at once: {e}', exc_info=True)
async def announce_new_order(order: Order, account: MarketplaceAccount, invoice_id: Any, data: Dict[str, Any]) -> None:
    # irreducible cflow, using cdg fallback
    try:
        await ws_manager.broadcast('new_order', data)
    except Exception as wse:
        logger.warning(f'Error broadcasting new_order: {wse}', exc_info=True)
    spawn(read_new_order_chat(order.id, account.id, order.marketplace, invoice_id), name='new-order-chat')