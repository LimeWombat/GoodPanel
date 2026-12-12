# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/pre_panel_orders.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from datetime import datetime, timezone
from typing import Any, Optional
from app.core.i18n import tr, tr_key
from app.models.marketplace_account import MarketplaceAccount
from app.models.order import Order, OrderStatus
PRE_PANEL_CHECK_SECONDS = 86400
PRE_PANEL_HISTORY_NOTE = tr_key('Продажа до подключения панели — выдачу панель не проверяла')
PRE_PANEL_CHECK_NOTE = tr_key('Оплачен до подключения панели — проверьте на площадке, выдан ли заказ')
def _utc(value: Any) -> Optional[datetime]:
    if isinstance(value, str):
        from app.services.order_sync_watcher import parse_order_date
        value = parse_order_date(value)
    if not isinstance(value, datetime):
        return
    else:
        if value.tzinfo:
            return value
        else:
            return value.replace(tzinfo=timezone.utc)
def mark_pre_panel_order(order: Order, account: MarketplaceAccount, paid_at: Any) -> bool:
    connected, paid = (_utc(getattr(account, 'created_at', None)), _utc(paid_at))
    if connected is None or paid is None or paid >= connected:
        return False
    else:
        order.buyer_notified_delay = True
        order.buyer_notified_low_balance = True
        if str(order.status or '').lower() in ['paid', 'paid_waiting_delivery', 'pending']:
            if (datetime.now(timezone.utc) - paid).total_seconds() > PRE_PANEL_CHECK_SECONDS:
                order.status = OrderStatus.COMPLETED.value
                order.error_message = tr(PRE_PANEL_HISTORY_NOTE)
                return True
            else:
                order.status = OrderStatus.REQUIRES_MANUAL.value
                order.requires_manual = True
                order.error_message = tr(PRE_PANEL_CHECK_NOTE)
        return True