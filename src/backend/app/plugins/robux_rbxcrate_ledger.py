# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/plugins/robux_rbxcrate_ledger.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

# ***<module>: Failure: Different bytecode
from __future__ import annotations
import json
from typing import Any, Dict, List, Optional
from sqlalchemy import inspect as sa_inspect
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.crypto import decrypt_secret, encrypt_secret
from app.core.i18n import tr
from app.models.order import Order
from app.plugins.messages import say
from app.plugins.robux_rbxcrate_texts import MSG_DONE, MSG_LINK, MSG_LINKS
from app.plugins.seller import Outcome, PluginResult
SUPPLIER_PREFIX = 'rbx:'
RECONCILE_CODES = ('PURCHASE_STATUS_UNKNOWN', 'CREDIT_PENDING', 'CREDIT_UNVERIFIED', 'ORDER_STATUS_UNCONFIRMED')
def part_ids_for_order(order_id: int, quantity: int) -> List[str]:
    if quantity <= 1:
        return [f'sl-{order_id}']
    else:
        return [f'sl-{order_id}-{idx}' for idx in range(1, quantity + 1)]
def supplier_ref(order_id: int, quantity: int) -> str:
    if quantity <= 1:
        return f'{SUPPLIER_PREFIX}sl-{order_id}'
    else:
        return f'{SUPPLIER_PREFIX}sl-{order_id}:{quantity}'
def parse_supplier_ref(supplier_order_id: str) -> List[str]:
    raw = supplier_order_id.removeprefix(SUPPLIER_PREFIX).strip()
    if ':' in raw:
        base, count_str = raw.rsplit(':', 1)
        if count_str.isdigit():
            qty = max(1, int(count_str))
            if qty > 1:
                return [f'{base}-{idx}' for idx in range(1, qty + 1)]
            else:
                return [base]
    return [raw]
def read_ledger(order: Order) -> Dict[str, Any]:
    if not order.supplier_payload_encrypted:
        return {}
    else:
        try:
            data = json.loads(decrypt_secret(order.supplier_payload_encrypted) or '{}')
        except ValueError:
            return {}
        return data if isinstance(data, dict) else {}
# return {'uncertain_error': None}
async def save_ledger(db: AsyncSession, order: Order, ledger: Dict[str, Any], *, uncertain_error: Optional[str]) -> None:
    payload = dict(ledger)
    if uncertain_error is not None:
        payload['state'] = 'uncertain'
        payload['error'] = uncertain_error
    else:
        payload.pop('state', None)
        payload.pop('error', None)
    order.supplier_payload_encrypted = encrypt_secret(json.dumps(payload, ensure_ascii=False))
    if sa_inspect(order).persistent:
        await db.commit()
def store_part(parts: Dict[str, Dict[str, Any]], pid: str, rbx: Dict[str, Any]) -> None:
    prev = parts.get(pid) or {}
    parts[pid] = {'status': rbx['status'], 'robux': rbx['robux'], 'delivered_robux': rbx['delivered_robux'], 'link': rbx.get('recipient_link') or prev.get('link'), 'error_code': rbx.get('error_code') or '', 'continued': int(prev.get('continued') or 0), 'reissued': int(prev.get('reissued') or 0)}
def is_part_created(part: Dict[str, Any]) -> bool:
    status = str(part.get('status') or '')
    return status not in ['', 'unknown', 'error', 'cancelled', 'expired']
def format_links_message(settings: Dict[str, Any], links: List[str]) -> str:
    if not links:
        return ''
    else:
        if len(links) == 1:
            return str(say(settings, MSG_LINK, link=links[0]))
        else:
            numbered = '\n'.join((f'{idx}. {lnk}' for idx, lnk in enumerate(links, 1)))
            return str(say(settings, MSG_LINKS, links=numbered))
async def handle_absent_part(db: AsyncSession, order: Order, ledger: Dict[str, Any], parts: Dict[str, Dict[str, Any]], pid: str, any_before: bool, reason: str) -> None:
    # ***<module>.handle_absent_part: Failure: Different control flow
    parts.pop(pid, None)
    if any_before:
        await save_ledger(db, order, ledger, uncertain_error=reason)
    else:
        if parts or order.supplier_payload_encrypted:
                order.supplier_payload_encrypted = None
                if sa_inspect(order).persistent:
                    await db.commit()
def partial_reason(rbx: Dict[str, Any]) -> str:
    delivered = int(rbx['delivered_robux'] or 0)
    robux = int(rbx['robux'] or 0)
    return tr('RBXCrate выдал только часть: {delivered} из {robux} Robux, осталось {left} — решите по кабинету RBXCrate', delivered=delivered, robux=robux, left=max(0, robux - delivered))
# return {'cost_rub': None}
def result_from_order(rbx: Dict[str, Any], settings: Dict[str, Any], *, cost_rub: Optional[float]) -> PluginResult:
    status = rbx['status']
    if status == 'completed':
        return PluginResult(Outcome.DELIVERED, message=say(settings, MSG_DONE), cost_rub=cost_rub)
    else:
        if status == 'partially_completed':
            return PluginResult(Outcome.MANUAL, reason=partial_reason(rbx), uncertain=True)
        else:
            if status in ['error', 'cancelled', 'expired']:
                what = status + (f" {rbx['error_code']}" if rbx['error_code'] else '')
                money_moved = rbx['error_code'] in RECONCILE_CODES or rbx['delivered_robux'] > 0
                return PluginResult(Outcome.MANUAL, reason=tr('RBXCrate вернул ошибку заказа: {status}', status=what), uncertain=money_moved)
            else:
                link = rbx.get('recipient_link')
                return PluginResult(Outcome.PROCESSING, message=say(settings, MSG_LINK, link=link) if link else '', supplier_order_id=f"{SUPPLIER_PREFIX}{rbx['order_id']}", cost_rub=cost_rub)