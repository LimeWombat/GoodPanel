# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/plati_catalogue_sync.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import asyncio
import logging
import time
from typing import Any, Dict, List, Optional
import httpx
from sqlalchemy import select
from app.core.background import spawn
from app.core.config import settings
from app.core.i18n import tr
from app.services import licence, plati_cataloguer
logger = logging.getLogger(__name__)
_EXPECTED = (RuntimeError, ValueError, OSError, httpx.HTTPError)
MAX_AGE_SECONDS = 86400
RETRY_AFTER_ERROR_SECONDS = 900
TIMEOUT = httpx.Timeout(60.0)
_state: Dict[str, Any] = {'running': False, 'error': '', 'failed_at': 0.0, 'source': ''}
_UNSET = object()
def catalogue_age() -> Optional[float]:
    fetched, version = plati_cataloguer.read_catalogue_meta()
    if fetched is None or version < plati_cataloguer.CATALOGUE_VERSION:
        return None
    else:
        return max(0.0, time.time() - fetched)
def status() -> Dict[str, Any]:
    return {'loading': bool(_state['running']), 'error': str(_state['error']), 'source': str(_state['source'])}
async def fetch_from_hub() -> int:
    key = str(settings.LICENCE_KEY or '').strip()
    if not key:
        raise RuntimeError('no licence key')
    else:
        body = {'key': key, 'install_id': licence.install_id(), 'since': 0.0}
        async with httpx.AsyncClient(timeout=TIMEOUT) as client:
            res = await client.post(f"{settings.HUB_URL.rstrip('/')}/v1/plati/catalogue", json=body)
        if res.status_code != 200:
            raise RuntimeError(f'hub answered {res.status_code}')
        else:
            data = await asyncio.to_thread(res.json)
            rows = data.get('rows')
            if not isinstance(rows, list) or not rows:
                raise RuntimeError('hub has no catalogue yet')
            else:
                version = int(data.get('version') or 1)
                fetched_at = float(data.get('fetched_at') or time.time())
                if version < plati_cataloguer.CATALOGUE_VERSION:
                    def _seed_v1_if_empty() -> None:
                        if not plati_cataloguer.load_catalogue():
                            plati_cataloguer.store_catalogue(rows, fetched_at, version=version)
                    await asyncio.to_thread(_seed_v1_if_empty)
                    raise RuntimeError(f'hub catalogue version {version} is outdated')
                else:
                    await asyncio.to_thread(plati_cataloguer.store_catalogue, rows, fetched_at, version=version)
                    return len(rows)
async def _own_crawl() -> int:
    from app.db.session import async_session_factory
    from app.models.marketplace_account import MarketplaceAccount
    from app.services.order_sync_watcher import OrderSyncWatcher
    async with async_session_factory() as db:
        accounts = list((await db.execute(select(MarketplaceAccount).where(MarketplaceAccount.marketplace == 'digiseller', MarketplaceAccount.is_active.is_(True)))).scalars())
    for account in accounts:
        client = OrderSyncWatcher._plati_client(account)
        if client is not None:
            return await plati_cataloguer.refresh_catalogue(client)
    raise RuntimeError(tr('Подключите аккаунт Plati: каталог загрузится с его ключом'))
async def _run_refresh() -> None:
    # irreducible cflow, using cdg fallback
    # ***<module>._run_refresh: Failure: Compilation Error
    if False:
        pass
    try:
        count = await fetch_from_hub()
        _state['source'] = 'hub'
    except _EXPECTED as hub_error:
        logger.info(f'[PlatiCatalogue] hub not usable ({hub_error}), crawling with the seller\'s key')
        count = await _own_crawl()
        _state['source'] = 'own'
    logger.info(f"[PlatiCatalogue] {count} pages from {_state['source']}")
        _state['running'] = False
        except _EXPECTED as e:
                _state.update(error=str(e) or type(e).__name__, failed_at=time.time())
                logger.warning(f'[PlatiCatalogue] refresh failed: {e!r}')
async def refresh() -> None:
    if _state['running']:
        return
    else:
        _state.update(running=True, error='')
        await _run_refresh()
def _start_refresh() -> None:
    _state.update(running=True, error='')
    coro = _run_refresh()
    try:
        task = spawn(coro, name='plati-catalogue-refresh')
    except Exception:
        coro.close()
        _state['running'] = False
        raise
    if not hasattr(task, 'done') or task.done():
        _state['running'] = False
def ensure_fresh(age: Any=_UNSET) -> None:
    if _state['running']:
        return
    else:
        resolved_age = catalogue_age() if age is _UNSET else age
        if resolved_age is not None and resolved_age < MAX_AGE_SECONDS:
            return
        else:
            if time.time() - float(_state['failed_at']) < RETRY_AFTER_ERROR_SECONDS:
                return
            else:
                _start_refresh()
def force_refresh() -> None:
    _state.update(failed_at=0.0, error='')
    if not _state['running']:
        _start_refresh()