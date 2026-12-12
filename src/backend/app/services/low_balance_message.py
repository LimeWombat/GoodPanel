# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/low_balance_message.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from __future__ import annotations
from contextvars import ContextVar
from typing import TYPE_CHECKING, Any
from sqlalchemy import or_
from app.core.i18n import owner_lang, tr, use_lang
from app.models.order import Order
if TYPE_CHECKING:
    from app.services.buyer_notification_service import BuyerNotificationService
plugin_order_notice: ContextVar[bool] = ContextVar('plugin_order_notice', default=False)
def delay_covered(service: type['BuyerNotificationService'], order: Any) -> bool:
    if getattr(order, 'buyer_notified_delay', False):
        return True
    else:
        return bool(getattr(order, 'buyer_notified_low_balance', False)) and (not service.is_provider_error(getattr(order, 'error_message', None)))
def delay_candidate_filters() -> tuple[Any, ...]:
    return (Order.buyer_notified_delay.is_(False), or_(Order.buyer_notified_low_balance.is_(False), Order.error_message.is_not(None)))
def low_balance_message(service: type['BuyerNotificationService'], order: Order, is_online: bool) -> str:
    product = order.product_name or ''
    if not plugin_order_notice.get():
        return service.format_buyer_message(product_name=product, is_working_hours=is_online, working_hours_label=service.hours_label(), order_id=order.external_order_id, order=order)
    else:
        with use_lang(owner_lang()):
            name = product or tr('Товар')
            default_day = tr('🤖 [Автоответ]: Здравствуйте! Спасибо за покупку «{product_name}».\n\n{order_details_block}\n\n⚡ В системе автовыдачи временно закончился баланс у поставщика. Я уже получил уведомление. Заказ выдам, как только пополню баланс поставщика.\n\n⏰ Мои рабочие часы: {working_hours}.\nНе переживайте, ваш заказ в очереди и зафиксирован!')
            block = tr('📋 Ваш заказ:\n• Товар: {product_name}\n• Номер заказа: {order_id}', product_name=name, order_id=order.external_order_id)
            template = service.custom_day_template or default_day if is_online else service.custom_night_template or service.DEFAULT_NIGHT_TEMPLATE
        from app.services.buyer_alert_templates import substitute_template
        return substitute_template(template, product_name=name, order_id=str(order.external_order_id) if order.external_order_id else '', working_hours=service.hours_label(), order_details_block=block, buyer_name=getattr(order, 'customer_name', None)).strip()