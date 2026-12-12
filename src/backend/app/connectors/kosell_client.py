# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/connectors/kosell_client.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from __future__ import annotations
import asyncio
import hashlib
import logging
import time
from collections import deque
from typing import Any, Deque, Dict, List, Optional, Tuple
from urllib.parse import urlencode
import httpx
from app.core.shared_transport import get_shared_client
logger = logging.getLogger(__name__)
BASE_URL = 'https://www.kosell.store/api/v1'
DEFAULT_TIMEOUT = 25.0
RATE_LIMIT_MAX_REQUESTS = 55
RATE_LIMIT_WINDOW_SECONDS = 60.0
RETRY_AFTER_CAP_SECONDS = 10.0
CACHE_TTL_SECONDS = 300.0
MAX_CACHE_KEYS = 64
_monotonic = time.monotonic
class KosellError(Exception):
    def __init__(self, code: str, status: int=0, ambiguous: bool=False, message: str='') -> None:
        self.code = code
        self.status = status
        self.ambiguous = ambiguous
        super().__init__(message or code)
def clean_api_key(raw: Any) -> str:
    return str(raw or '').strip().strip('\"').strip('\'').strip()
def find_product(items: List[Dict[str, Any]], kosell_product_id: int) -> Optional[Dict[str, Any]]:
    for item in items:
        try:
            if int(item.get('id') or 0) == kosell_product_id:
                return item
        except (TypeError, ValueError):
            pass
    return None
def key_tag(api_key: str) -> str:
    return hashlib.sha256(api_key.encode('utf-8')).hexdigest()[:24]
class _KeyRateLimiter:
    def __init__(self) -> None:
        self.timestamps = deque()
        self._lock = None
        self._loop = None
    def _get_lock(self) -> asyncio.Lock:
        loop = asyncio.get_running_loop()
        if self._lock is None or self._loop is not loop:
            self._lock = asyncio.Lock()
            self._loop = loop
        return self._lock
    async def acquire(self) -> None:
        # irreducible cflow, using cdg fallback
        async with self._get_lock():
            while True:
                now = _monotonic()
                cutoff = now - RATE_LIMIT_WINDOW_SECONDS
                while self.timestamps and self.timestamps[0] <= cutoff:
                        self.timestamps.popleft()
                if len(self.timestamps) < RATE_LIMIT_MAX_REQUESTS:
                    self.timestamps.append(now)
                    return
                else:
                    wait = self.timestamps[0] + RATE_LIMIT_WINDOW_SECONDS - now
                    if wait > 0:
                        await asyncio.sleep(wait)
_rate_limiters: Dict[str, _KeyRateLimiter] = {}
_products_cache: Dict[str, Tuple[float, List[Dict[str, Any]]]] = {}
def clear_caches() -> None:
    _rate_limiters.clear()
    _products_cache.clear()
def _prune_cache(store: Dict[str, Tuple[float, Any]], now: float) -> None:
    expired = [k for k, (ts, _) in store.items() if now - ts >= CACHE_TTL_SECONDS]
    for k in expired:
        store.pop(k, None)
    while len(store) >= MAX_CACHE_KEYS:
        store.pop(next(iter(store)), None)
def _limiter_for(tag: str) -> _KeyRateLimiter:
    lim = _rate_limiters.get(tag)
    if lim is None:
        if len(_rate_limiters) >= MAX_CACHE_KEYS:
            _rate_limiters.pop(next(iter(_rate_limiters)), None)
        lim = _KeyRateLimiter()
        _rate_limiters[tag] = lim
    return lim
def _parse_retry_after(resp: httpx.Response) -> float:
    raw = (resp.headers.get('Retry-After') or '').strip()
    if not raw:
        return 1.0
    else:
        try:
            val = float(raw)
        except ValueError:
            return 1.0
        return max(0.0, min(val, RETRY_AFTER_CAP_SECONDS))
def _extract_error_code(resp: httpx.Response) -> str:
    try:
        data = resp.json()
    except ValueError:
        return f'http_{resp.status_code}'
    if isinstance(data, dict):
        for field in ['error', 'detail']:
            val = data.get(field)
            if isinstance(val, str) and val.strip():
                    return val.strip()
    return f'http_{resp.status_code}'
