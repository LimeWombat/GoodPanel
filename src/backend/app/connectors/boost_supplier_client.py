# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/connectors/boost_supplier_client.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from __future__ import annotations
import logging
import re
from typing import Any, Dict, List, Optional, Tuple, cast
from urllib.parse import quote, urlparse, urlunparse
import httpx
from app.connectors.boost_supplier_numbers import _nonneg_int, _num
from app.core.shared_transport import get_shared_client
logger = logging.getLogger(__name__)
DEFAULT_TIMEOUT = 20.0
DEFAULT_HOLDBOOST_URL = 'https://api.holdboost.store/v1/external'
FALLBACK_HOLDBOOST_URLS: Tuple[str, ...] = ('https://holdboost.store/api/v1/external', 'https://api.holdboost.store/v1/external')
_API_KEY_RE = re.compile('\\bhb_[A-Za-z0-9]{32}\\b')
_API_KEY_PLACEHOLDERS = {'', 'YOUR_API_KEY', 'PASTE_API_KEY_HERE', '<YOUR_API_KEY>', 'YOUR_API_KEY_HERE'}
_RETRYABLE_STATUS = {504, 425, 429, 500, 502, 503, 408}
_SERVER_SETTINGS_MARKERS = ('server_rules_or_join_requests_enabled', 'server_rules_enabled', 'join_requests_enabled', 'server_gate_enabled', 'membership screening', 'rules / join requests', 'safety setup')
_INTERNAL_ERROR_MARKERS = ('external service', 'api error', 'api did not return', 'insufficient balance', 'internal server error', 'bad gateway', 'service unavailable', 'gateway', 'timeout', 'timed out', 'connection', 'traceback', 'unknown', 'invalid order amount', 'http ', 'salta7', 'trinity', 'myboost', 'boostly', 'moonboost', 'turboboost', 'oauthboost', 'autoboost', 'nopecha', 'proxy', 'database', 'sqlite', 'holdboost', '<html', '<!doctype')
_INTERNAL_STATUS_RE = re.compile('\\(\\s*[1-5]\\d{2}\\s*\\)')
_STATUS_MAP: Dict[str, str] = {'pending': 'pending', 'queued': 'pending', 'processing': 'processing', 'in_progress': 'processing', 'in progress': 'processing', 'running': 'processing', 'completed': 'completed', 'complete': 'completed', 'done': 'completed', 'success': 'completed', 'partial': 'partial', 'canceled': 'canceled', 'cancelled': 'canceled', 'failed': 'canceled', 'refunded': 'canceled'}
class BoostSupplierRefused(Exception):
    pass
class BoostSupplierUnknown(Exception):
    pass
class BoostSupplierDown(BoostSupplierUnknown):
    pass
def normalize_boost_status(raw: Any) -> str:
    return _STATUS_MAP.get(str(raw or '').strip().lower(), 'processing')
def normalize_api_url(url: str) -> str:
    value = (url or '').strip().rstrip('/')
    if not value:
        return ''
    else:
        parsed = urlparse(value)
        if parsed.netloc.lower() == 'api.holdboost.store' and parsed.path.startswith('/api/v1/'):
                parsed = parsed._replace(path=parsed.path[len('/api'):])
                value = urlunparse(parsed).rstrip('/')
        return value
def build_api_urls(primary_url: str=DEFAULT_HOLDBOOST_URL) -> List[str]:
    primary = normalize_api_url(primary_url or DEFAULT_HOLDBOOST_URL)
    if not primary:
        return []
    else:
        urls = [primary]
        host = (urlparse(primary).hostname or '').lower()
        if host == 'holdboost.store' or host.endswith('.holdboost.store'):
            for raw in FALLBACK_HOLDBOOST_URLS:
                norm = normalize_api_url(raw)
                if norm and norm not in urls:
                        urls.append(norm)
        return urls
def normalize_api_key(api_key: Optional[str]) -> str:
    value = str(api_key or '').strip()
    match = _API_KEY_RE.search(value)
    if match:
        return match.group(0)
    else:
        if ':' in value and value.split(':', 1)[0].strip().lower() in {'authorization', 'x-api-key'}:
                value = value.split(':', 1)[1].strip()
        if value.upper().startswith('API_KEY') and '=' in value:
                value = value.split('=', 1)[1].strip()
        if value.lower().startswith('bearer '):
            value = value[7:].strip()
        value = value.strip().strip('\"').strip('\'').strip()
        return '' if value in _API_KEY_PLACEHOLDERS else value
def is_server_settings_error(error: Optional[str]) -> bool:
    normalized = str(error or '').lower()
    return any((marker in normalized for marker in _SERVER_SETTINGS_MARKERS))
