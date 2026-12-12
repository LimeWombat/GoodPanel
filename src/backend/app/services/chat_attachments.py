# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/chat_attachments.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import asyncio
import hashlib
import hmac
import ipaddress
import json
import logging
import os
import socket
from pathlib import Path
from typing import Any, Dict, List, Optional
from urllib.parse import parse_qs, urljoin, urlsplit
import httpx
from app.core.config import settings
from app.core.net_safety import get_pinned_async_client
logger = logging.getLogger(__name__)
LOCAL_PREFIX = '/static/chat/'
IMAGE_PLACEHOLDER = '[Изображение]'
MAX_IMAGE_BYTES = 10485760
DOWNLOAD_TIMEOUT = 8.0
_EXPIRING_KEYS = {'x-amz-signature', 'x-amz-expires', 'expires', 'signature'}
_EXPIRING_HOSTS = {'storage.yandexcloud.net'}
_EXTENSIONS = ('.png', '.jpg', '.jpeg', '.webp', '.gif')
_MAX_REDIRECTS = 3
_STREAM_CHUNK_BYTES = 65536
_REDIRECT_STATUSES = {301, 302, 303, 307, 308}
def _item(value: Any) -> Optional[Dict[str, str]]:
    if isinstance(value, dict):
        url = str(value.get('url') or value.get('preview') or '').strip()
        if not url:
            return
        else:
            item = {'url': url, 'preview': str(value.get('preview') or url).strip()}
            if isinstance(value.get('sent_key'), str) and value['sent_key']:
                    item['sent_key'] = value['sent_key']
            return item
    else:
        if isinstance(value, str) and value.strip():
            return {'url': value.strip(), 'preview': value.strip()}
        else:
            return None
def parse_attachments(raw: Any) -> List[Dict[str, str]]:
    if not raw:
        return []
    else:
        value = raw
        if isinstance(raw, str):
            text = raw.strip()
            if not text:
                return []
            try:
                value = json.loads(text)
            except ValueError:
                value = [part for part in text.replace('\n', ';').split(';')]
        if isinstance(value, (str, dict)):
            value = [value]
        if not isinstance(value, list):
            return []
        else:
            items = []
            for v in value:
                it = _item(v)
                if it:
                    items.append(it)
            return items
def dump_attachments(items: List[Dict[str, str]]) -> Optional[str]:
    return json.dumps(items, ensure_ascii=False) if items else None
def normalize_attachments(raw: Any) -> Optional[str]:
    return dump_attachments(parse_attachments(raw))
def is_local(url: str) -> bool:
    return str(url or '').startswith('/static/')
def link_expires(url: str) -> bool:
    try:
        parts = urlsplit(str(url or ''))
    except ValueError:
        return False
    if parts.scheme != 'https' or not parts.hostname:
        return False
    else:
        if parts.hostname.lower() in _EXPIRING_HOSTS:
            return True
        else:
            keys = {k.lower() for k in parse_qs(parts.query)}
            return bool(keys & _EXPIRING_KEYS)
def _public_host(host: str) -> bool:
    host = host.lower()
    if host == 'localhost' or host.endswith('.localhost') or '.' not in host:
        return False
    else:
        try:
            ipaddress.ip_address(host)
        except ValueError:
            return True
        return False
def _is_global_ip(addr: str) -> bool:
    try:
        ip = ipaddress.ip_address(addr.split('%', 1)[0])
    except ValueError:
        return False
    if isinstance(ip, ipaddress.IPv6Address):
        if ip.ipv4_mapped is not None:
            ip = ip.ipv4_mapped
        else:
            if ip.sixtofour is not None:
                ip = ip.sixtofour
    return bool(ip.is_global and (not (ip.is_loopback or ip.is_private or ip.is_link_local or ip.is_reserved or ip.is_multicast or ip.is_unspecified)))
def get_shared_client() -> httpx.AsyncClient:
    return get_pinned_async_client()
async def _resolves_public(host: str, port: int=443) -> bool:
    if not _public_host(host):
        return False
    else:
        try:
            infos = await asyncio.to_thread(socket.getaddrinfo, host, port, 0, socket.SOCK_STREAM)
        except OSError:
            return False
        return bool(infos) and all((_is_global_ip(str(info[4][0])) for info in infos))
