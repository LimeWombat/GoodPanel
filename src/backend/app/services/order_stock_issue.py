# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/order_stock_issue.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import logging
from typing import Any, Dict, Optional
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.crypto import decrypt_secret
from app.core.i18n import tr
from app.models.marketplace_account import MarketplaceAccount
from app.models.order import Order, OrderStatus
from app.models.product import Product
from app.services.inventory_service import InventoryService
from app.services.stock_links import StockLinkError, funpay_stock_product
logger = logging.getLogger(__name__)
DONE_STATUSES = (OrderStatus.COMPLETED.value, OrderStatus.DELIVERED.value, OrderStatus.REFUNDED.value)
def block_reason(order: Order) -> Optional[str]:
    if order.status in DONE_STATUSES or order.delivery_payload_delivered:
        return tr('Заказ уже выполнен — используйте «Перевыдать товар»')
    else:
        if order.status == OrderStatus.RESERVING.value:
            return tr('Заказ сейчас обрабатывается — повторите позже')
        else:
            if order.status == OrderStatus.SUPPLIER_PROCESSING.value or order.supplier_payload_encrypted:
                return tr('По заказу идёт закупка у поставщика — со склада его выдавать нельзя')
async def _offer_product(db: AsyncSession, order: Order) -> Optional[Product]:
    column = {'ggsel': Product.ggsel_offer_id, 'digiseller': Product.digiseller_id}.get(order.marketplace)
    offer = str(order.external_product_id or '').strip()
    if column is None or not offer:
        return None
    else:
        return (await db.execute(select(Product).where(column == offer))).scalars().first()
async def _funpay_has_links(db: AsyncSession, account_id: Optional[int]) -> bool:
    stmt = select(Product.id).where(Product.funpay_title.is_not(None), Product.is_active.is_not(False))
    if account_id is not None:
        stmt = stmt.where(Product.funpay_account_id == account_id)
    return (await db.execute(stmt.limit(1))).first() is not None
async def quote(db: AsyncSession, order: Order) -> Dict[str, Any]:
    account = await db.get(MarketplaceAccount, order.marketplace_account_id) if order.marketplace_account_id else None
    out = {'can_issue': False, 'reason': block_reason(order), 'product_name': None, 'in_stock': None, 'auto_delivery_enabled': None if account is None else account.auto_delivery_enabled is not False}
    if out['reason']:
        return out
    else:
        if order.marketplace == 'funpay':
            out['can_issue'] = await _funpay_has_links(db, order.marketplace_account_id)
            return out
        else:
            product = await _offer_product(db, order)
            if product is not None:
                out['can_issue'] = True
                out['product_name'] = product.name
                out['in_stock'] = await InventoryService.get_available_count(db, product.id)
            return out
async def issue(db: AsyncSession, order: Order, proxy_url: Optional[str]=None) -> str:
    # irreducible cflow, using cdg fallback
    # ***<module>.issue: Failure: Compilation Error
    from app.services.order_sync_watcher import OrderSyncWatcher
    reason = block_reason(order)
    if reason:
        raise StockLinkError(reason)
    quantity = 1
    if order.marketplace == 'funpay':
        from app.connectors.funpay import FunPayConnector
        account = await db.get(MarketplaceAccount, order.marketplace_account_id) if order.marketplace_account_id else None
        golden_key = decrypt_secret(account.credentials_encrypted) if account and account.credentials_encrypted else None
        if not golden_key:
            raise StockLinkError(tr('Нет ключа аккаунта FunPay для чтения заказа'))
        else:
            async with FunPayConnector(golden_key=golden_key, proxy=proxy_url) as connector:
                pass
            details = await connector.fetch_order_details(order.external_order_id) or {}
                    product = await funpay_stock_product(db, account.id if account else None, details)
                    quantity = int(details.get('quantity') or 1)
        product = await _offer_product(db, order)
            if product is None:
                raise StockLinkError(tr('Лот этого заказа не привязан к товару склада — выдайте вручную или привяжите лот на странице «Лоты»'))
            else:
                from app.services.delivery_engine import DeliveryEngine
                order_res, payload, claimed_now = await DeliveryEngine.process_order_claim(db, external_order_id=order.external_order_id, marketplace=order.marketplace, product_id=product.id, customer_name=order.customer_name, total_price=order.total_price, currency='RUB', quantity=quantity, marketplace_account_id=order.marketplace_account_id)
                if order_res.status not in (OrderStatus.DELIVERED.value, OrderStatus.COMPLETED.value) or not payload:
                    await db.refresh(order)
                    raise StockLinkError(order.error_message or tr('Со склада выдать не удалось'))
                else:
                    if not claimed_now:
                        raise StockLinkError(tr('Заказ уже выдан или сейчас выдаётся параллельно'))
                    else:
                        order_res.delivered_by_hand = True
                        await db.commit()
                        if not await OrderSyncWatcher._send_stock_key_to_buyer(db, order_res, payload):
                            raise StockLinkError(order_res.error_message or tr('Ключ списан со склада, но не ушёл покупателю — он в заказе'))
                        else:
                            return payload