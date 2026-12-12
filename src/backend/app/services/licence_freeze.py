# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/licence_freeze.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

global _fails
global _retry_at
import asyncio
import logging
import random
import time
from typing import Any, Dict, Optional
import httpx
from app.core.background import spawn
from app.core.config import settings
from app.core.i18n import tr
from app.core.shared_transport import get_shared_client
from app.services import freeze_hide, licence
logger = logging.getLogger(__name__)
_lock = asyncio.Lock()
class HubDown(licence.LicenceError):
    pass
async def _call(path: str, body: Dict[str, Any]) -> Dict[str, Any]:
    key = str(settings.LICENCE_KEY or '').strip()
    if not key:
        raise licence.LicenceError(tr('Впишите ключ подписки'))
    else:
        try:
            res = await get_shared_client().post(f"{settings.HUB_URL.rstrip('/')}{path}", json={'key': key, **body}, headers=licence.hub_headers(), timeout=licence.TIMEOUT)
            data = res.json() if res.status_code == 200 else {}
        except (httpx.HTTPError, ValueError) as e:
            logger.warning(f'[Licence] freeze call {path}: {type(e).__name__}')
            raise HubDown(tr('Сервер Sellerist сейчас не ответил — подождите минуту и попробуйте ещё раз.')) from e
        if res.status_code != 200:
            detail = licence._hub_detail(res)
            if res.status_code >= 500 or not detail:
                raise HubDown(detail or tr('Сервер Sellerist ответил {status_code}', status_code=res.status_code))
            else:
                raise licence.LicenceError(detail)
        else:
            if not isinstance(data, dict):
                raise licence.LicenceError(tr('Сервер Sellerist прислал непонятный ответ'))
            else:
                return data
async def _hub_says_thawed() -> bool:
    # irreducible cflow, using cdg fallback
    try:
        return (await _call('/v1/freeze/state', {})).get('status') != 'frozen'
    except (HubDown, licence.LicenceError):
        return False
async def start(days: int, hide_lots: bool=False) -> Dict[str, Any]:
    # irreducible cflow, using cdg fallback
    # ***<module>.start: Failure: Compilation Error
    async with _lock:
        data = await _call('/v1/freeze/start', {'days': int(days), 'hide_lots': bool(hide_lots)})
        until = str(data.get('frozen_until') or '')[:40]
        st = licence._read_state()
        st.pop('token', None)
        st['frozen_until'] = until or 'frozen'
        st['freeze_hide_lots'] = bool(hide_lots)
        licence._write_state(st)
                freeze_hide.kick(True, bool(hide_lots))
                return licence.status()
async def end() -> Dict[str, Any]:
    # irreducible cflow, using cdg fallback
    # ***<module>.end: Failure: Compilation Error
    async with _lock:
        try:
            await _call('/v1/freeze/end', {})
        except HubDown:
            raise
        except licence.LicenceError:
            if not licence._read_state().get('frozen_until') or not await _hub_says_thawed():
                raise
        st = licence._read_state()
        st.pop('frozen_until', None)
        st.pop('freeze_hide_lots', None)
        licence._write_state(st)
                freeze_hide.kick(False, False)
                    return await licence.check_in()
                        except licence.LicenceError as e:
                                logger.warning(f'[Licence] check after the thaw failed: {e}')
                                return licence.status()
CHECK_RETRY_MAX_S = 900
_retry_at = 0.0
_fails = 0
WATCH_EVERY_S = 60
async def sync_once() -> bool:
    # irreducible cflow, using cdg fallback
    global _fails
    global _retry_at
    # ***<module>.sync_once: Failure: Compilation Error
    key = str(settings.LICENCE_KEY or '').strip()
    if not key:
        return False
    else:
        async with _lock:
            data = await _call('/v1/freeze/state', {})
                hub_frozen = data.get('status') == 'frozen'
                freeze_hide.kick(hub_frozen, hub_frozen and bool(data.get('hide_lots')))
                cur = licence._read_state()
                if hub_frozen and cur.get('frozen_until') and (cur.get('freeze_hide_lots') != bool(data.get('hide_lots'))):
                            cur['freeze_hide_lots'] = bool(data.get('hide_lots'))
                            licence._write_state(cur)
                if hub_frozen == bool(licence._read_state().get('frozen_until')):
                    _fails = 0
                    return False
                    if time.monotonic() < _retry_at:
                        return False
                        try:
                            await licence.check_in()
                            _retry_at, _fails = (0.0, 0)
                        except licence.LicenceError as e:
                            logger.info(f'[Licence] check after a freeze change at the hub: {e}')
                            if hub_frozen != bool(licence._read_state().get('frozen_until')):
                                _fails += 1
                                delay = 0 if _fails <= 1 else min(CHECK_RETRY_MAX_S, 60 * 2 ** _fails)
                                _retry_at = time.monotonic() + delay
                except (HubDown, licence.LicenceError):
                        return False
class FreezeWatcher:
    _task: Optional[asyncio.Task[None]] = None
    @classmethod
    def start(cls) -> None:
        if cls._task and (not cls._task.done()):
            return
        else:
            cls._task = spawn(cls._loop(), name='licence-freeze-watch')
    @classmethod
    def stop(cls) -> None:
        if cls._task:
            cls._task.cancel()
            cls._task = None
    @classmethod
    async def _loop(cls) -> None:
        # irreducible cflow, using cdg fallback
        # ***<module>.FreezeWatcher._loop: Failure: Compilation Error
        await asyncio.sleep(random.uniform(10, 30))
            if not str(settings.LICENCE_KEY or '').strip():
                    cls._task = None
                    return
                else:
                    try:
                        before = licence.module_flags()
                        if await sync_once():
                            await licence.apply_modules(before)
                            await licence.apply_shop()
                    except Exception as e:
                        logger.error(f'[Licence] freeze watch crashed: {e}', exc_info=True)
                    await asyncio.sleep(WATCH_EVERY_S + random.uniform(0, 10))