# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/telegram_http.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

global _relay_rest_until
global _bad_fallback_logged
global _direct_rest_until
import asyncio
import logging
import re
import time
from typing import Any, Dict, Optional
import httpx
from app.core.background import spawn
from app.core.config import settings
from app.core.i18n import tr, tr_key
logger = logging.getLogger(__name__)
API_BASE = 'https://api.telegram.org'
RETRY_DELAYS = (1.0, 3.0)
DIRECT_REST_S = 1800.0
_direct_rest_until = 0.0
RELAY_REST_S = 1800.0
_relay_rest_until = 0.0
_TOKEN_RE = re.compile('^\\d{5,}:[A-Za-z0-9_-]{30,}$')
NOT_A_TOKEN = tr_key('Это не токен бота: он выглядит как 123456789:AAF… (длинная строка из @BotFather). Ничего не отправлено.')
def valid_token(token: Optional[str]) -> bool:
    return bool(_TOKEN_RE.match((token or '').strip()))
def _setting(name: str) -> str:
    return str(getattr(settings, name, '') or '').strip().rstrip('/')
_bad_fallback_logged = False
def _fallback() -> str:
    global _bad_fallback_logged
    value = _setting('TELEGRAM_API_BASE_FALLBACK')
    if value and (not value.startswith(('https://', 'http://'))):
        if not _bad_fallback_logged:
            _bad_fallback_logged = True
            logger.error('[TelegramHttp] TELEGRAM_API_BASE_FALLBACK is not an http(s) address; the second relay is off')
        return ''
    else:
        return value
def _first_base() -> str:
    return _setting('TELEGRAM_API_BASE') or API_BASE
def api_base() -> str:
    fallback = _fallback()
    if fallback and time.monotonic() < _relay_rest_until:
        return fallback
    else:
        return _first_base()
def note_relay_answer(resp: httpx.Response, url: str) -> None:
    global _relay_rest_until
    if resp.status_code != 503 or not _fallback() or time.monotonic() < _relay_rest_until:
        return None
    else:
        if not url.startswith(_first_base() + '/'):
            return
        else:
            if 'USAGE_EXCEEDED' in resp.text:
                _relay_rest_until = time.monotonic() + RELAY_REST_S
                logger.warning(f'[TelegramHttp] the relay\'s quota is spent; the second relay for {int(RELAY_REST_S)} s')
def direct_base() -> Optional[str]:
    if api_base() == API_BASE or time.monotonic() < _direct_rest_until:
        return None
    else:
        return API_BASE
def note_direct_failed() -> None:
    global _direct_rest_until
    _direct_rest_until = time.monotonic() + DIRECT_REST_S
    logger.info(f'[TelegramHttp] api.telegram.org did not answer directly; only the relay for {int(DIRECT_REST_S)} s')
def bot_url(token: str, method: str, *, base: Optional[str]=None) -> str:
    return f'{base or api_base()}/bot{token}/{method}'
async def proxy_url() -> Optional[str]:
    raw = str(getattr(settings, 'TELEGRAM_PROXY_ID', '') or '').strip()
    if not raw.isdigit():
        return
    else:
        from app.db.session import async_session_factory
        from app.models.proxy import Proxy
        from app.services.account_proxy import format_proxy
        async with async_session_factory() as db:
            return format_proxy(await db.get(Proxy, int(raw)))
_proxy_clients: Dict[str, httpx.AsyncClient] = {}
def _client_for(url: str) -> httpx.AsyncClient:
    # ***<module>._client_for: Failure: Different control flow
    client = _proxy_clients.get(url)
    if client is not None and client.is_closed:
        for old_url, old in list(_proxy_clients.items()):
            if old_url != url:
                _proxy_clients.pop(old_url, None)
                spawn(old.aclose(), name='telegram-close-old-proxy-client')
        client = httpx.AsyncClient(proxy=url, timeout=httpx.Timeout(30.0, connect=10.0), follow_redirects=False, limits=httpx.Limits(max_connections=10, max_keepalive_connections=4))
        _proxy_clients[url] = client
    return client
async def pick_client(direct: httpx.AsyncClient) -> httpx.AsyncClient:
    url = await proxy_url()
    return _client_for(url) if url else direct
async def close_proxy_clients() -> None:
    clients = list(_proxy_clients.values())
    _proxy_clients.clear()
    for c in clients:
        await c.aclose()
def plain_net_error(exc: BaseException) -> str:
    if isinstance(exc, ImportError):
        return tr('Прокси socks5 не поддерживается на этом сервере: выберите прокси http или обратитесь в поддержку')
    else:
        proxied = bool(_proxy_clients)
        if isinstance(exc, (httpx.ConnectTimeout, httpx.ReadTimeout, httpx.PoolTimeout)):
            base = tr('Сервер не дождался ответа от Telegram (таймаут).')
        else:
            if isinstance(exc, httpx.ProxyError):
                return tr('Прокси для бота не отвечает или не принял логин и пароль: проверьте его в «Прокси для бота».')
            else:
                if isinstance(exc, httpx.ConnectError):
                    base = tr('Сервер не смог соединиться с Telegram.')
                else:
                    base = tr('Сбой связи с Telegram ({type_name}).', type_name=type(exc).__name__)
        hint = tr(' Проверьте прокси для бота.') if proxied else tr(' Хостинг может блокировать Telegram — выберите прокси в поле «Прокси для бота».')
        return base + hint
async def post(token: str, method: str, payload: Optional[Dict[str, Any]]=None, *, direct: httpx.AsyncClient, timeout: float=10.0, retry: bool=True) -> httpx.Response:
    delays = RETRY_DELAYS if retry else ()
    for attempt in range(len(delays) + 1):
        base = direct_base() if delays and attempt == len(delays) else None
        url = bot_url(token, method, base=base)
        try:
            client = await pick_client(direct)
            extra = {'follow_redirects': False} if isinstance(client, httpx.AsyncClient) else {}
            resp = await client.post(url, json=payload or {}, timeout=timeout, **extra)
        except Exception as e:
            if base and isinstance(e, httpx.TransportError):
                    note_direct_failed()
            if attempt >= len(delays):
                raise
            else:
                logger.warning(f'[TelegramHttp] {method} failed ({type(e).__name__}); retry {attempt + 1}/{len(delays)}')
        else:
            if base is None:
                note_relay_answer(resp, url)
            if resp.status_code != 429 and resp.status_code < 500 or attempt >= len(delays):
                return resp
            else:
                logger.warning(f'[TelegramHttp] {method} HTTP {resp.status_code}; retry {attempt + 1}/{len(delays)}')
        await asyncio.sleep(delays[attempt])
    raise RuntimeError('unreachable')