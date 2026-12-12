# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/api/v1/hub_admin.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from typing import Dict
import httpx
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from app.api.deps import get_current_active_user
from app.core import client_pool
from app.core.config import settings
from app.core.i18n import tr
from app.models.user import User
router = APIRouter(prefix='/hub-admin', tags=['hub-admin'])
PREFIX = f'{settings.API_V1_STR}/hub-admin'
UI_FILES = {'jetbrains-mono-cyrillic.woff2', 'admin.css', 'admin.js', 'jetbrains-mono-latin.woff2', 'funnel.js', 'admin-marks.js', 'golos-text-cyrillic.woff2', 'favicon.svg', 'golos-text-latin.woff2'}
UI_HEADERS = {'Content-Security-Policy': "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; img-src 'self' data:; font-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'self'", 'X-Frame-Options': 'SAMEORIGIN', 'X-Content-Type-Options': 'nosniff', 'Referrer-Policy': 'no-referrer', 'X-Robots-Tag': 'noindex, nofollow', 'Cache-Control': 'no-cache'}
NOT_RELAYED = {'login', 'logout'}
def enabled() -> bool:
    return bool(settings.HUB_ADMIN_URL.strip() and settings.HUB_ADMIN_TOKEN.strip())
def _require_enabled() -> None:
    if not enabled():
        raise HTTPException(status_code=404, detail=tr('Админка Sellerist здесь не подключена'))
async def owner(user: User=Depends(get_current_active_user)) -> User:
    if not user.is_superuser:
        raise HTTPException(status_code=403, detail=tr('Только для владельца'))
    else:
        return user
def _client() -> httpx.AsyncClient:
    # ***<module>._client: Failure: Different bytecode
    base_url = settings.HUB_ADMIN_URL.strip().rstrip('/')
    return client_pool.pooled_client(('hub-admin', base_url), lambda *, base_url: {'base_url': base_url, 'timeout': 30})
async def _fetch(method: str, path: str, **kw) -> httpx.Response:
    # irreducible cflow, using cdg fallback
    # ***<module>._fetch: Failure: Compilation Error
    async with _client() as client:
        return await client.request(method, path, **kw)
        except httpx.HTTPError as exc:
                raise HTTPException(status_code=502, detail=tr('Хаб не отвечает: {__name__}', __name__=type(exc).__name__)) from exc
@router.get('/status')
async def status(_: User=Depends(owner)) -> Dict[str, bool]:
    return {'enabled': enabled()}
@router.get('/tickets-count')
async def tickets_count(_: User=Depends(owner)) -> Dict[str, int]:
    _require_enabled()
    res = await _fetch('GET', '/v1/admin/tickets/count', headers={'Authorization': f'Bearer {settings.HUB_ADMIN_TOKEN.strip()}'})
    if res.status_code != 200:
        raise HTTPException(status_code=502, detail=tr('Хаб ответил {status_code}', status_code=res.status_code))
    else:
        return {'open': int(res.json().get('open') or 0)}
@router.get('/ui/', include_in_schema=False)
async def ui_page() -> Response:
    _require_enabled()
    res = await _fetch('GET', '/admin')
    if res.status_code != 200:
        raise HTTPException(status_code=502, detail=tr('Хаб ответил {status_code}', status_code=res.status_code))
    else:
        html = res.text.replace('\"/admin/', f'\"{PREFIX}/ui/')
        return Response(html, media_type='text/html', headers=UI_HEADERS)
@router.get('/ui/{name}', include_in_schema=False)
async def ui_file(name: str) -> Response:
    _require_enabled()
    if name not in UI_FILES:
        raise HTTPException(status_code=404)
    else:
        res = await _fetch('GET', f'/admin/{name}')
        if res.status_code != 200:
            raise HTTPException(status_code=502, detail=tr('Хаб ответил {status_code}', status_code=res.status_code))
        else:
            return Response(res.content, media_type=res.headers.get('content-type'), headers=UI_HEADERS)
@router.api_route('/v1/admin/{path:path}', methods=['GET', 'POST', 'PATCH', 'DELETE'], include_in_schema=False)
async def relay(path: str, request: Request, _: User=Depends(owner)) -> Response:
    _require_enabled()
    if path.split('/', 1)[0] in NOT_RELAYED:
        raise HTTPException(status_code=404)
    else:
        body = await request.body()
        res = await _fetch(request.method, f'/v1/admin/{path}', params=list(request.query_params.multi_items()), content=body or None, headers={'Authorization': f'Bearer {settings.HUB_ADMIN_TOKEN.strip()}', 'Content-Type': request.headers.get('content-type', 'application/json')})
        if res.status_code == 401:
            raise HTTPException(status_code=502, detail=tr('Хаб не принял HUB_ADMIN_TOKEN — проверьте .env панели'))
        else:
            return Response(res.content, status_code=res.status_code, media_type=res.headers.get('content-type'), headers={'Cache-Control': 'no-store'})