async def _fetch_public_image(url: str) -> bytes:
    # irreducible cflow, using cdg fallback
    # ***<module>._fetch_public_image: Failure: Compilation Error
    client = get_shared_client()
    current_url = url
    for _ in range(_MAX_REDIRECTS + 1):
            current_parts = urlsplit(current_url)
            current_host = current_parts.hostname or ''
            async with client.stream('GET', current_url, timeout=DOWNLOAD_TIMEOUT, follow_redirects=False) as res:
                if res.status_code in _REDIRECT_STATUSES:
                    loc = res.headers.get('location')
                    if not loc:
                        logger.info(f'[ChatAttachments] redirect without location ({current_host})')
                        return b''
                        next_url = urljoin(current_url, loc)
                            next_parts = urlsplit(next_url)
                            next_port = next_parts.port or 443
                                if next_parts.scheme != 'https' or not next_parts.hostname or (not await _resolves_public(next_parts.hostname, next_port)):
                                    logger.info(f'[ChatAttachments] unsafe redirect blocked ({current_host} -> {next_parts.hostname})')
                                    return b''
                                    current_url = next_url
                    if res.status_code != 200:
                        logger.info(f'[ChatAttachments] picture not stored ({current_host}): HTTP {res.status_code}')
                        return b''
                        raw_len = res.headers.get('content-length')
                        if raw_len is not None:
                            if int(raw_len) > MAX_IMAGE_BYTES:
                                logger.info(f'[ChatAttachments] picture too large ({current_host}): {raw_len} bytes')
                                    return b''
                                    buf = bytearray()
                                    async for chunk in res.aiter_bytes(_STREAM_CHUNK_BYTES):
                                            if len(buf) + len(chunk) > MAX_IMAGE_BYTES:
                                                logger.info(f'[ChatAttachments] picture exceeded {MAX_IMAGE_BYTES} bytes ({current_host})')
                                                return b''
                                                buf.extend(chunk)
            logger.info(f'[ChatAttachments] too many redirects ({urlsplit(url).hostname})')
            return b''
                                except ValueError:
                                    logger.info(f'[ChatAttachments] malformed redirect blocked ({current_host})')
                                        return b''
                                    except ValueError:
                                            pass
                                            return bytes(buf)
def _image_ext(data: bytes) -> Optional[str]:
    if data.startswith(b'\x89PNG\r\n\x1a\n'):
        return '.png'
    else:
        if data.startswith(b'\xff\xd8\xff'):
            return '.jpg'
        else:
            if data.startswith(b'RIFF') and b'WEBP' in data[:16]:
                return '.webp'
            else:
                if data.startswith((b'GIF87a', b'GIF89a')):
                    return '.gif'
def _stem(url: str) -> str:
    parts = urlsplit(url)
    key = settings.SECRET_KEY.encode()
    return 'mp_' + hmac.new(key, f'{parts.hostname}{parts.path}'.encode(), hashlib.sha256).hexdigest()[:32]
def _existing_copy(chat_dir: str, stem: str) -> Optional[str]:
    for ext in _EXTENSIONS:
        if os.path.exists(os.path.join(chat_dir, stem + ext)):
            return stem + ext
async def localize_image(url: str) -> Optional[str]:
    # irreducible cflow, using cdg fallback
    try:
        parts = urlsplit(url)
        port = parts.port or 443
    except ValueError:
        return
    if parts.scheme != 'https' or not parts.hostname or (not await _resolves_public(parts.hostname, port)):
        return None
    else:
        chat_dir = os.path.join(settings.UPLOADS_DIR, 'chat')
        stem = _stem(url)
        found = await asyncio.to_thread(_existing_copy, chat_dir, stem)
        if found:
            return LOCAL_PREFIX + found
        else:
            try:
                data = await _fetch_public_image(url)
            except (httpx.HTTPError, OSError, ValueError) as e:
                logger.info(f'[ChatAttachments] picture not fetched ({parts.hostname}): {e}')
                return
            ext = _image_ext(data) if 0 < len(data) <= MAX_IMAGE_BYTES else None
            if not ext:
                if data:
                    logger.info(f'[ChatAttachments] picture not stored ({parts.hostname}): unsupported format, {len(data)} bytes')
                return None
            else:
                name = stem + ext
                def _write() -> None:
                    os.makedirs(chat_dir, exist_ok=True)
                    tmp = Path(chat_dir) / f'.{name}.part'
                    tmp.write_bytes(data)
                    os.replace(tmp, Path(chat_dir) / name)
                try:
                    await asyncio.to_thread(_write)
                except OSError as e:
                    logger.warning(f'[ChatAttachments] picture not written: {e}')
                    return
                return LOCAL_PREFIX + name
async def localize_attachments(raw: Any) -> Optional[str]:
    items = parse_attachments(raw)
    for it in items:
        if not link_expires(it['url']):
            continue
        else:
            local = await localize_image(it['url'])
            if local:
                it['url'] = local
                it['preview'] = local
    return dump_attachments(items)
def replaces_attachments(stored: Any, fresh: Optional[str]) -> bool:
    if not fresh or fresh == stored:
        return False
    else:
        old, new = (parse_attachments(stored), parse_attachments(fresh))
        if not new:
            return False
        else:
            return sum((is_local(a['url']) for a in new)) >= sum((is_local(a['url']) for a in old))