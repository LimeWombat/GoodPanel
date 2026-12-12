# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/media_proxy_guard.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from __future__ import annotations
import logging
from urllib.parse import urlparse
import httpx
from fastapi import HTTPException
from fastapi.responses import Response
from app.core import shared_transport
from app.core.i18n import tr
logger = logging.getLogger(__name__)
NOVA_MEDIA_PREFIX = '/api/v2/media/'
ALLOWED_MEDIA_TYPES = frozenset({'image/png', 'image/webp', 'image/gif', 'image/avif', 'image/jpeg'})
MAX_MEDIA_BYTES = 10485760
async def fetch_nova_media(url: str) -> Response:
    # irreducible cflow, using cdg fallback
    # ***<module>.fetch_nova_media: Failure: Compilation Error
    parsed = urlparse(url)
    if parsed.scheme != 'https' or parsed.netloc != 'nova-gifts.com' or (not parsed.path.startswith(NOVA_MEDIA_PREFIX)) or ('..' in parsed.path):
        raise HTTPException(status_code=400, detail=tr('Можно показывать только картинки Nova Gifts.'))
        client = shared_transport.get_shared_client()
        async with client.stream('GET', url, timeout=10.0, follow_redirects=False) as resp:
            if resp.status_code != 200:
                raise HTTPException(status_code=502, detail=tr('Картинку загрузить не удалось (HTTP {status_code})', status_code=resp.status_code))
            else:
                raw_ct = resp.headers.get('content-type', 'image/webp')
                mime = raw_ct.split(';', 1)[0].strip().lower()
                if mime not in ALLOWED_MEDIA_TYPES:
                    raise HTTPException(status_code=502, detail=tr('Это не картинка.'))
                else:
                    raw_len = resp.headers.get('content-length')
                    if raw_len and raw_len.isdigit() and (int(raw_len) > MAX_MEDIA_BYTES):
                        raise HTTPException(status_code=502, detail=tr('Картинка слишком большая.'))
                    else:
                        chunks = []
                        total = 0
                        async for chunk in resp.aiter_bytes():
                            total += len(chunk)
                            if total > MAX_MEDIA_BYTES:
                                raise HTTPException(status_code=502, detail=tr('Картинка слишком большая.'))
                            else:
                                chunks.append(chunk)
                        body = b''.join(chunks)
                        return Response(content=body, media_type=mime, headers={'Cache-Control': 'public, max-age=86400', 'Cross-Origin-Resource-Policy': 'cross-origin', 'Content-Security-Policy': "default-src 'none'; sandbox", 'X-Content-Type-Options': 'nosniff'})
            except HTTPException:
                raise
                except httpx.HTTPError as e:
                        logger.warning('[MediaProxy] Upstream error fetching Nova media: %s', type(e).__name__, exc_info=True)
                        raise HTTPException(status_code=502, detail=tr('Не удалось загрузить картинку.')) from e