def is_internal_error(error: Optional[str]) -> bool:
    normalized = str(error or '').strip().lower()
    if not normalized or _INTERNAL_STATUS_RE.search(normalized):
        return True
    else:
        return any((marker in normalized for marker in _INTERNAL_ERROR_MARKERS))
def _extract_payload_error(payload: Dict[str, Any], default: str='') -> str:
    err = payload.get('error')
    if isinstance(err, dict):
        return str(err.get('message') or err.get('code') or default)
    else:
        if err:
            return str(err)
        else:
            if payload.get('message'):
                return str(payload['message'])
            else:
                return default
def extract_order_error(order: Dict[str, Any], status: str='') -> str:
    for key in ['error', 'error_message', 'errorMessage', 'reason', 'error_code', 'errorCode']:
        val = order.get(key)
        if isinstance(val, dict):
            msg = str(val.get('message') or val.get('code') or '')
            if msg:
                return msg
        else:
            if val:
                return str(val)
    return 'Unknown' if status == 'FAILED' else ''
def extract_boosts_done(order: Dict[str, Any], default: int=0) -> int:
    for key in ['boosts_done', 'boostsDone']:
        if order.get(key) is not None:
            return _nonneg_int(order.get(key), default)
    progress = order.get('progress')
    if isinstance(progress, dict):
        for key in ['done', 'boosts_done', 'boostsDone']:
            if progress.get(key) is not None:
                return _nonneg_int(progress.get(key), default)
    return default
