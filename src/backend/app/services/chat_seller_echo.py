# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/chat_seller_echo.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from datetime import datetime, timedelta, timezone
from typing import Optional
from sqlalchemy import and_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from app.connectors.funpay_dates import PAID_NOTICE_WORDS, PAID_NOTICE_WORDS_EN
from app.models.chat import ChatConversation, ChatMessage
from app.models.order import Order, OrderStatus
DELIVERY_ECHO_WINDOW = timedelta(minutes=10)
PAYMENT_ECHO_WINDOW = timedelta(seconds=5)
def _utc(dt: Optional[datetime]) -> Optional[datetime]:
    if dt is None:
        return
    else:
        if dt.tzinfo is None:
            return dt.replace(tzinfo=timezone.utc)
        else:
            return dt.astimezone(timezone.utc)
async def is_delivery_echo(db: AsyncSession, conv: ChatConversation, now: datetime) -> bool:
    if not conv.order_id:
        return False
    else:
        order = await db.get(Order, conv.order_id)
        if not order or order.status not in (OrderStatus.DELIVERED.value, OrderStatus.COMPLETED.value):
            return False
        else:
            changed = _utc(order.updated_at)
            return bool(changed and now - changed <= DELIVERY_ECHO_WINDOW)
async def is_payment_message_echo(db: AsyncSession, conv: ChatConversation, msg_time: datetime) -> bool:
    if conv.marketplace != 'funpay' or conv.id is None:
        return False
    else:
        await db.flush()
        lo = (msg_time - PAYMENT_ECHO_WINDOW).replace(tzinfo=None)
        hi = (msg_time + PAYMENT_ECHO_WINDOW).replace(tzinfo=None)
        found = await db.execute(select(ChatMessage.id).where(and_(ChatMessage.conversation_id == conv.id, ChatMessage.sender_type == 'system', or_(ChatMessage.content.like(f'%{PAID_NOTICE_WORDS}%'), ChatMessage.content.like(f'%{PAID_NOTICE_WORDS_EN}%')), ChatMessage.created_at >= lo, ChatMessage.created_at <= hi)).limit(1))
        return found.first() is not None
async def is_own_automatic_text(db: AsyncSession, conv: ChatConversation, msg_time: datetime, now: datetime) -> bool:
    return await is_delivery_echo(db, conv, now) or await is_payment_message_echo(db, conv, msg_time)