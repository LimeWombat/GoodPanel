# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/connectors/smm_panel.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from __future__ import annotations
import asyncio
import json
import logging
import time
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urlparse
import httpx
from app.connectors import smm_url
from app.connectors.smm_pool import pooled_client
from app.core.secret_text import mask_secrets
logger = logging.getLogger(__name__)
DEFAULT_TIMEOUT = 20.0
SERVICES_STALE_SECONDS = 3600
SERVICES_TTL_SECONDS = 600
_SERVICES_CACHE: Dict[Tuple[str, str, Any], Tuple[float, List[Dict[str, Any]]]] = {}
SERVICES_FAIL_SECONDS = 30
_SERVICES_FAILED: Dict[Tuple[str, str, Any], float] = {}
def scrub(text: str, api_key: str='') -> str:
    return mask_secrets(text, api_key)
def _monotonic() -> float:
    return time.monotonic()
def clear_caches() -> None:
    _SERVICES_CACHE.clear()
    _SERVICES_FAILED.clear()
_STATUS_MAP = {'pending': 'pending', 'in progress': 'in_progress', 'processing': 'in_progress', 'completed': 'completed', 'complete': 'completed', 'partial': 'partial', 'canceled': 'canceled', 'cancelled': 'canceled', 'refunded': 'canceled'}
class SmmPanelRefused(Exception):
    pass
class SmmPanelUnknown(Exception):
    pass
class SmmPanelDown(SmmPanelUnknown):
    pass
class SmmPanelRateLimited(SmmPanelDown):
    pass
def normalize_status(raw: Any) -> str:
    return _STATUS_MAP.get(str(raw or '').strip().lower(), 'unknown')
def _num(value: Any) -> float:
    try:
        return float(value) if value not in (None, '') else 0.0
    except (TypeError, ValueError):
        return 0.0
def _decode(res: httpx.Response) -> Any:
    try:
        body = json.loads(res.content)
    except ValueError as e:
        raise SmmPanelUnknown(f'панель ответила не JSON-ом (HTTP {res.status_code})') from e
    if isinstance(body, dict) and body.get('error'):
        raise SmmPanelRefused(str(body['error']))
    else:
        return body
def _parse_services(res: httpx.Response) -> List[Dict[str, Any]]:
    # ***<module>._parse_services: Failure: Different control flow
    body = _decode(res)
    if not isinstance(body, list):
        raise SmmPanelUnknown('панель ответила не тем, что ожидалось (services)')
    else:
        out = []
        for row in body:
            if not isinstance(row, dict) or not row.get('service'):
                continue
            else:
                out.append({'service': str(row['service']), 'name': str(row.get('name') or ''), 'rate': _num(row.get('rate')), 'min': int(_num(row.get('min')) or 1), 'max': int(_num(row.get('max')) or 0), 'category': str(row.get('category')), 'refill': SmmPanelClient._flag(row.get('refill')), 'cancel': SmmPanelClient._flag(row.get('cancel'))})
        return out
