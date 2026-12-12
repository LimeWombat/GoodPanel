# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/api/v1/plugins_rbxcrate.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from __future__ import annotations
import hashlib
import time
from typing import Any, Dict, List, Tuple
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from app.connectors.rbxcrate_client import DEFAULT_RBXCRATE_URL, RbxCrateClient, RbxCrateError
from app.core.i18n import tr
from app.db.session import get_db
from app.plugins import catalog
from app.plugins.robux_rbxcrate import RobuxRbxcratePlugin
router = APIRouter(prefix='/rbxcrate', tags=['plugins'])
PACKS_CACHE_TTL_SECONDS = 60.0
_MAX_CACHE_KEYS = 32
_packs_cache: Dict[str, Tuple[float, Dict[str, Any]]] = {}
def clear_packs_cache() -> None:
    _packs_cache.clear()
def _key_hash(api_key: str) -> str:
    return hashlib.sha256(api_key.encode('utf-8')).hexdigest()
@router.get('/packs')
async def list_packs(db: AsyncSession=Depends(get_db)) -> Dict[str, Any]:
    plugin = catalog.get('robux_rbxcrate')
    if not isinstance(plugin, RobuxRbxcratePlugin) or not plugin.manifest.is_open():
        raise HTTPException(status_code=409, detail=tr('Плагин ещё в разработке'))
    else:
        if not catalog.licensed(plugin):
            raise HTTPException(status_code=409, detail=tr('Сначала купите плагин — кнопка «Купить» на его карточке'))
        else:
            state = await catalog.load(db, plugin)
            api_key = str(state.settings.get('api_key') or '').strip()
            if not api_key:
                raise HTTPException(status_code=400, detail=tr('API-ключ RBXCrate не задан — укажите его в настройках плагина'))
            else:
                now = time.monotonic()
                kh = _key_hash(api_key)
                cached = _packs_cache.get(kh)
                if cached is not None and now - cached[0] < PACKS_CACHE_TTL_SECONDS:
                    return cached[1]
                else:
                    try:
                        avail = await RbxCrateClient(DEFAULT_RBXCRATE_URL, api_key).get_availability()
                    except RbxCrateError as e:
                        raise HTTPException(status_code=502, detail=tr('RBXCrate не отдал список пакетов: {error}', error=e)) from e
                    packs = [{'pack_id': pid, 'name': f"{p['robux']} Robux ({pid})", 'robux': p['robux'], 'nominal_usd': p['nominal_usd'], 'estimated_max_charge': p['max_charge_usd'], 'available': p['available'], 'reasons': p['reasons']} for pid, p in avail['packs'].items()]
                    payload = {'wallet_available': avail['available'], 'packs': packs}
                    for expired in [k for k, (ts, _) in _packs_cache.items() if now - ts >= PACKS_CACHE_TTL_SECONDS]:
                        _packs_cache.pop(expired, None)
                    if len(_packs_cache) >= _MAX_CACHE_KEYS:
                        _packs_cache.clear()
                    _packs_cache[kh] = (now, payload)
                    return payload