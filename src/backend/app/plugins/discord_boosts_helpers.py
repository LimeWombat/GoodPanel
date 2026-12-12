# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/plugins/discord_boosts_helpers.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from __future__ import annotations
import json
import math
import re
from typing import Any, Dict, List
from sqlalchemy import inspect as sa_inspect
from sqlalchemy.ext.asyncio import AsyncSession
from app.connectors.boost_supplier_client import is_internal_error
from app.core.crypto import decrypt_secret, encrypt_secret
from app.core.i18n import tr
from app.models.order import Order
_DISCORD_INVITE_RE = re.compile('(?:https?://)?(?:www\\.)?(discord\\.gg|discord\\.com/invite)/([A-Za-z0-9-]+)', re.IGNORECASE)
def extract_discord_invite(text: str) -> str:
    match = _DISCORD_INVITE_RE.search(str(text or ''))
    if not match:
        return ''
    else:
        return f'https://{match.group(1).lower()}/{match.group(2)}'
def invite_from_ctx(options: List[Dict[str, Any]], details: Dict[str, Any]) -> str:
    for opt in options or []:
        found = extract_discord_invite(str(opt.get('user_data') or opt.get('value') or ''))
        if found:
            return found
    for key in ['invite', 'link', 'comment', 'buyer_comment']:
        found = extract_discord_invite(str((details or {}).get(key) or ''))
        if found:
            return found
    return ''
def parse_int(value: Any, default: int=0) -> int:
    if value in (None, '') or isinstance(value, bool):
        return default
    else:
        try:
            parsed = float(value)
            if math.isfinite(parsed):
                return int(parsed)
            else:
                return default
        except (TypeError, ValueError, OverflowError):
            return default
def parse_float(value: Any, default: float=0.0) -> float:
    if value in (None, '') or isinstance(value, bool):
        return default
    else:
        try:
            parsed = float(value)
            if math.isfinite(parsed):
                return parsed
            else:
                return default
        except (TypeError, ValueError, OverflowError):
            return default
def product_cfg(product: Any) -> Dict[str, Any]:
    raw = getattr(product, 'plugin_config', None)
    if not raw or not isinstance(raw, str):
        return {}
    else:
        try:
            data = json.loads(raw)
            return data if isinstance(data, dict) else {}
        except ValueError:
            return {}
def read_partial_state(order: Order) -> Dict[str, Any]:
    raw = getattr(order, 'supplier_payload_encrypted', None)
    if not raw:
        return {}
    else:
        try:
            data = json.loads(decrypt_secret(raw) or '{}')
            return data if isinstance(data, dict) else {}
        except ValueError:
            return {}
async def write_partial_state(db: AsyncSession, order: Order, partial_since: float, last_done: int) -> None:
    payload = {'v': 1, 'partial_since': partial_since, 'last_done': last_done}
    order.supplier_payload_encrypted = encrypt_secret(json.dumps(payload))
    if sa_inspect(order).persistent:
        await db.commit()
def safe_reason(error: str, fallback: str) -> str:
    if not error or is_internal_error(error):
        return fallback
    else:
        return error[:180]
def low_balance_reason(balance: float, cost: float) -> str:
    return tr('на балансе HoldBoost {balance} ₽, заказ стоит около {cost} ₽ — пополните баланс', balance=round(balance, 2), cost=round(cost, 2))