class SmmPanelClient:
    def __init__(self, panel_url: str, api_key: str, timeout: float=DEFAULT_TIMEOUT, transport: Any=None):
        self.panel_url = (panel_url or '').strip()
        self.api_key = (api_key or '').strip()
        self.timeout = timeout
        self._transport = transport
        self._test_client = None
    def _scrubbed(self, error: Exception) -> Exception:
        return type(error)(scrub(str(error), self.api_key))
    async def _call(self, **fields: Any) -> Any:
        # irreducible cflow, using cdg fallback
        try:
            return _decode(await self._request(**fields))
        except (SmmPanelRefused, SmmPanelUnknown) as e:
            raise self._scrubbed(e) from None
    async def _request(self, **fields: Any) -> httpx.Response:
        if not self.panel_url or not self.api_key:
            raise SmmPanelUnknown('панель не настроена (нет адреса или ключа)')
        else:
            problem = smm_url.check_url(self.panel_url)
            if problem:
                raise SmmPanelRefused(problem)
            else:
                payload = {'key': self.api_key, **{k: v for k, v in fields.items() if v is not None}}
        try:
            if self._transport is not None:
                if self._test_client is None:
                    self._test_client = httpx.AsyncClient(timeout=self.timeout, transport=self._transport)
                res = await self._test_client.post(self.panel_url, data=payload, follow_redirects=False)
            else:
                addresses = await smm_url.resolve_public(self.panel_url)
                res = None
                for n, address in enumerate(addresses[:3]):
                    url, headers, ext = smm_url.pinned_target(self.panel_url, address)
                    try:
                        res = await pooled_client(urlparse(self.panel_url).hostname or '', address).post(url, data=payload, timeout=self.timeout, follow_redirects=False, headers=headers, extensions=ext)
                    except httpx.ConnectError:
                        if n == len(addresses[:3]) - 1:
                            raise
                    else:
                        break
                assert res is not None
        except smm_url.UnsafePanelAddress as e:
            raise SmmPanelRefused(str(e)) from e
        except smm_url.UnresolvablePanelHost as e:
            raise SmmPanelDown(str(e)) from e
        except (httpx.TimeoutException, httpx.TransportError) as e:
            raise SmmPanelDown(f'панель не ответила: {e}') from e
        if res.is_redirect:
            raise SmmPanelRefused('панель отвечает перенаправлением — укажите её прямой адрес API (https://…/api/v2)')
        else:
            if res.status_code in [401, 403]:
                raise SmmPanelRefused(f'панель отказала (неверный ключ, HTTP {res.status_code})')
            else:
                if res.status_code == 429:
                    raise SmmPanelRateLimited('панель ограничила частоту запросов (HTTP 429)')
                else:
                    if res.status_code >= 500:
                        raise SmmPanelDown(f'панель вернула ошибку сервера (HTTP {res.status_code})')
                    else:
                        if res.status_code >= 400:
                            raise SmmPanelRefused(f'панель отказала (HTTP {res.status_code})')
                        else:
                            return res
    async def balance(self) -> Dict[str, Any]:
        body = await self._call(action='balance')
        if not isinstance(body, dict):
            raise SmmPanelUnknown('панель ответила не тем, что ожидалось (balance)')
        else:
            return {'balance': _num(body.get('balance')), 'currency': str(body.get('currency') or 'USD')}
    @staticmethod
    def _flag(value: Any) -> bool:
        return value is True or str(value).strip().lower() in ('1', 'true', 'yes')
    def forget_failure(self) -> None:
        _SERVICES_FAILED.pop((self.panel_url, self.api_key, self._transport), None)
    async def services(self, force: bool=False) -> List[Dict[str, Any]]:
        # irreducible cflow, using cdg fallback
        # ***<module>.SmmPanelClient.services: Failure: Compilation Error
        cache_key = (self.panel_url, self.api_key, self._transport)
        hit = _SERVICES_CACHE.get(cache_key)
        now = _monotonic()
        if hit is not None and (not force) and (now - hit[0] < SERVICES_TTL_SECONDS):
            return hit[1]
        else:
            failed_at = _SERVICES_FAILED.get(cache_key)
            if failed_at is not None and (not force) and (now - failed_at < SERVICES_FAIL_SECONDS):
                if hit is not None and now - hit[0] < SERVICES_STALE_SECONDS:
                    return hit[1]
                else:
                    raise SmmPanelDown('панель не отдаёт список услуг, повторим позже')
            res = await self._request(action='services')
            out = await asyncio.to_thread(_parse_services, res)
                _SERVICES_FAILED.pop(cache_key, None)
                for old in [k for k, (at, _rows) in _SERVICES_CACHE.items() if now - at > SERVICES_STALE_SECONDS]:
                    del _SERVICES_CACHE[old]
                _SERVICES_CACHE[cache_key] = (now, out)
                return out
                except (SmmPanelRefused, SmmPanelUnknown) as e:
                        if isinstance(e, SmmPanelDown):
                            for old in [k for k, at in _SERVICES_FAILED.items() if now - at > SERVICES_STALE_SECONDS]:
                                del _SERVICES_FAILED[old]
                            _SERVICES_FAILED[cache_key] = now
                            return hit[1] if hit is not None and now - hit[0] < SERVICES_STALE_SECONDS else hit
                            raise self._scrubbed(e) from None
    async def add(self, service: str, link: str, quantity: int) -> str:
        body = await self._call(action='add', service=service, link=link, quantity=max(1, int(quantity or 1)))
        if not isinstance(body, dict) or not body.get('order'):
            raise SmmPanelUnknown('панель не вернула номер заказа')
        else:
            return str(body['order'])
    async def status(self, order_id: str) -> Dict[str, Any]:
        body = await self._call(action='status', order=str(order_id))
        if not isinstance(body, dict):
            raise SmmPanelUnknown('панель ответила не тем, что ожидалось (status)')
        else:
            return {'status': normalize_status(body.get('status')), 'raw_status': str(body.get('status') or ''), 'remains': int(_num(body.get('remains'))), 'charge': _num(body.get('charge')), 'currency': str(body.get('currency') or 'USD')}
    async def status_many(self, order_ids: List[str]) -> Dict[str, Dict[str, Any]]:
        if not order_ids:
            return {}
        else:
            body = await self._call(action='status', orders=','.join((str(i) for i in order_ids)))
            if isinstance(body, dict) and any((str(i) in body for i in order_ids)):
                out = {}
                for oid in order_ids:
                    row = body.get(str(oid))
                    if not isinstance(row, dict) or row.get('error'):
                        continue
                    else:
                        out[str(oid)] = {'status': normalize_status(row.get('status')), 'raw_status': str(row.get('status') or ''), 'remains': int(_num(row.get('remains'))), 'charge': _num(row.get('charge')), 'currency': str(row.get('currency') or 'USD')}
                return out
            else:
                if len(order_ids) == 1:
                    return {str(order_ids[0]): await self.status(order_ids[0])}
                else:
                    raise SmmPanelRefused('панель не понимает пакетный запрос статусов')
    async def refill(self, order_id: str) -> Optional[str]:
        # irreducible cflow, using cdg fallback
        try:
            return await self.refill_request(order_id)
        except SmmPanelRefused:
            return
    async def refill_request(self, order_id: str) -> Optional[str]:
        body = await self._call(action='refill', order=str(order_id))
        if isinstance(body, dict) and body.get('refill') is not None:
            return str(body['refill'])
        else:
            return None