# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/core/shared_transport.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

global _shared_client
import asyncio
import logging
import re
import time
from typing import Dict, Optional, Tuple
import httpx
logger = logging.getLogger(__name__)
class RequestGate:
    MAX_COOLDOWN_SECONDS = 60.0
    def __init__(self, min_interval: float=0.25):
        self.min_interval = min_interval
        self._next_slot = 0.0
        self._cooldown_until = 0.0
        self._lock = None
        self._lock_loop = None
    def _get_lock(self) -> asyncio.Lock:
        loop = asyncio.get_running_loop()
        if self._lock is None or self._lock_loop is not loop:
            self._lock = asyncio.Lock()
            self._lock_loop = loop
        return self._lock
    async def acquire(self, priority: bool=False) -> None:
        if priority:
            wait = self._cooldown_until - time.monotonic()
            if wait > 0:
                await asyncio.sleep(wait)
            return None
        else:
            async with self._get_lock():
                now = time.monotonic()
                start = max(now, self._next_slot, self._cooldown_until)
                self._next_slot = start + self.min_interval
                wait = start - now
            if wait > 0:
                await asyncio.sleep(wait)
    def report_rate_limited(self, delay: float) -> float:
        delay = max(0.0, min(float(delay), self.MAX_COOLDOWN_SECONDS))
        until = time.monotonic() + delay
        if until > self._cooldown_until:
            self._cooldown_until = until
        return delay
    def cooldown_remaining(self) -> float:
        return max(0.0, self._cooldown_until - time.monotonic())
_RETRY_IN_BODY = re.compile('(\\d+(?:[.,]\\d+)?)\\s*(?:сек|с|sec|s)(?![\\w])', re.IGNORECASE)
def parse_retry_delay(response: httpx.Response, fallback: float) -> float:
    # irreducible cflow, using cdg fallback
    # ***<module>.parse_retry_delay: Failure: Compilation Error
    header = response.headers.get('Retry-After')
    if header:
        try:
            return float(header)
        except ValueError:
            pass
        else:
            pass
    m = _RETRY_IN_BODY.search(response.text or '')
    if m:
        return float(m.group(1).replace(',', '.'))
        return fallback
            except Exception as exc:
                    logger.debug('retry delay not parsed from body: %s', exc)
RESPONSE_CLOSE_TIMEOUT_S = 5.0
async def _close_quietly(response: httpx.Response) -> None:
    # irreducible cflow, using cdg fallback
    try:
        await asyncio.wait_for(response.aclose(), timeout=RESPONSE_CLOSE_TIMEOUT_S)
    except (asyncio.TimeoutError, httpx.HTTPError, OSError) as exc:
        logger.warning('closing a response before retry failed: %s', type(exc).__name__)
class SharedRateLimitTransport(httpx.AsyncBaseTransport):
    pass
    def __init__(self, transport: httpx.AsyncBaseTransport, max_retries: int=3, service_name: str='HTTP', initial_delay: float=1.5, retry_status_codes: Tuple[int, ...]=(429, 502, 503, 504), gate: Optional[RequestGate]=None):
        self._gate = gate
        self._transport = transport
        self._max_retries = max_retries
        self._service_name = service_name
        self._initial_delay = initial_delay
        self._retry_status_codes = set(retry_status_codes)
    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        # ***<module>.SharedRateLimitTransport.handle_async_request: Failure: Different control flow
        is_post = request.method.upper() == 'POST'
        retry_net_errors = (httpx.ConnectError, httpx.ConnectTimeout) if is_post else (httpx.ConnectError, httpx.ReadTimeout, httpx.ConnectTimeout)
        retry_statuses = {429} if is_post else self._retry_status_codes
        for attempt in range(self._max_retries + 1):
            if self._gate is not None:
                await self._gate.acquire(priority=is_post)
            try:
                response = await self._transport.handle_async_request(request)
            except retry_net_errors as net_err:
                if attempt < self._max_retries:
                    delay = self._initial_delay * 2 ** attempt
                    logger.warning(f'[{self._service_name}] Network error ({type(net_err).__name__}) on {request.method} {request.url}. Retrying in {delay:.1f}s (attempt {attempt + 1}/{self._max_retries})...')
                    await asyncio.sleep(delay)
                else:
                    raise
            else:
                if response.status_code in retry_statuses and attempt < self._max_retries:
                    fallback = self._initial_delay * 2 ** attempt
                    if self._gate is not None and response.status_code == 429:
                        await response.aread()
                        delay = self._gate.report_rate_limited(parse_retry_delay(response, fallback))
                    else:
                        delay = parse_retry_delay(response, fallback)
                    logger.warning(f'[{self._service_name}] HTTP {response.status_code} on {request.method} {request.url.path}. Retrying in {delay:.1f}s (attempt {attempt + 1}/{self._max_retries})...')
                    await _close_quietly(response)
                    if self._gate is None:
                        await asyncio.sleep(delay)
                    continue
                else:
                    if response.status_code == 429 and self._gate is not None:
                            await response.aread()
                            self._gate.report_rate_limited(parse_retry_delay(response, self._initial_delay * 2 ** attempt))
                    return response
        return response
    async def aclose(self):
        await self._transport.aclose()
NovaRateLimitTransport = SharedRateLimitTransport
class KeepOpenTransport(httpx.AsyncBaseTransport):
    # ***<module>.KeepOpenTransport: Failure: Different bytecode
    async def handle_async_request(self, transport: httpx.AsyncBaseTransport) -> httpx.Response:
        # ***<module>.KeepOpenTransport.__init__, None: Failure: Missing bytecode
        self._transport = transport
        # ***<module>.KeepOpenTransport.handle_async_request: Failure: Different bytecode
        return await self._transport.handle_async_request(request)
        # ***<module>.KeepOpenTransport.aclose, None: Failure: Missing bytecode
        pass
_pools: Dict[asyncio.AbstractEventLoop, Dict[Tuple[Optional[str], int], httpx.AsyncHTTPTransport]] = {}
def pooled_transport(proxy: Optional[str]=None, retries: int=0) -> httpx.AsyncBaseTransport:
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        return httpx.AsyncHTTPTransport(proxy=proxy, retries=retries)
    if loop not in _pools:
        for closed in [lp for lp in _pools if lp.is_closed()]:
            del _pools[closed]
    per_loop = _pools.setdefault(loop, {})
    key = (proxy, retries)
    if key not in per_loop:
        per_loop[key] = httpx.AsyncHTTPTransport(proxy=proxy, retries=retries)
    return KeepOpenTransport(per_loop[key])
_shared_client: Optional[httpx.AsyncClient] = None
def get_shared_client() -> httpx.AsyncClient:
    global _shared_client
    if _shared_client is None or _shared_client.is_closed:
        _shared_client = httpx.AsyncClient(timeout=httpx.Timeout(30.0, connect=10.0), follow_redirects=True, limits=httpx.Limits(max_connections=100, max_keepalive_connections=20))
    return _shared_client
async def close_shared_client() -> None:
    global _shared_client
    if _shared_client is not None and (not _shared_client.is_closed):
            await _shared_client.aclose()
            _shared_client = None