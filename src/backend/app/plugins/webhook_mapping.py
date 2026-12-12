# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/plugins/webhook_mapping.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from __future__ import annotations
import socket
from typing import Any, Dict
import httpx
from app.core.i18n import tr
from app.plugins.seller import Outcome, PluginResult
SUPPLIER_PREFIX = 'whk:'
class UnsafeWebhookHost(ValueError):
    pass
class UnresolvableWebhookHost(UnsafeWebhookHost):
    pass
class WebhookRedirect(ValueError):
    pass
def _prefixed(raw_id: Any, fallback_order_id: int) -> str:
    sid = str(raw_id or fallback_order_id).strip()
    if sid.startswith(SUPPLIER_PREFIX):
        return sid
    else:
        return f'{SUPPLIER_PREFIX}{sid}'
_REFUSAL_STATUSES = frozenset({'failed', 'refused', 'declined', 'cancelled', 'canceled', 'rejected', 'error'})
def _is_refusal(data: Dict[str, Any]) -> bool:
    return str(data.get('status') or '').strip().lower() in _REFUSAL_STATUSES
def _may_have_taken(e: Exception) -> bool:
    if isinstance(e, (UnsafeWebhookHost, socket.gaierror)):
        return False
    else:
        if isinstance(e, httpx.HTTPStatusError):
            return e.response.status_code >= 500
        else:
            return True
def _map_response(data: Dict[str, Any], order_id: int, prompt_buyer: str='') -> PluginResult:
    status = str(data.get('status') or '').strip().lower()
    sid = _prefixed(data.get('supplier_order_id') or data.get('order_id'), order_id)
    cost_raw = data.get('cost_rub')
    cost_rub = float(cost_raw) if isinstance(cost_raw, (int, float)) else None
    if status == 'delivered':
        msg = str(data.get('message') or data.get('delivery_text') or tr('Заказ выполнен поставщиком')).strip()
        return PluginResult(Outcome.DELIVERED, message=msg, supplier_order_id=sid, cost_rub=cost_rub)
    else:
        if status == 'waiting_buyer':
            msg = str(data.get('message') or prompt_buyer or tr('Уточните данные для выполнения заказа')).strip()
            return PluginResult(Outcome.WAITING_BUYER, message=msg, supplier_order_id=sid)
        else:
            if status in ['processing', 'pending', 'in_progress']:
                return PluginResult(Outcome.PROCESSING, supplier_order_id=sid, cost_rub=cost_rub)
            else:
                reason = str(data.get('reason') or data.get('error') or tr('Поставщик вернул статус «{status}»', status=status or '?')).strip()
                if status in _REFUSAL_STATUSES:
                    return PluginResult(Outcome.MANUAL, reason=reason)
                else:
                    return PluginResult(Outcome.MANUAL, reason=reason, supplier_order_id=sid, uncertain=True)