class BoostSupplierClient:
    # ***<module>.BoostSupplierClient: Failure: Different bytecode
    @(DEFAULT_HOLDBOOST_URL, '', DEFAULT_TIMEOUT, None)
    def __init__(self, api_url: str, api_key: str, timeout: float, transport: Any) -> None:
        self.api_urls = build_api_urls(api_url)
        self.api_url = self.api_urls[0] if self.api_urls else ''
        self._active_url = self.api_url
        self.api_key = normalize_api_key(api_key)
        self.timeout = timeout
        self._transport = transport
        self._test_client = None
    def _headers(self, idempotency_key: Optional[str]=None) -> Dict[str, str]:
        headers = {'X-API-Key': self.api_key, 'Accept': 'application/json'}
        if idempotency_key:
            headers['X-Idempotency-Key'] = str(idempotency_key)
        return headers
    def _ordered_urls(self) -> List[str]:
        if not self._active_url:
            return list(self.api_urls)
        else:
            return [self._active_url] + [u for u in self.api_urls if u != self._active_url]
    async def _send_once(self, method: str, url: str, headers: Dict[str, str], json_body: Optional[Dict[str, Any]]) -> httpx.Response:
        req_timeout = httpx.Timeout(self.timeout, connect=10.0)
        if self._transport is not None:
            if self._test_client is None:
                self._test_client = httpx.AsyncClient(timeout=req_timeout, transport=self._transport)
            return await self._test_client.request(method, url, json=json_body, headers=headers)
        else:
            return await get_shared_client().request(method, url, json=json_body, headers=headers, timeout=req_timeout)
    def _decode_response(self, res: httpx.Response) -> Dict[str, Any]:
        if res.status_code in [401, 403]:
            raise BoostSupplierRefused(f'неверный ключ API HoldBoost (HTTP {res.status_code})')
        else:
            if res.status_code in [408, 425, 429]:
                raise BoostSupplierDown(f'HoldBoost временно недоступен (HTTP {res.status_code})')
            else:
                if res.status_code >= 500:
                    raise BoostSupplierDown(f'ошибка сервера HoldBoost (HTTP {res.status_code})')
                else:
                    try:
                        body = res.json()
                    except ValueError as e:
                        if res.status_code >= 400:
                            raise BoostSupplierRefused(f'HoldBoost отклонил запрос (HTTP {res.status_code})') from e
                        else:
                            raise BoostSupplierUnknown(f'HoldBoost вернул не JSON: {res.text.strip()[:200]}') from e
                    if not isinstance(body, dict):
                        raise BoostSupplierUnknown('неожиданный формат ответа HoldBoost')
                    else:
                        if res.status_code >= 400:
                            raise BoostSupplierRefused(_extract_payload_error(body, f'HoldBoost отклонил запрос (HTTP {res.status_code})'))
                        else:
                            if body.get('success') is False or (body.get('error') and 'success' in body) or body.get('error'):
                                raise BoostSupplierRefused(_extract_payload_error(body, 'HoldBoost отклонил заказ'))
                            else:
                                if 'success' in body:
                                    data = body.get('data')
                                    if not isinstance(data, dict):
                                        raise BoostSupplierUnknown('неожиданный формат ответа HoldBoost: нет data')
                                    else:
                                        return cast(Dict[str, Any], data)
                                else:
                                    return body
    # return (None, None, True, True)
    async def _request(self, method: str, path: str, json_body: Optional[Dict[str, Any]], idempotency_key: Optional[str], retry_safe: bool, remember_url: bool) -> Dict[str, Any]:
        # irreducible cflow, using cdg fallback
        # ***<module>.BoostSupplierClient._request: Failure: Compilation Error
        if not self.api_url or not self.api_key:
            raise BoostSupplierUnknown('HoldBoost не настроен (нет URL или корректного ключа API)')
        else:
            urls = self._ordered_urls()
            headers = self._headers(idempotency_key=idempotency_key)
            last_down = None
            for idx, base in enumerate(urls):
                    res = await self._send_once(method, f'{base}{path}', headers, json_body)
                        if res.status_code in _RETRYABLE_STATUS and idx < len(urls) - 1 and retry_safe:
                                    last_down = BoostSupplierDown(f'HoldBoost временно недоступен (HTTP {res.status_code})')
                                    continue
                        decoded = self._decode_response(res)
                        if remember_url:
                            self._active_url = base
                        return decoded
                raise last_down or BoostSupplierDown('HoldBoost не ответил')
                        except (httpx.TimeoutException, httpx.TransportError) as e:
                                last_down = BoostSupplierDown(f'HoldBoost не ответил: {e}')
                                never_sent = isinstance(e, (httpx.ConnectError, httpx.ConnectTimeout))
                                if idx < len(urls) - 1 and (retry_safe or never_sent):
                                            raise last_down from e
    async def get_balance(self) -> Dict[str, Any]:
        data = await self._request('GET', '/profile')
        raw_bal = data.get('apiBalance') if data.get('apiBalance') is not None else data.get('balance')
        return {'balance': _num(raw_bal), 'currency': str(data.get('currency') or 'RUB').upper()}
    async def get_balance_if_known(self) -> Optional[float]:
        data = await self._request('GET', '/profile', remember_url=False)
        raw = data.get('apiBalance') if data.get('apiBalance') is not None else data.get('balance')
        return None if raw is None else _num(raw)
    async def get_stock(self) -> Dict[str, int]:
        data = await self._request('GET', '/stock')
        return {'month1': _nonneg_int(data.get('month1')), 'month2': _nonneg_int(data.get('month2')), 'month3': _nonneg_int(data.get('month3')), 'days23': _nonneg_int(data.get('days23'))}
    async def validate_invite(self, invite: str) -> Dict[str, Any]:
        data = await self._request('POST', '/plugin/validate-invite', json_body={'invite': invite})
        if not isinstance(data.get('valid'), bool):
            raise BoostSupplierRefused('HoldBoost не подтвердил инвайт (нет поля valid)')
        else:
            return {'valid': data['valid'], 'settings_blocked': bool(data.get('settingsBlocked') or data.get('settings_blocked')), 'reason': str(data.get('reason') or '')}
    # return (1, None)
    async def create_boost_order(self, invite: str, boosts: int, months: int, idempotency_key: Optional[str]) -> Dict[str, Any]:
        payload = {'guild_invite': invite, 'amount': int(boosts), 'boost_months': int(months)}
        data = await self._request('POST', '/orders', json_body=payload, idempotency_key=idempotency_key, retry_safe=False)
        order_id = str(data.get('id') or data.get('order_id') or '').strip()
        if not order_id:
            raise BoostSupplierUnknown('HoldBoost не вернул ID заказа')
        else:
            return {'order_id': order_id, 'status': normalize_boost_status(data.get('status')), 'cost': _num(data.get('cost') if data.get('cost') is not None else data.get('price')), 'boosts_done': extract_boosts_done(data)}
    async def get_boost_status(self, supplier_order_id: str) -> Dict[str, Any]:
        oid = str(supplier_order_id or '').strip()
        if not oid:
            raise BoostSupplierRefused('пустой ID заказа HoldBoost')
        else:
            data = await self._request('GET', f"/orders/{quote(oid, safe='')}")
            raw_status = str(data.get('status') or '').strip()
            norm_status = normalize_boost_status(raw_status)
            total = _nonneg_int(data.get('amount') or data.get('boosts_total') or data.get('boosts'))
            return {'order_id': str(data.get('id') or data.get('order_id') or oid), 'status': norm_status, 'raw_status': raw_status.upper(), 'boosts_done': extract_boosts_done(data), 'boosts_total': total, 'error': extract_order_error(data, raw_status.upper())}