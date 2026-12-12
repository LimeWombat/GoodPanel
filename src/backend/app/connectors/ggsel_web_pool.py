# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/connectors/ggsel_web_pool.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import hashlib
import logging
from typing import Any, Callable, Dict, Hashable, Optional, Tuple
import httpx
from app.core import ggsel_pace
from app.core.client_pool import pooled_client, retire
logger = logging.getLogger(__name__)
USER_AGENT = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/153.0.0.0 Safari/537.36'
RETIRE_AFTER_S = 900
_in_use: Dict[Tuple[str, Optional[str]], Hashable] = {}
def web_client(cabinet: str, proxy: Optional[str], cookies: str, make: Callable[[], Dict[str, Any]]) -> httpx.AsyncClient:
    key = ('ggsel-web', cabinet, proxy, hashlib.sha256((cookies or '').encode()).hexdigest()[:16])
    old = _in_use.get((cabinet, proxy))
    if old is not None and old != key:
            retire(old, RETIRE_AFTER_S)
    _in_use[cabinet, proxy] = key
    return pooled_client(key, make)
def web_client_for(client: Any) -> httpx.AsyncClient:
    headers = {'Accept': 'application/json', 'Accept-Language': 'ru,en;q=0.9', 'User-Agent': USER_AGENT, 'Referer': 'https://seller.ggsel.com/'}
    if client.cookies:
        headers['Cookie'] = client.cookies
    gate = client._gate()
    async def _pace(request: httpx.Request) -> None:
        await gate.acquire(priority=request.method.upper() == 'POST')
    async def _note_429(response: httpx.Response) -> None:
        if response.status_code == 429:
            from app.core.shared_transport import parse_retry_delay
            await response.aread()
            pause = gate.report_rate_limited(parse_retry_delay(response, ggsel_pace.RATE_LIMIT_FALLBACK_SECONDS))
            logger.warning(f'[GGsel web] HTTP 429 on {response.request.url.path}: cabinet paused {pause:.0f}s')
    return web_client(f'seller:{client.seller_id}' if client.seller_id else ggsel_pace.cabinet_key(client.api_key, client.cookies), client.proxy, client.cookies, lambda ggsel_pace: {'headers': headers, 'proxy': client.proxy, 'timeout': 25.0, 'event_hooks': {'request': [_pace], 'response': [_note_429]}})