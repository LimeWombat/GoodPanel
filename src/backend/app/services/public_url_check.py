# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/public_url_check.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from __future__ import annotations
import asyncio
import ipaddress
import secrets
import time
from typing import Dict
from urllib.parse import urlsplit
import httpx
from app.core.bounded_cache import set_bounded
from app.core.config import settings
from app.core.i18n import tr
from app.core.net_safety import get_pinned_async_client, validate_public_https_url
PROBE_PATH = '/webhooks/panel-probe'
PROBE_TTL_SECONDS = 120.0
PROBE_TOTAL_SECONDS = 10.0
PROBE_MAX_BYTES = 4096
_pending: Dict[str, float] = {}
class PublicUrlError(ValueError):
    pass
def normalize(raw: str) -> str:
    return (raw or '').strip().rstrip('/').lower()
def validate_format(raw: str) -> str:
    cleaned = normalize(raw)
    if not cleaned:
        raise PublicUrlError(tr('Адрес панели нельзя оставить пустым: он попадает в формы выдачи лотов Plati и ссылки бота, без него покупатель не получит товар'))
    else:
        shape = tr('Укажите адрес панели вида https://panel.example.com: https, доменное имя, без пути и параметров')
        if any((ch.isspace() for ch in cleaned)):
            raise PublicUrlError(shape)
        else:
            parsed = urlsplit(cleaned)
            if parsed.path or parsed.query or parsed.fragment or parsed.username or parsed.password:
                raise PublicUrlError(shape)
            else:
                way_out = tr('Без домена вебхуки не настроить: установите панель с доменом (install.sh --domain panel.example.com, A-запись домена должна вести на сервер) или впишите PUBLIC_URL=https://ваш-домен в файл .env на сервере панели и перезапустите её')
                if parsed.scheme == 'http':
                    raise PublicUrlError(tr('Адрес начинается с http://, а панель принимает только https://. {way_out}', way_out=way_out))
                else:
                    try:
                        ipaddress.ip_address((parsed.hostname or '').split('%', 1)[0])
                    except ValueError:
                        pass
                    else:
                        raise PublicUrlError(tr('Нужно доменное имя, а не IP-адрес. {way_out}', way_out=way_out))
                    try:
                        host, _port = validate_public_https_url(cleaned, err_cls=PublicUrlError)
                    except PublicUrlError as err:
                        raise PublicUrlError(shape) from err
                    if '.' not in host:
                        raise PublicUrlError(shape)
                    else:
                        return cleaned
def new_probe() -> str:
    nonce = secrets.token_urlsafe(24)
    set_bounded(_pending, nonce, time.time() + PROBE_TTL_SECONDS, 64)
    return nonce
def consume_probe(nonce: str) -> bool:
    expires = _pending.pop(nonce, None)
    return expires is not None and expires >= time.time()
async def fetch_probe(url: str) -> httpx.Response:
    # ***<module>.fetch_probe: Failure: Different bytecode
    async def read() -> httpx.Response:
        # irreducible cflow, using cdg fallback
        # ***<module>.fetch_probe.read: Failure: Compilation Error
        async with get_pinned_async_client().stream('GET', url, timeout=httpx.Timeout(6.0, connect=4.0)) as res:
            body = b''
            async for chunk in res.aiter_bytes():
                    body += chunk
                    if len(body) >= PROBE_MAX_BYTES:
                        break
                            return httpx.Response(res.status_code, content=body[:PROBE_MAX_BYTES])
    try:
        return await asyncio.wait_for(read(), PROBE_TOTAL_SECONDS)
    except asyncio.TimeoutError as err:
        raise httpx.ReadTimeout('the probe took too long') from err
async def verify_reaches_this_panel(base: str) -> None:
    nonce = new_probe()
    url = f'{base}{settings.API_V1_STR}{PROBE_PATH}/{nonce}'
    unreachable = tr('Адрес {url} не отвечает как эта панель. Проверьте написание и что домен ведёт на сервер панели по https. Если сервер стоит за домашним роутером (NAT) и не видит сам себя по этому адресу, или перед ним прокси, который режет /api/v1/webhooks/, впишите PUBLIC_URL вручную в файл .env на сервере панели (install.sh --domain делает то же) и перезапустите панель', url=base)
    try:
        res = await fetch_probe(url)
        body = res.json() if res.status_code == 200 else None
    except (httpx.HTTPError, ValueError):
        _pending.pop(nonce, None)
        raise PublicUrlError(unreachable) from None
    _pending.pop(nonce, None)
    if not isinstance(body, dict) or body.get('probe') != nonce:
        raise PublicUrlError(unreachable)