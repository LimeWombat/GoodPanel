# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/delivery_engine.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import logging
from sqlalchemy import func, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from app.api.websocket import ws_manager
from app.core.i18n import owner_lang, tr, use_lang
from app.models.blacklist import BlacklistUser
from app.models.order import Order, OrderStatus
from app.models.product import Product
from app.services import funnel_steps
from app.services.inventory_service import InventoryService
from app.services.marketplace_sync import MarketplaceStockSynchronizer
from app.services.telegram_notifier import TelegramNotifier
logger = logging.getLogger(__name__)
_NOT_CLAIMABLE = (OrderStatus.RESERVING.value, OrderStatus.SUPPLIER_PROCESSING.value, OrderStatus.DELIVERED.value, OrderStatus.COMPLETED.value, OrderStatus.REFUNDED.value)
class DeliveryEngine:
    @staticmethod
    async def process_order(db: AsyncSession, external_order_id: str, marketplace: str, product_id: int | None, customer_id: str | None=None, customer_name: str | None=None, total_price: float=0.0, currency: str='RUB', quantity: int=1, marketplace_account_id: int | None=None) -> tuple[Order, str | None]:
        order, payload, _ = await DeliveryEngine.process_order_claim(db, external_order_id=external_order_id, marketplace=marketplace, product_id=product_id, customer_id=customer_id, customer_name=customer_name, total_price=total_price, currency=currency, quantity=quantity, marketplace_account_id=marketplace_account_id)
        return (order, payload)
    @staticmethod
    async def process_order_claim(db: AsyncSession, external_order_id: str, marketplace: str, product_id: int | None, customer_id: str | None=None, customer_name: str | None=None, total_price: float=0.0, currency: str='RUB', quantity: int=1, marketplace_account_id: int | None=None) -> tuple[Order, str | None, bool]:
        # irreducible cflow, using cdg fallback
        # ***<module>.DeliveryEngine.process_order_claim: Failure: Compilation Error
        if customer_name or customer_id:
            user_ident = customer_name or customer_id or ''
            idents = [i.strip().lower() for i in [customer_name, customer_id] if i and i.strip()]
            bl_res = await db.execute(select(BlacklistUser).where(func.lower(BlacklistUser.user_identifier).in_(idents), BlacklistUser.marketplace.in_([marketplace, 'all'])))
            blocked_user = bl_res.scalars().first()
            if blocked_user:
                logger.warning(f'BLOCKED: Buyer \'{user_ident}\' is in the Blacklist! Refusing auto-delivery.')
                with use_lang(owner_lang()):
                    reason = tr('Покупатель в чёрном списке: {reason}', reason=blocked_user.reason or tr('без причины'))
                existing_res = await db.execute(select(Order).where(Order.external_order_id == external_order_id))
                blocked_order = existing_res.scalars().first()
                if blocked_order is not None and blocked_order.status in _NOT_CLAIMABLE:
                    return (blocked_order, blocked_order.delivery_payload_delivered, False)
                else:
                    already_flagged = blocked_order is not None and blocked_order.error_message == reason
                    if blocked_order is None:
                        blocked_order = Order(external_order_id=external_order_id, marketplace=marketplace, marketplace_account_id=marketplace_account_id, product_id=product_id, customer_id=customer_id, customer_name=customer_name, total_price=total_price, currency=currency)
                        db.add(blocked_order)
                    blocked_order.status = OrderStatus.REQUIRES_MANUAL.value
                    blocked_order.requires_manual = True
                    blocked_order.error_message = reason
                    if blocked_order.product_id is None and product_id is not None:
                            blocked_order.product_id = product_id
                    if blocked_order.marketplace_account_id is None:
                        blocked_order.marketplace_account_id = marketplace_account_id
                    await db.commit()
                                        if not already_flagged:
                                            product = await db.get(Product, product_id) if product_id else None
                                            await TelegramNotifier.notify_manual_fulfillment_required(marketplace, external_order_id, product.name if product else '—', reason)
                                            await ws_manager.broadcast('order_failed', {'order_id': blocked_order.id, 'external_order_id': external_order_id, 'reason': reason})
                                        return (blocked_order, None, False)
                existing = await db.execute(select(Order).where(Order.external_order_id == external_order_id))
                order = existing.scalars().first()
                if order and order.status in (OrderStatus.DELIVERED.value, OrderStatus.COMPLETED.value):
                    logger.info(f'Order {external_order_id} was already fulfilled.')
                    return (order, order.delivery_payload_delivered, False)
                else:
                    if order and order.status in _NOT_CLAIMABLE:
                        return (order, None, False)
                    else:
                        if not order:
                            order = Order(external_order_id=external_order_id, marketplace=marketplace, marketplace_account_id=marketplace_account_id, product_id=product_id, customer_id=customer_id, customer_name=customer_name, total_price=total_price, currency=currency, status=OrderStatus.PENDING.value)
                            db.add(order)
                            try:
                                await db.commit()
                            except IntegrityError:
                                await db.rollback()
                                existing = await db.execute(select(Order).where(Order.external_order_id == external_order_id))
                                order = existing.scalars().first()
                                if order is None:
                                    raise
                            await db.refresh(order)
                        if not product_id:
                            order.status = OrderStatus.FAILED.value
                            order.error_message = 'No matching product linked to this marketplace lot.'
                            await db.commit()
                            return (order, None, False)
                        else:
                            product = await db.get(Product, product_id)
                            if not product:
                                order.status = OrderStatus.FAILED.value
                                order.error_message = f'Product ID {product_id} not found.'
                                await db.commit()
                                return (order, None, False)
                            else:
                                product_name = product.name
                                if order.product_id is None:
                                    order.product_id = product.id
                                claim = await db.execute(update(Order).where(Order.id == order.id, Order.status.notin_(_NOT_CLAIMABLE), Order.delivered_item_id.is_(None), or_(Order.delivery_payload_delivered.is_(None), Order.delivery_payload_delivered == '')).values(status=OrderStatus.RESERVING.value))
                                await db.commit()
                                if claim.rowcount == 0:
                                    await db.refresh(order)
                                    logger.warning(f'Order {external_order_id} is already being fulfilled or was fulfilled (status={order.status}). Skipping stock issue.')
                                    if order.status in (OrderStatus.DELIVERED.value, OrderStatus.COMPLETED.value):
                                        return (order, order.delivery_payload_delivered, False)
                                    else:
                                        return (order, None, False)
                                else:
                                    await db.refresh(order)
                                    items, plain_data = await InventoryService.reserve_and_consume_items(db, product_id, count=quantity, commit=False)
                                    if not items or not plain_data:
                                        await db.refresh(order)
                                        order.status = OrderStatus.REQUIRES_MANUAL.value
                                        order.requires_manual = True
                                        with use_lang(owner_lang()):
                                            order.error_message = tr('Склад «{product_name}» пуст: нужно {quantity} шт. Пополните склад и выдайте заказ вручную.', product_name=product_name, quantity=quantity)
                                        await db.commit()
                                        await TelegramNotifier.notify_out_of_stock(marketplace, external_order_id, product_name)
                                        await ws_manager.broadcast('order_failed', {'order_id': order.id, 'external_order_id': external_order_id, 'reason': 'Out of stock', 'product_name': product_name})
                                        return (order, None, False)
                                    else:
                                        with use_lang(owner_lang()):
                                            default_template = tr('Спасибо за покупку!\nВаш ключ:\n{data}')
                                        template = product.delivery_template or default_template
                                        formatted_payload = template.replace('{data}', plain_data).replace('{name}', product.name)
                                        order.delivered_item_id = items[0].id
                                        order.delivery_payload_delivered = formatted_payload
                                        order.status = OrderStatus.DELIVERED.value
                                        await db.commit()
                                        funnel_steps.report('first_delivery')
                                        logger.info(f'Order {external_order_id} ({marketplace}) DELIVERED successfully: {quantity} items.')
                                        await TelegramNotifier.notify_new_order(marketplace, external_order_id, product_name, total_price, currency, customer_name or 'Guest', delivered=True)
                                        await ws_manager.broadcast('order_delivered', {'order_id': order.id, 'external_order_id': external_order_id, 'marketplace': marketplace, 'product_name': product_name, 'price': total_price, 'currency': currency, 'customer': customer_name or 'Guest'})
                                        try:
                                            await MarketplaceStockSynchronizer.sync_product_stock_across_all_marketplaces(db, product_id)
                                        except Exception as e:
                                            logger.error(f'Error during stock sync: {e}', exc_info=True)
                                        try:
                                            from app.services.stock_visibility import sync_product
                                            await sync_product(db, product_id)
                                        except Exception as e:
                                            logger.error(f'Error during stock visibility sync: {e}', exc_info=True)
                                        return (order, formatted_payload, True)
                        except IntegrityError:
                            await db.rollback()
                            existing_res = await db.execute(select(Order).where(Order.external_order_id == external_order_id))
                            blocked_order = existing_res.scalars().first()
                            if blocked_order is None:
                                raise
                            if blocked_order.status in _NOT_CLAIMABLE:
                                return (blocked_order, blocked_order.delivery_payload_delivered, False)
                                already_flagged = blocked_order.error_message == reason
                                blocked_order.status = OrderStatus.REQUIRES_MANUAL.value
                                blocked_order.requires_manual = True
                                blocked_order.error_message = reason
                                if blocked_order.product_id is None and product_id is not None:
                                        blocked_order.product_id = product_id
                                if blocked_order.marketplace_account_id is None:
                                    blocked_order.marketplace_account_id = marketplace_account_id
                                await db.commit()