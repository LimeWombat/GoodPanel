# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/funnel_steps.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

global _done
import asyncio
import json
import logging
import re
import threading
from pathlib import Path
from typing import Any, Dict, Optional, Set
import httpx
from app.core import background
from app.core.config import settings
from app.core.shared_transport import get_shared_client
logger = logging.getLogger(__name__)
STEPS = ('key_ok', 'marketplace_connected', 'first_lot', 'first_delivery')
TIMEOUT = httpx.Timeout(3.0)
_INSTALL_ID = re.compile('^[A-Za-z0-9_-]{8,64}$')
_done: Optional[Set[str]] = None
_busy: Set[str] = set()
_save_lock = threading.Lock()
def _file() -> Path:
    return Path(settings.DATA_DIR) / 'funnel_steps.json'
def _load() -> Set[str]:
    try:
        data = json.loads(_file().read_text(encoding='utf-8'))
        if isinstance(data, dict):
            return {s for s in data.get('sent', []) if s in STEPS}
        else:
            return set()
    except (OSError, ValueError):
        return set()
def _save() -> None:
    with _save_lock:
        path = _file()
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(path.name + '.tmp')
        tmp.write_text(json.dumps({'sent': sorted(_done or ())}), encoding='utf-8')
        tmp.replace(path)
def _body(step: str) -> Optional[Dict[str, Any]]:
    from app.services import licence
    edition = str(settings.EDITION or '')
    if edition not in ['windows', 'docker']:
        return
    else:
        install_id = licence.install_id()
        if not _INSTALL_ID.match(install_id):
            return
        else:
            return {'install_id': install_id, 'step': step, 'edition': edition, 'version': str(settings.PANEL_VERSION or '')[:40]}
async def _post(step: str) -> bool:
    body = _body(step)
    if body is None:
        return False
    else:
        try:
            res = await get_shared_client().post(f"{settings.HUB_URL.rstrip('/')}/v1/funnel/step", json=body, timeout=TIMEOUT)
        except httpx.HTTPError as e:
            logger.info(f'[Funnel] {step}: hub unreachable ({type(e).__name__}), will retry at the next event')
            return False
        return res.status_code in (200, 422)
async def _send(step: str) -> None:
    # irreducible cflow, using cdg fallback
    global _done
    # ***<module>._send: Failure: Different control flow
    if _done is None:
        _done = await asyncio.to_thread(_load)
    if step in _done:
        _busy.discard(step)
        if await _post(step):
            _done.add(step)
            await asyncio.to_thread(_save)
def report(step: str) -> None:
    # irreducible cflow, using cdg fallback
    # ***<module>.report: Failure: Compilation Error
    if step not in STEPS or step in _busy or (_done is not None and step in _done):
        return
                if str(settings.EDITION or '') not in ('windows', 'docker'):
                    return
                    asyncio.get_running_loop()
                    _busy.add(step)
                    background.spawn(_send(step), name=f'funnel-{step}')
                except RuntimeError:
                        return
                    except Exception:
                        _busy.discard(step)
                        logger.debug('[Funnel] report failed', exc_info=True)
                        pass
def _reset_for_tests(keep_file: bool=False) -> None:
    global _done
    _done = None
    _busy.clear()
    if not keep_file:
        try:
            _file().unlink()
        except OSError:
            return None