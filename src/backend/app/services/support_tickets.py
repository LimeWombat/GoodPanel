# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/support_tickets.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from typing import Any, Dict, List, Optional
import httpx
from app.core.config import settings
from app.core.i18n import tr
from app.services import hub_report, licence
TIMEOUT = httpx.Timeout(20.0)
class SupportError(Exception):
    pass
def _auth() -> Dict[str, str]:
    key = str(settings.LICENCE_KEY or '').strip()
    if not key:
        raise SupportError(tr('Обращения отправляются через ключ подписки — впишите его в «Настройки → Подписка»'))
    else:
        return {'key': key, 'install_id': licence.install_id()}
def support_url() -> Optional[str]:
    return (settings.SUPPORT_URL or '').strip() or licence.links().get('support_url') or None
def available() -> Dict[str, Any]:
    has_key = bool(str(settings.LICENCE_KEY or '').strip())
    return {'can_send': has_key, 'sellerist': has_key or bool(settings.LICENCE_REQUIRED), 'support_url': support_url(), 'unread': licence.support_unread()}
async def preview() -> Dict[str, Any]:
    return {'version': settings.PANEL_VERSION, 'health': await hub_report.build_health(include_sales=False), 'recent_errors': hub_report.recent_service_errors()}
async def _post(path: str, body: Dict[str, Any]) -> Any:
    # irreducible cflow, using cdg fallback
    try:
        async with httpx.AsyncClient(timeout=TIMEOUT) as client:
            res = await client.post(f"{settings.HUB_URL.rstrip('/')}{path}", json=body, headers=licence.hub_headers())
    except httpx.HTTPError as e:
        raise SupportError(tr('Сервер поддержки недоступен ({type_name}). Попробуйте позже', type_name=type(e).__name__) + (tr(' или напишите в чат поддержки') if support_url() else '')) from e
    if res.status_code != 200:
        try:
            detail = str(res.json().get('detail') or '')
        except ValueError:
            detail = ''
        raise SupportError(detail or tr('Сервер поддержки ответил {status_code}', status_code=res.status_code))
    else:
        return res.json()
async def list_tickets() -> List[Dict[str, Any]]:
    if not str(settings.LICENCE_KEY or '').strip():
        return []
    else:
        out = (await _post('/v1/support/list', _auth())).get('tickets') or []
        licence.set_support_unread(0)
        return out
async def refresh() -> Dict[str, Any]:
    if str(settings.LICENCE_KEY or '').strip():
        try:
            out = await _post('/v1/support/summary', _auth())
            licence.set_support_unread(int(out.get('unread') or 0))
            return {**available(), 'tickets': out.get('tickets') or []}
        except (SupportError, TypeError, ValueError):
            pass
        else:
            pass
    return {**available(), **{'tickets': []}}
async def create(text: str, page: str='', attach: bool=True) -> Dict[str, Any]:
    diag = await preview() if attach else None
    body = {**_auth(), 'text': text, 'page': page, 'version': settings.PANEL_VERSION, 'diag': diag or {}}
    return await _post('/v1/support/tickets', body)
async def add_message(ticket_id: int, text: str) -> Dict[str, Any]:
    return await _post(f'/v1/support/tickets/{ticket_id}/messages', {**_auth(), 'text': text})
async def close(ticket_id: int) -> Dict[str, Any]:
    return await _post(f'/v1/support/tickets/{ticket_id}/close', _auth())