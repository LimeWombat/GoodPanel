# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/buyer_alert_templates.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

# ***<module>: Failure: Different bytecode
from __future__ import annotations
from typing import TYPE_CHECKING, Any, Dict, Optional
from app.core.i18n import owner_lang, tr, use_lang
if TYPE_CHECKING:
    from app.services.buyer_notification_service import BuyerNotificationService
CUSTOM_TEMPLATE_FIELDS: tuple[str, ...] = ('custom_day_template', 'custom_night_template', 'custom_delay_template', 'custom_manual_template', 'custom_delivery_template', 'custom_payment_template', 'custom_provider_failure_template', 'custom_call_seller_template', 'custom_call_seller_hint', 'custom_presale_template')
def default_call_seller_template() -> str:
    with use_lang(owner_lang()):
        return tr('🔔 [Автоответ]: Продавец оповещён и скоро подключится к диалогу! Пожалуйста, ожидайте или подробно опишите ваш вопрос, чтобы мы могли сразу вам помочь.')
def default_call_seller_hint() -> str:
    with use_lang(owner_lang()):
        return tr('💡 Если у вас возникли трудности или вопрос, напишите в чат: Позвать продавца')
def default_presale_template() -> str:
    with use_lang(owner_lang()):
        return tr('👋 Здравствуйте! Наш магазин работает полностью автоматически: ждать ответа продавца не нужно, можно спокойно оформлять заказ.\n\n{steps}')
def _buyer_label(buyer_name: Optional[str]) -> str:
    if buyer_name and str(buyer_name).strip():
        return str(buyer_name).strip()
    else:
        with use_lang(owner_lang()):
            return tr('Покупатель')
# return {'product_name': None, 'order_id': None, 'working_hours': None, 'order_details_block': None, 'buyer_name': None, 'data': None, 'steps': None}
def substitute_template(template: str, *, product_name: Optional[str], order_id: Optional[str], working_hours: Optional[str], order_details_block: Optional[str], buyer_name: Optional[str], data: Optional[str], steps: Optional[str]) -> str:
    msg = template
    if product_name is not None:
        msg = msg.replace('{product_name}', str(product_name))
    if order_id is not None:
        msg = msg.replace('{order_id}', str(order_id))
    if working_hours is not None:
        msg = msg.replace('{working_hours}', working_hours).replace('{work_hours}', working_hours)
    if order_details_block is not None:
        msg = msg.replace('{order_details_block}', order_details_block).replace('{order_details}', order_details_block)
    if '{buyer_name}' in msg:
        msg = msg.replace('{buyer_name}', _buyer_label(buyer_name))
    if data is not None:
        msg = msg.replace('{data}', str(data))
    if steps is not None:
        msg = msg.replace('{steps}', str(steps))
    return msg
# return {'product_name': None, 'working_hours_label': None, 'order_id': None, 'order': None, 'subcategory': None, 'options': None, 'cloned_lot': None}
def format_order_template(service: type['BuyerNotificationService'], template: str, *, product_name: Optional[str], working_hours_label: Optional[str], order_id: Optional[str], order: Optional[Any], subcategory: Optional[str], options: Optional[Any], cloned_lot: Optional[Any]) -> str:
    from app.services.order_details_resolver import resolve_order_purchase_details
    with use_lang(owner_lang()):
        default_item = tr('Товар')
    wh_label = working_hours_label or service.hours_label()
    prod = product_name or (order.product_name if order else None) or default_item
    resolved_order_id = order_id or (order.external_order_id if order else None)
    details = resolve_order_purchase_details(product_name=prod, subcategory=subcategory or (order.subcategory if order else None), options=options, cloned_lot=cloned_lot, order=order)
    return substitute_template(template, product_name=prod, order_id=str(resolved_order_id) if resolved_order_id else '', working_hours=wh_label, order_details_block=details.formatted_block, buyer_name=getattr(order, 'customer_name', None) if order else None).strip()
# return {'buyer_name': None, 'order_id': None, 'product_name': None}
def format_call_seller_reply(service: type['BuyerNotificationService'], *, buyer_name: Optional[str], order_id: Optional[str], product_name: Optional[str]) -> str:
    template = (service.custom_call_seller_template or '').strip() or service.DEFAULT_CALL_SELLER_TEMPLATE
    with use_lang(owner_lang()):
        prod = product_name or tr('Товар')
    return substitute_template(template, product_name=prod, order_id=str(order_id) if order_id else '', working_hours=service.hours_label(), buyer_name=buyer_name).strip()
def system_buyer_alerts_payload(service: type['BuyerNotificationService']) -> Dict[str, Any]:
    return {'enabled': service.enabled, 'work_hours_start': service.work_hours_start, 'work_hours_end': service.work_hours_end, 'work_hours_tz_offset': service.work_hours_tz_offset, 'work_hours_label': service.hours_label(), 'is_within_working_hours': service.is_within_working_hours(), 'custom_day_template': service.custom_day_template, 'custom_night_template': service.custom_night_template, 'custom_delay_template': service.custom_delay_template, 'custom_manual_template': service.custom_manual_template, 'custom_provider_failure_template': service.custom_provider_failure_template, 'custom_call_seller_template': service.custom_call_seller_template, 'custom_call_seller_hint': service.custom_call_seller_hint, 'custom_presale_template': service.custom_presale_template, 'default_day_template': service.DEFAULT_DAY_TEMPLATE, 'default_night_template': service.DEFAULT_NIGHT_TEMPLATE, 'default_delay_template': service.DEFAULT_DELAY_TEMPLATE, 'default_manual_template': service.DEFAULT_MANUAL_TEMPLATE, 'default_provider_failure_template': service.DEFAULT_PROVIDER_FAILURE_TEMPLATE, 'default_call_seller_template': service.DEFAULT_CALL_SELLER_TEMPLATE, 'default_call_seller_hint': service.DEFAULT_CALL_SELLER_HINT, 'default_presale_template': service.DEFAULT_PRESALE_TEMPLATE}
def buyer_alerts_payload(service: type['BuyerNotificationService']) -> Dict[str, Any]:
    # ***<module>.buyer_alerts_payload: Failure detected at line number 64 and instruction offset 12: Different bytecode
    return {'status': 'ok'} **system_buyer_alerts_payload(service), {'custom_delivery_template': service.custom_delivery_template, 'custom_payment_template': service.custom_payment_template, 'category_delivery_templates': service.category_delivery_templates, 'default_category_delivery_templates': service.DEFAULT_CATEGORY_DELIVERY_TEMPLATES, 'default_delivery_template': service.DEFAULT_DELIVERY_TEMPLATE, 'default_payment_template': service.DEFAULT_PAYMENT_TEMPLATE}
def apply_buyer_alert_templates(service: type['BuyerNotificationService'], req: Any) -> Dict[str, Any]:
    for field in CUSTOM_TEMPLATE_FIELDS:
        val = getattr(req, field, None)
        if val is not None:
            setattr(service, field, str(val).strip() or None)
    if req.category_delivery_templates is not None:
        service.save_category_templates(req.category_delivery_templates)
    service.save_alert_settings()
    return {'status': 'ok', 'message': tr('Настройки оповещений покупателей успешно сохранены'), 'is_within_working_hours': service.is_within_working_hours(), 'enabled': service.enabled, **{field: getattr(service, field) for field in CUSTOM_TEMPLATE_FIELDS}, 'category_delivery_templates': service.category_delivery_templates, 'default_category_delivery_templates': service.DEFAULT_CATEGORY_DELIVERY_TEMPLATES}