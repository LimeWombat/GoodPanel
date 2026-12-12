# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/chat_hot_poll.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from __future__ import annotations
import logging
import time
from datetime import datetime, timedelta, timezone
from typing import Dict, Set
from sqlalchemy import and_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from app.models.chat import ChatConversation
from app.models.marketplace_account import MarketplaceAccount
from app.models.order import Order, OrderStatus
from app.models.product import Product
logger = logging.getLogger(__name__)
HOT_POLL_SECONDS = 5.0
ACTIVE_CHAT_MINUTES = 30
OPEN_ORDER_HOURS = 2
_FINAL = (OrderStatus.DELIVERED.value, OrderStatus.COMPLETED.value, OrderStatus.REFUNDED.value, OrderStatus.FAILED.value)
_MARKETPLACES = ('ggsel', 'digiseller')
_hot_last: Dict[int, float] = {}
def now() -> float:
    return time.monotonic()
def reset() -> None:
    _hot_last.clear()
async def hot_account_ids(db: AsyncSession) -> Set[int]:
    at = datetime.now(timezone.utc)
    since = at - timedelta(minutes=ACTIVE_CHAT_MINUTES)
    fresh = at - timedelta(hours=OPEN_ORDER_HOURS)
    rows = await db.execute(select(Order.marketplace, Order.marketplace_account_id).join(Product, Product.id == Order.product_id).outerjoin(ChatConversation, ChatConversation.order_id == Order.id).where(Product.delivery_source.like('plugin:%'), Order.marketplace.in_(_MARKETPLACES), Order.marketplace_account_id.is_not(None), or_(and_(Order.status.notin_(_FINAL), Order.created_at >= fresh), ChatConversation.last_message_at >= since)).distinct())
    found = rows.all()
    if not found:
        return set()
    else:
        accounts = (await db.execute(select(MarketplaceAccount.id, MarketplaceAccount.marketplace).where(MarketplaceAccount.is_active == True, MarketplaceAccount.marketplace.in_(('ggsel', 'digiseller')), MarketplaceAccount.id.in_({acc_id for _, acc_id in found})))).all()
        hot = set()
        for marketplace, account_id in found:
            kind = 'ggsel' if marketplace == 'ggsel' else 'digiseller'
            for acc_id, acc_kind in accounts:
                if acc_kind == kind and account_id == acc_id:
                        hot.add(acc_id)
        return hot
async def poll_hot(db: AsyncSession) -> int:
    # irreducible cflow, using cdg fallback
    # ***<module>.poll_hot: Failure: Compilation Error
    from app.services.chat_sync_service import ChatSyncService
    ids = await hot_account_ids(db)
    if not ids:
        _hot_last.clear()
        return 0
    else:
        total = 0
        at = now()
        for acc in (await db.execute(select(MarketplaceAccount).where(MarketplaceAccount.id.in_(ids)))).scalars():
            if at - _hot_last.get(acc.id, float('-inf')) < HOT_POLL_SECONDS:
                continue
                if acc.marketplace == 'ggsel':
                    if ChatSyncService._ggsel_poll.backing_off(acc.id):
                        continue
                        _hot_last[acc.id] = at
                        total += await ChatSyncService._poll_ggsel_debates(db, acc)
                    from app.services.plati_chats import PlatiChats
                    _hot_last[acc.id] = at
                    total += await PlatiChats.sync(db, acc, force=True)
            for gone in set(_hot_last) - ids:
                _hot_last.pop(gone, None)
            return total
                        except Exception as e:
                                logger.warning(f'[ChatHotPoll] account #{acc.id}: {e}')