class KosellClient:
    # ***<module>.KosellClient: Failure: Different bytecode
    def __init__(self, api_key: str, *, base_url: str=BASE_URL, timeout: float=DEFAULT_TIMEOUT) -> None:
        self.api_key = clean_api_key(api_key)
        self.base_url = (base_url or BASE_URL).strip().rstrip('/')
        self.timeout = float(timeout)
        self._tag = key_tag(self.api_key)
    def _headers(self) -> Dict[str, str]:
        return {'X-API-Key': self.api_key, 'Accept': 'application/json', 'Content-Type': 'application/json'}
    # return {'json_body': None, 'mutating': False, 'allow_empty': False}
    async def _request(self, method: str, path: str, *, json_body: Optional[Dict[str, Any]], mutating: bool, allow_empty: bool) -> Any:
        # irreducible cflow, using cdg fallback
        # ***<module>.KosellClient._request: Failure: Compilation Error
        if not self.api_key:
            raise KosellError('invalid_api_key', 401, ambiguous=False)
        else:
            url = f"{self.base_url}/{path.lstrip('/')}"
            is_get = method.upper() == 'GET'
            max_attempts = 2 if is_get else 1
            client = get_shared_client()
            limiter = _limiter_for(self._tag)
            for attempt in range(max_attempts):
                await limiter.acquire()
                    resp = await client.request(method, url, headers=self._headers(), json=json_body, timeout=self.timeout)
                        if resp.status_code == 429 and is_get and (attempt + 1 < max_attempts):
                                    await asyncio.sleep(_parse_retry_after(resp))
                                    continue
                        if resp.status_code >= 400:
                            code = _extract_error_code(resp)
                            raise KosellError(code, resp.status_code, ambiguous=resp.status_code >= 500)
                        else:
                            if allow_empty and (not resp.content.strip()):
                                return {}
                            else:
                                try:
                                    data = resp.json()
                                except ValueError as e:
                                    raise KosellError('invalid_json', resp.status_code, ambiguous=mutating) from e
                                if not isinstance(data, (dict, list)):
                                    raise KosellError('invalid_json', resp.status_code, ambiguous=mutating)
                                else:
                                    return data
                raise KosellError('network_error', 0, ambiguous=True)
                        except httpx.TimeoutException as e:
                                if is_get and attempt + 1 < max_attempts:
                                        raise KosellError('timeout', 0, ambiguous=True, message=str(e)) from e
                            except httpx.TransportError as e:
                                    if is_get and attempt + 1 < max_attempts:
                                            raise KosellError('network_error', 0, ambiguous=True, message=str(e)) from e
    async def balance(self) -> Dict[str, Any]:
        data = await self._request('GET', '/account/balance')
        if not isinstance(data, dict):
            raise KosellError('invalid_json', 200, ambiguous=False)
        else:
            return data
    async def products(self, search: Optional[str]=None, *, use_cache: bool=True) -> List[Dict[str, Any]]:
        can_cache = use_cache and (not (search or '').strip())
        if can_cache:
            now = _monotonic()
            cached = _products_cache.get(self._tag)
            if cached is not None and now - cached[0] < CACHE_TTL_SECONDS:
                return list(cached[1])
        params = {'currency': 'RUB'}
        if search and search.strip():
                params['search'] = search.strip()
        data = await self._request('GET', f'/rental/products?{urlencode(params)}')
        items = data if isinstance(data, list) else data.get('products', data.get('items', []))
        if not isinstance(items, list):
            raise KosellError('invalid_json', 200, ambiguous=False)
        else:
            if can_cache:
                now = _monotonic()
                _prune_cache(_products_cache, now)
                _products_cache[self._tag] = (now, list(items))
            return items
    async def calculate_price(self, product_id: int, hours: int) -> Dict[str, Any]:
        data = await self._request('POST', '/rental/calculate-price', json_body={'product_id': int(product_id), 'hours': int(hours)})
        if not isinstance(data, dict):
            raise KosellError('invalid_json', 200, ambiguous=False)
        else:
            return data
    async def rent(self, product_id: int, duration_hours: int) -> Dict[str, Any]:
        data = await self._request('POST', '/rental/rent', json_body={'product_id': int(product_id), 'duration_hours': int(duration_hours), 'currency': 'RUB'}, mutating=True)
        if not isinstance(data, dict):
            raise KosellError('invalid_json', 200, ambiguous=True)
        else:
            return data
    async def credentials(self, uid: str) -> Dict[str, Any]:
        data = await self._request('GET', f'/rental/{uid}/credentials')
        if not isinstance(data, dict):
            raise KosellError('invalid_json', 200, ambiguous=False)
        else:
            return data
    async def code(self, uid: str) -> Dict[str, Any]:
        data = await self._request('GET', f'/rental/{uid}/code')
        if not isinstance(data, dict):
            raise KosellError('invalid_json', 200, ambiguous=False)
        else:
            return data
    async def extend(self, uid: str, hours: int) -> Dict[str, Any]:
        data = await self._request('POST', f'/rental/{uid}/extend', json_body={'hours': int(hours), 'currency': 'RUB'}, mutating=True)
        if not isinstance(data, dict):
            raise KosellError('invalid_json', 200, ambiguous=True)
        else:
            return data
    async def terminate(self, uid: str) -> Dict[str, Any]:
        data = await self._request('POST', f'/rental/{uid}/terminate', mutating=True, allow_empty=True)
        if not isinstance(data, dict):
            raise KosellError('invalid_json', 200, ambiguous=True)
        else:
            return data
    async def active(self) -> List[Dict[str, Any]]:
        data = await self._request('GET', '/rental/active')
        items = data if isinstance(data, list) else data.get('rentals', data.get('items', []))
        if not isinstance(items, list):
            raise KosellError('invalid_json', 200, ambiguous=False)
        else:
            return items
async def poll_credentials(client: KosellClient, uid: str, *, attempts: int=3, pause: float=1.5) -> str:
    # irreducible cflow, using cdg fallback
    # ***<module>.poll_credentials: Failure: Compilation Error
    for attempt in range(attempts):
                pw = str((await client.credentials(uid)).get('steam_password') or '').strip()
                if pw:
                    return pw
                                        if attempt + 1 < attempts:
                                            await asyncio.sleep(pause)
            return ''
                        except KosellError as e:
                                logger.warning('[KOSell] credentials(%s) failed: %s', uid, e.code)