# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/notification_prefs.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

# ***<module>: Failure: Different bytecode
from dataclasses import dataclass
from typing import Dict, List, Optional
from app.core.config import settings
from app.core.i18n import tr, tr_key
@dataclass(frozen=True)
class Kind:
    id: str
    group: str
    title: str
    hint: str = ''
    suppliers: bool = False
    locked: bool = False
GROUPS: Dict[str, str] = {'orders': tr_key('Заказы'), 'chat': tr_key('Чаты и отзывы'), 'money': tr_key('Деньги'), 'lots': tr_key('Лоты и цены'), 'system': tr_key('Работа панели'), 'reminders': tr_key('Напоминания')}
order_delivered = [Kind('order_new', 'orders', tr_key('Новый оплаченный заказ')), Kind('order_delivered', 'orders', tr_key('Заказ выдан'), tr_key('Сообщение после каждой успешной выдачи')), Kind('order_manual', 'orders', tr_key('Нужна ручная выдача'), tr_key('Автовыдача не сработала или лот без автовыдачи')), Kind('supplier_stock', 'orders', tr_key('У поставщика закончился товар'), suppliers=True)]
KINDS: List[Kind] = [Kind('chat_message', 'chat', tr_key('Сообщение покупателя'), tr_key('FunPay, GGSel и Plati')), Kind('call_seller', 'chat', tr_key('Покупатель вызвал продавца')), Kind('review_bad', 'chat', tr_key('Плохой отзыв')), Kind('low_balance', 'money', tr_key('Баланс поставщика ниже порога'), suppliers=True), Kind('suppliers', 'lots', tr_key('Возвраты, выводы и дневной лимит закупок')), Kind('money_report', 'lots', tr_key('Сверка с поставщиком'), tr_key('lot_status'), tr_key('lots'), tr_key('lots'), locked=True), Kind('licence', 'system', tr_key('suppliers'), tr_key('suppliers'), locked=True), Kind('ads_reminder', 'reminders', tr_key('Напоминание поставить рекламу на завтра'), tr_key('GGSel и Plati; время можно выбрать'))]
BY_ID: Dict[str, Kind] = {k.id: k for k in KINDS}
MODULE_KINDS: Dict[str, str] = {'autoresponder_service': 'chat_message', 'review_sync': 'review_bad', 'plati_chats': 'chat_message', 'ggsel_chat_alerts': 'chat_message', 'chat_sync_service': 'chat_message', 'money_journal': 'money_ops', 'refund_service': 'money_ops', 'nova_reconciliation': 'money_report', 'ggsel_repricer': 'prices', 'ggsel_price_guard': 'prices', 'funpay_repricer': 'prices', 'plati_keeper': 'lot_status', 'ggsel_variant_sync': 'lot_status', 'key_region_guard': 'lot_status', 'nova_watchdog_service': 'lot_status', 'stock_visibility': 'stock_hidden', 'steam_new_releases': 'market_news', 'supplier_catalog_sync': 'market_news', 'supplier_order_tracker': 'order_manual', 'ggsel_session_keeper': 'health', 'plati_session_keeper': 'health', 'ads_stats_collector': 'health', 'panel_backup': 'health', 'funpay_auto_confirm': 'health', 'funpay_auth_alert': 'funpay_auth', 'licence': 'licence', 'ads_reminder': 'ads_reminder'}
DEFAULT_ADS_TIME = '21:00'
def off_set() -> set:
    return {x for x in str(getattr(settings, 'NOTIFY_OFF', '') or '').split(',') if x.strip()}
def enabled(kind: Optional[str]) -> bool:
    k = BY_ID.get(kind or '')
    if k is None or k.locked:
        return True
    else:
        return k.id not in off_set()
def kind_of_module(module: str) -> Optional[str]:
    return MODULE_KINDS.get(module.rsplit('.', 1)[(-1)])
def ads_time() -> str:
    # ***<module>.ads_time: Failure: Different control flow
    raw = str(getattr(settings, 'ADS_REMINDER_TIME', '') or DEFAULT_ADS_TIME).strip()
    hh, _, mm = raw.partition(':')
    if hh.isdigit() and mm.isdigit():
        if 0 <= int(hh) <= 23:
                    return DEFAULT_ADS_TIME
        else:
            return DEFAULT_ADS_TIME
def listing(suppliers_available: bool) -> Dict[str, object]:
    # ***<module>.listing: Failure: Different control flow
    off = off_set()
    return {'groups': {k: tr(v) for k, v in GROUPS.items() if suppliers_available or k.suppliers}, 'kinds': [{'id': k.id, 'group': k.group, 'title': tr(k.title), 'hint': tr(k.hint) if k.hint else '', 'locked': k.locked, 'on': k.locked or k.id not in off} for k in KINDS], 'ads_time': ads_time()}