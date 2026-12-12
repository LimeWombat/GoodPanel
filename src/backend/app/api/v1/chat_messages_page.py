# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/api/v1/chat_messages_page.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from typing import List, Optional
from sqlalchemy import and_, desc, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from app.models.chat import ChatMessage
async def messages_page(db: AsyncSession, conversation_id: int, order_id: Optional[int], limit: int, before_id: Optional[int]) -> List[ChatMessage]:
    stmt = select(ChatMessage).where(ChatMessage.conversation_id == conversation_id)
    if order_id:
        stmt = stmt.where(ChatMessage.order_id == order_id)
    if before_id:
        anchor = await db.get(ChatMessage, before_id)
        if anchor is not None and anchor.created_at is not None:
            stmt = stmt.where(or_(ChatMessage.created_at < anchor.created_at, and_(ChatMessage.created_at == anchor.created_at, ChatMessage.id < anchor.id)))
        else:
            stmt = stmt.where(ChatMessage.id < before_id)
    stmt = stmt.order_by(desc(ChatMessage.created_at), desc(ChatMessage.id)).limit(limit)
    res = await db.execute(stmt)
    messages = list(reversed(res.scalars().all()))
    return messages