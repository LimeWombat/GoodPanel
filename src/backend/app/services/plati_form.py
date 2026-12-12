# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/plati_form.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import hashlib
import hmac
import html
import re
import time
from datetime import datetime, timezone
from typing import Any, Dict, Optional
from app.core.config import settings
from app.models.order import Order, OrderStatus
from app.services.supplier_item_types import GIFT_TYPES
FORM_PENDING_LIMIT_SECONDS = 9000
UNKNOWN_INVOICE_LIMIT_SECONDS = 1200
MANUAL_TEXT = {'ru': 'Заказ оплачен и принят. Продавец выдаст его в переписке по этому заказу: откройте чат с продавцом.', 'en': 'Your order is paid and accepted. The seller will deliver it in the chat of this order: open the chat with the seller.'}
WAITING_INPUT_TEXT = {'ru': 'Для выдачи продавцу нужны данные. Ответьте в переписке по этому заказу.', 'en': 'The seller needs some details to deliver the order. Please reply in the chat of this order.'}
STEAM_LINK_ERROR = {'ru': 'Укажите ссылку для быстрого добавления в друзья Steam вида s.team/p/... (Steam → Друзья → Добавить друга)', 'en': 'Enter your Steam quick friend invite link like s.team/p/... (Steam → Friends → Add a Friend)'}
_STEAM_LINK = re.compile('s\\.team/p/[a-z]{3,}-?[a-z]*', re.IGNORECASE)
_ANSWERED_STATUSES = (OrderStatus.COMPLETED.value, OrderStatus.DELIVERED.value)
_CHAT_STATUSES = (OrderStatus.REQUIRES_MANUAL.value, OrderStatus.FAILED.value, OrderStatus.REFUNDED.value)
_first_seen: Dict[str, float] = {}
_message_webhooks: Dict[str, Any] = {'count': 0, 'last_at': None}
def note_message_webhook() -> None:
    _message_webhooks['count'] = int(_message_webhooks.get('count') or 0) + 1
    _message_webhooks['last_at'] = time.time()
def message_webhook_stats() -> Dict[str, Any]:
    return dict(_message_webhooks)
def reset_message_webhook_stats() -> None:
    _message_webhooks['count'] = 0
    _message_webhooks['last_at'] = None
def endpoint_token(kind: str) -> str:
    secret = (settings.WEBHOOK_SHARED_SECRET or '').strip()
    if not secret:
        return ''
    else:
        return hmac.new(secret.encode('utf-8'), f'plati-{kind}'.encode('utf-8'), hashlib.sha256).hexdigest()[:32]
def token_ok(kind: str, token: Optional[str]) -> bool:
    expected = endpoint_token(kind)
    return bool(expected and token and hmac.compare_digest(token, expected))
def public_base_url() -> str:
    public = (settings.PUBLIC_URL or '').strip().rstrip('/')
    return f'{public}{settings.API_V1_STR}/webhooks/plati' if public else ''
def form_url() -> str:
    return f"{public_base_url()}/form/{endpoint_token('form')}"
def precheck_url() -> str:
    return f"{public_base_url()}/precheck/{endpoint_token('precheck')}"
def message_url() -> str:
    return f"{public_base_url()}/message/{endpoint_token('message')}"
def sign2_ok(payload: Dict[str, Any], own_key: str) -> bool:
    key = (own_key or '').strip()
    got = str(payload.get('sign2') or '').strip().lower()
    if not key or not got:
        return False
    else:
        raw = f"{payload.get('id') or ''}:{payload.get('inv') or ''}:{key}"
        return hmac.compare_digest(got, hashlib.sha256(raw.encode('utf-8')).hexdigest())
def invoice_of(payload: Dict[str, Any]) -> Optional[int]:
    raw = str(payload.get('inv') or '').strip()
    return int(raw) if raw.isdigit() else None
def _lang(value: Any) -> str:
    return 'en' if str(value or '').lower().startswith('en') else 'ru'
def goods_html(text: str) -> str:
    return html.escape(text.strip()).replace('\r\n', '\n').replace('\n', '<br>')
def note_call(invoice: int, now: Optional[float]=None) -> float:
    now = time.time() if now is None else now
    if len(_first_seen) > 5000:
        _first_seen.clear()
    return _first_seen.setdefault(str(invoice), now)
def _age_seconds(order: Order, now: float) -> float:
    created = getattr(order, 'created_at', None)
    if not isinstance(created, datetime):
        return 0.0
    else:
        if created.tzinfo is None:
            created = created.replace(tzinfo=timezone.utc)
        return now - created.timestamp()
def form_answer(*, payload: Dict[str, Any], order: Optional[Order], first_seen: float, now: Optional[float]=None) -> Dict[str, Any]:
    now = time.time() if now is None else now
    inv = invoice_of(payload)
    base = {'id': str(payload.get('id') or ''), 'inv': inv if inv is not None else payload.get('inv')}
    lang = _lang(payload.get('lang'))
    def goods(text: str) -> Dict[str, Any]:
        return {**base, 'goods': goods_html(text), 'error': ''}
    if order is None:
        return goods(MANUAL_TEXT[lang]) if now - first_seen > UNKNOWN_INVOICE_LIMIT_SECONDS else base
    else:
        status = str(order.status or '')
        delivered_text = str(order.delivery_payload_delivered or '').strip()
        if status in _ANSWERED_STATUSES or (status == OrderStatus.SUPPLIER_PROCESSING.value and delivered_text):
            return goods(delivered_text or MANUAL_TEXT[lang])
        else:
            if status == OrderStatus.WAITING_BUYER_INPUT.value:
                return goods(WAITING_INPUT_TEXT[lang])
            else:
                if status in _CHAT_STATUSES or getattr(order, 'requires_manual', False):
                    return goods(MANUAL_TEXT[lang])
                else:
                    if _age_seconds(order, now) > FORM_PENDING_LIMIT_SECONDS:
                        return goods(MANUAL_TEXT[lang])
                    else:
                        return base
def needs_processing(order: Optional[Order]) -> bool:
    return order is None or order.status in (OrderStatus.PAID.value, OrderStatus.PENDING.value)
def steam_link_ok(text: str) -> bool:
    return bool(_STEAM_LINK.search(str(text or '')))
def precheck_error(payload: Any, category_type: Optional[str]) -> str:
    if not isinstance(payload, dict) or (category_type or '') not in GIFT_TYPES:
        return ''
    else:
        product = payload.get('product')
        lang = _lang(product.get('lang') if isinstance(product, dict) else None)
        for opt in payload.get('options') or []:
            if not isinstance(opt, dict) or opt.get('type') not in ('text', 'textarea'):
                continue
            else:
                if steam_link_ok(str(opt.get('value') or '')):
                    continue
                else:
                    return STEAM_LINK_ERROR[lang]
        return ''