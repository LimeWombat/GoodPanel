# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/api/v1/chat_conversation_filters.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from typing import Any, List, Optional
from fastapi import APIRouter, Depends, Query
from sqlalchemy import and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from app.db.session import get_db
from app.models.chat import ChatConversation, ChatMessage
from app.models.order import Order
count_router = APIRouter()
def conversation_conditions(*, marketplace: Optional[str], marketplace_account_id: Optional[int], unread_only: bool, status: Optional[str], search: Optional[str]) -> List[Any]:
    conditions = []
    if marketplace:
        conditions.append(ChatConversation.marketplace == marketplace.lower())
    if marketplace_account_id:
        conditions.append(ChatConversation.marketplace_account_id == marketplace_account_id)
    if unread_only:
        conditions.append(ChatConversation.unread_count > 0)
    if status:
        conditions.append(ChatConversation.status == status)
    clean_search = search.strip() if search else None
    if clean_search:
        s = f'%{clean_search}%'
        msg_subq = select(ChatMessage.conversation_id).where(ChatMessage.content.ilike(s)).scalar_subquery()
        ord_subq = select(Order.id).where(or_(Order.external_order_id.ilike(s), Order.product_name.ilike(s), Order.customer_name.ilike(s))).scalar_subquery()
        msg_ord_subq = select(ChatMessage.conversation_id).where(ChatMessage.order_id.in_(ord_subq)).scalar_subquery()
        conditions.append(or_(ChatConversation.buyer_name.ilike(s), ChatConversation.buyer_id.ilike(s), ChatConversation.external_chat_id.ilike(s), ChatConversation.last_message_text.ilike(s), ChatConversation.id.in_(msg_subq), ChatConversation.order_id.in_(ord_subq), ChatConversation.id.in_(msg_ord_subq)))
    return conditions
@count_router.get('/conversations/count')
async def count_conversations(marketplace: Optional[str]=Query(None), marketplace_account_id: Optional[int]=Query(None), unread_only: bool=Query(False), status: Optional[str]=Query(None), search: Optional[str]=Query(None), db: AsyncSession=Depends(get_db)) -> dict[str, int]:
    conditions = conversation_conditions(marketplace=marketplace, marketplace_account_id=marketplace_account_id, unread_only=unread_only, status=status, search=search)
    stmt = select(func.count()).select_from(ChatConversation)
    if conditions:
        stmt = stmt.where(and_(*conditions))
    return {'total': int((await db.execute(stmt)).scalar_one())}