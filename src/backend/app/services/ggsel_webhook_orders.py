# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/ggsel_webhook_orders.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from __future__ import annotations
from typing import Any, Optional
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from app.models.marketplace_account import MarketplaceAccount
from app.models.order import Order
from app.services.chat_sync_service import ChatSyncService
from app.services.ggsel_chat_poll_fallback import clean_invoice
def ggsel_inv(raw_inv: Any) -> str:
    return clean_invoice(str(raw_inv).replace('ds-', ''))
async def find_ggsel_order(db: AsyncSession, clean_inv: str) -> Optional[Order]:
    return (await db.execute(select(Order).where(Order.marketplace == 'ggsel', or_(Order.external_order_id.in_([clean_inv, f'#{clean_inv}']), func.lower(Order.external_order_id) == f'gg-{clean_inv}'.lower())).limit(1))).scalars().first()
async def order_account(db: AsyncSession, order: Order) -> Optional[MarketplaceAccount]:
    account_stmt = select(MarketplaceAccount).where(MarketplaceAccount.marketplace == 'ggsel', MarketplaceAccount.is_active == True)
    if order.marketplace_account_id:
        account_stmt = account_stmt.where(MarketplaceAccount.id == order.marketplace_account_id)
    return (await db.execute(account_stmt.limit(1))).scalars().first()
async def note_ggsel_webhook_for_order(db: AsyncSession, clean_inv: str) -> None:
    order = await find_ggsel_order(db, clean_inv)
    account = await order_account(db, order) if order else None
    if account:
        ChatSyncService.note_ggsel_webhook(account.id)