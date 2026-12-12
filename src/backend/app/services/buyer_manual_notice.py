# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/buyer_manual_notice.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import logging
from typing import TYPE_CHECKING, Any, List, Optional
from sqlalchemy.ext.asyncio import AsyncSession
from app.constants import manual_delivery_buyer_template
from app.core.log_context import log_context
from app.models.order import Order
if TYPE_CHECKING:
    from app.services.buyer_notification_service import BuyerNotificationService
logger = logging.getLogger(__name__)
def format_manual_delivery_message(service: type['BuyerNotificationService'], product_name: Optional[str]=None, working_hours_label: Optional[str]=None, order_id: Optional[str]=None, order: Optional[Order]=None, subcategory: Optional[str]=None, options: Optional[List[Any]]=None, cloned_lot: Optional[Any]=None, custom_template: Optional[str]=None) -> str:
    from app.services.buyer_alert_templates import format_order_template
    template = (custom_template or '').strip() or (service.custom_manual_template or '').strip() or manual_delivery_buyer_template()
    return format_order_template(service, template, product_name=product_name, working_hours_label=working_hours_label, order_id=order_id, order=order, subcategory=subcategory, options=options, cloned_lot=cloned_lot)
async def send_manual_notice(service: type['BuyerNotificationService'], db: AsyncSession, order: Order, bought_not_delivered: bool=False) -> bool:
    # irreducible cflow, using cdg fallback
    # ***<module>.send_manual_notice: Failure: Compilation Error
    from app.services.marketplace_delivery import MarketplaceDelivery
    key = f'manual-notice:{order.external_order_id}'
    lock = await MarketplaceDelivery._get_order_lock(key, purchase=False)
        async with lock:
            with log_context(order_id=order.external_order_id, marketplace=getattr(order, 'marketplace', None)):
                if isinstance(order, Order):
                    await db.refresh(order, ['buyer_notified_low_balance', 'status', 'delivery_payload_delivered'])
                return await _send_manual_notice(service, db, order, bought_not_delivered)
                            await MarketplaceDelivery._release_order_lock(key, purchase=False)
async def _send_manual_notice(service: type['BuyerNotificationService'], db: AsyncSession, order: Order, bought_not_delivered: bool) -> bool:
    # irreducible cflow, using cdg fallback
    # ***<module>._send_manual_notice: Failure: Compilation Error
    if not await service._auto_response_allowed(db, order):
        return False
    else:
        if not service.enabled or getattr(order, 'buyer_notified_low_balance', False):
            return False
        else:
            if order.delivery_payload_delivered and (not bought_not_delivered) or str(order.status).lower() in ['completed', 'delivered', 'closed', 'cancelled', 'refunded']:
                return False
        from app.services import marketplace_delivery
        message = format_manual_delivery_message(service, product_name=order.product_name, order_id=order.external_order_id, order=order)
        delivered = await marketplace_delivery.engine()._deliver_to_marketplace(db, order, message)
        if delivered:
            order.buyer_notified_low_balance = True
            await db.commit()
            logger.info(f'[BuyerNotificationService] Sent manual delivery notice to buyer for order #{order.external_order_id}')
                return True
            return False
            except Exception as e:
                    logger.error(f'[BuyerNotificationService] Error sending manual delivery notice: {e}', exc_info=True)
                        return False