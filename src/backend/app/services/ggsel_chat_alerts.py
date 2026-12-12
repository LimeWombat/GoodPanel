# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/ggsel_chat_alerts.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import logging
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Iterator, List, Optional, Tuple
from app.core.background import spawn
from app.core.i18n import tr
logger = logging.getLogger(__name__)
ALERT_MAX_AGE = timedelta(hours=24)
_MAX_ALERTED = 5000
_alerted: Dict[str, None] = {}
_current_alert_out: ContextVar[Optional[List[Tuple[str, str]]]] = ContextVar('ggsel_alert_out', default=None)
def reset() -> None:
    _alerted.clear()
def _ensure_utc(dt: Optional[datetime]) -> Optional[datetime]:
    if dt is None:
        return
    else:
        if dt.tzinfo is None:
            return dt.replace(tzinfo=timezone.utc)
        else:
            return dt.astimezone(timezone.utc)
def collect_alert(out: List[Tuple[str, str]], ext_msg_id: Optional[str], text: str, inv_id_str: str, is_new: bool, is_buyer: bool, is_read: bool, created_at: Optional[datetime], connected_at: Optional[datetime]) -> None:
    if not is_new or not is_buyer or is_read or (not text):
        return None
    else:
        msg_utc = _ensure_utc(created_at)
        conn_utc = _ensure_utc(connected_at)
        if msg_utc is not None and conn_utc is not None and (msg_utc < conn_utc):
            return
        else:
            if msg_utc is not None and datetime.now(timezone.utc) - msg_utc >= ALERT_MAX_AGE:
                return
            else:
                key = ext_msg_id or f'gg_wh:{inv_id_str}:{text[:120]}'
                out.append((key, text))
@contextmanager
def capture_alerts() -> Iterator[List[Tuple[str, str]]]:
    alerts = []
    token = _current_alert_out.set(alerts)
    try:
        yield alerts
    finally:
        _current_alert_out.reset(token)
def collect_debate_alert(ext_msg_id: Optional[str], text: str, inv_id_str: str, is_new: bool, is_buyer: bool, is_read: bool, created_at: Optional[datetime], account: Optional[Any]) -> None:
    out = _current_alert_out.get()
    if out is not None:
        collect_alert(out, ext_msg_id, text, inv_id_str, is_new, is_buyer, is_read, created_at, account.created_at if account else None)
def _chat_url(inv_id_str: str) -> str:
    from app.services import site_chat_link
    cid = site_chat_link._ggsel_chat_ids.get(int(inv_id_str)) if inv_id_str.isdigit() else None
    return site_chat_link.GGSEL_CHAT_URL.format(cid) if cid else site_chat_link.GGSEL_MESSAGES_URL
def _order_label(inv_id_str: str, order: Optional[Any]) -> Optional[str]:
    if order is not None:
        ext = str(getattr(order, 'external_order_id', '') or '').replace('gg-', '').lstrip('#').strip()
        prod = str(getattr(order, 'product_name', '') or '').strip()
        if ext and prod:
            return f'#{ext} · {prod}'
        else:
            if ext:
                return f'#{ext}'
    return f'#{inv_id_str}' if inv_id_str else None
def dispatch_alerts(*, buyer_name: str, messages: List[Tuple[str, str]], inv_id_str: str, order: Optional[Any]=None) -> None:
    texts = []
    for key, text in messages:
        if key in _alerted:
            continue
        else:
            _alerted[key] = None
            texts.append(text)
    while len(_alerted) > _MAX_ALERTED:
        _alerted.pop(next(iter(_alerted)))
    if not texts:
        return
    else:
        spawn(_send_alert(buyer_name or tr('Покупатель'), texts, _order_label(inv_id_str, order), _chat_url(inv_id_str)), name=f'ggsel-chat-alert-{inv_id_str}')
def alert_webhook_message(buyer_name: str, ext_msg_id: Optional[str], text: str, inv_id_str: str, is_new: bool, sender_type: str, created_at: Optional[datetime], account: Optional[Any], order: Optional[Any]=None) -> None:
    alerts = []
    collect_alert(alerts, ext_msg_id, text, inv_id_str, is_new, sender_type == 'buyer', False, created_at, account.created_at if account else None)
    if alerts:
        dispatch_alerts(buyer_name=buyer_name, messages=alerts, inv_id_str=inv_id_str, order=order)
async def _send_alert(buyer_name: str, texts: List[str], order_label: Optional[str], chat_url: str) -> None:
    from app.services.telegram_notifier import TelegramNotifier
    try:
        await TelegramNotifier.notify_chat_message(marketplace='ggsel', buyer_name=buyer_name, messages=texts, chat_url=chat_url, order_label=order_label)
    except Exception as e:
        logger.warning(f'[GGselChatAlerts] Telegram alert failed: {e}', exc_info=True)
        return