# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/onboarding_checklist.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from typing import Any, Dict, List
from sqlalchemy import exists, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.config import settings
from app.models.cloned_lot import ClonedLot
from app.models.inventory_item import InventoryItem, ItemStatus
from app.models.marketplace_account import MarketplaceAccount
from app.models.order import Order, OrderStatus
from app.models.product import Product
from app.services import onboarding, supplier_modules
from app.services.telegram_notifier import TelegramNotifier
async def _has_auto_delivery_lot(db: AsyncSession, suppliers_on: bool) -> bool:
    has_stock = exists(select(InventoryItem.id).where(InventoryItem.product_id == Product.id, InventoryItem.status.in_((ItemStatus.AVAILABLE.value, ItemStatus.RESERVED.value, ItemStatus.SOLD.value))))
    linked_market = or_(func.coalesce(Product.funpay_lot_id, '') != '', func.coalesce(Product.digiseller_id, '') != '', func.coalesce(Product.ggsel_offer_id, '') != '')
    own_id = (await db.execute(select(Product.id).where(Product.is_active.is_(True), Product.auto_delivery.is_(True), linked_market, or_(Product.delivery_source != 'stock', has_stock)).limit(1))).scalar_one_or_none()
    if own_id is not None:
        return True
    else:
        if not suppliers_on:
            return False
        else:
            sup_id = (await db.execute(select(ClonedLot.id).where(ClonedLot.status.in_(('published', 'active'))).limit(1))).scalar_one_or_none()
            return sup_id is not None
async def _has_auto_sale(db: AsyncSession) -> bool:
    order_id = (await db.execute(select(Order.id).where(Order.status.in_((OrderStatus.DELIVERED.value, OrderStatus.COMPLETED.value)), Order.delivered_by_hand.is_(False), or_(Order.delivered_item_id.is_not(None), func.coalesce(Order.delivery_payload_delivered, '') != '', func.coalesce(Order.supplier_order_id, '') != '')).limit(1))).scalar_one_or_none()
    return order_id is not None
def _has_automation(accounts: List[MarketplaceAccount]) -> bool:
    for acc in accounts:
        if acc.marketplace == 'funpay':
            if bool(acc.auto_raise_lots) or bool(acc.auto_response_enabled):
                return True
        else:
            if bool(acc.auto_response_enabled):
                return True
    return False
async def checklist(db: AsyncSession) -> Dict[str, Any]:
    hidden_for_owner = not settings.LICENCE_REQUIRED
    suppliers_on = supplier_modules.available()
    state = onboarding._read()
    dismissed = bool(state.get('checklist_dismissed_at'))
    manual_sales = bool(state.get('manual_sales_at'))
    accounts = list((await db.execute(select(MarketplaceAccount).where(MarketplaceAccount.marketplace.in_(onboarding.MARKETPLACES), MarketplaceAccount.is_active.is_(True), MarketplaceAccount.deleted_at.is_(None)))).scalars().all())
    token, chat_id = TelegramNotifier.get_credentials()
    step1 = len(accounts) > 0
    step2 = await _has_auto_delivery_lot(db, suppliers_on)
    step3 = bool((token or '').strip() and (chat_id or '').strip())
    step4 = manual_sales or await _has_auto_sale(db)
    step5 = _has_automation(accounts)
    steps = [{'id': 'connect_marketplace', 'step': 1, 'done': step1}, {'id': 'auto_delivery_lot', 'step': 2, 'done': step2}, {'id': 'bind_telegram', 'step': 3, 'done': step3}, {'id': 'first_auto_sale', 'step': 4, 'done': step4}, {'id': 'auto_raise_or_reply', 'step': 5, 'done': step5}]
    if hidden_for_owner or dismissed:
        next_step = 0
    else:
        next_step = next((s['step'] for s in steps if not s['done']), 0)
    return {'hidden_for_owner': hidden_for_owner, 'dismissed': dismissed, 'suppliers_available': suppliers_on, 'onboarding_step': next_step, 'manual_sales': manual_sales, 'steps': steps}
async def first_incomplete_step(db: AsyncSession) -> int:
    data = await checklist(db)
    return int(data['onboarding_step'])