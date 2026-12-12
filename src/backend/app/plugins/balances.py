# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/plugins/balances.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from __future__ import annotations
import asyncio
import hashlib
import logging
import time
from datetime import datetime, timezone
from typing import Any, Awaitable, Callable, Dict, List, Tuple
import httpx
from sqlalchemy.ext.asyncio import AsyncSession
from app.connectors.boost_supplier_client import BoostSupplierRefused, BoostSupplierUnknown
from app.connectors.kosell_client import KosellError
from app.connectors.rbxcrate_client import RbxCrateError, RbxCrateRefused
from app.connectors.smm_panel import SmmPanelRefused, SmmPanelUnknown
from app.core.i18n import tr
from app.plugins import catalog
from app.plugins.seller import SellerPlugin
from app.plugins.smm_panels import panels_of
logger = logging.getLogger(__name__)
TTL = 300.0
FAIL_TTL = 60.0
MIN_REFRESH_GAP = 10.0
TIMEOUT = 8.0
MAX_CACHED = 32
Item = Dict[str, Any]
Reader = Callable[[Any, Dict[str, Any]], Awaitable[List[Item]]]
_FAILS = (KosellError, RbxCrateError, BoostSupplierRefused, BoostSupplierUnknown, SmmPanelRefused, SmmPanelUnknown, httpx.HTTPError, asyncio.TimeoutError, OSError, ValueError, TypeError, KeyError)
_REFUSED = (RbxCrateRefused, BoostSupplierRefused, SmmPanelRefused)
_cache: Dict[str, Tuple[float, str, Dict[str, Any]]] = {}
def _now() -> float:
    return time.monotonic()
def reset() -> None:
    _cache.clear()
def _error_text(exc: BaseException) -> str:
    if isinstance(exc, _REFUSED) or (isinstance(exc, KosellError) and (exc.code == 'invalid_api_key' or exc.status in (401, 403))):
        return tr('сервис не принял ключ — проверьте его в настройках')
    else:
        if isinstance(exc, KosellError) and exc.status == 429:
            return tr('сервис просит не спрашивать так часто, попробуйте позже')
        else:
            return tr('сервис не ответил, попробуйте позже')
async def _kosell(plugin: Any, settings: Dict[str, Any]) -> List[Item]:
    got = await plugin._client(settings).balance()
    return [{'label': '', 'amount': float(got['balance_rub']), 'currency': 'RUB', 'error': None}]
async def _supplier(plugin: Any, settings: Dict[str, Any]) -> List[Item]:
    got = await plugin._client(settings).get_balance()
    return [{'label': '', 'amount': float(got['balance']), 'currency': str(got['currency']).upper(), 'error': None}]
async def _one_panel(plugin: Any, settings: Dict[str, Any], panel: Any) -> Item:
    # irreducible cflow, using cdg fallback
    # ***<module>._one_panel: Failure: Compilation Error
    host = panel.url.split('//')[(-1)].split('/')[0]
        got = await plugin.client_of(settings, panel).balance()
        return {'label': host, 'amount': float(got['balance']), 'currency': str(got['currency']), 'error': None}
            except _FAILS as e:
                    logger.warning(f'[Plugins] balance of panel {panel.id} not read: {e}')
                    return {'label': host, 'amount': None, 'currency': None, 'error': _error_text(e)}
                except Exception as e:
                        logger.warning(f'[Plugins] unexpected error reading balance of panel {panel.id}: {e}', exc_info=True)
                        return {'label': host, 'amount': None, 'currency': None, 'error': _error_text(e)}
async def _smm(plugin: Any, settings: Dict[str, Any]) -> List[Item]:
    return list(await asyncio.gather(*[_one_panel(plugin, settings, p) for p in panels_of(settings).values()]))
READERS: Dict[str, Reader] = {'kosell_rent': _kosell, 'robux_rbxcrate': _supplier, 'discord_boosts': _supplier, 'smm': _smm}
def _filled(plugin: SellerPlugin, settings: Dict[str, Any]) -> bool:
    if plugin.manifest.id == 'smm':
        return bool(panels_of(settings))
    else:
        return all((str(settings.get(f.key) or '').strip() for f in plugin.manifest.settings if f.required))
def _account(settings: Dict[str, Any]) -> str:
    raw = '|'.join((f'{k}={settings[k]}' for k in sorted(settings) if k.endswith(('_key', '_url'))))
    return hashlib.sha256(raw.encode()).hexdigest()[:16]
def _stamp() -> str:
    return datetime.now(timezone.utc).isoformat(timespec='seconds')
def _entry(items: List[Item]) -> Dict[str, Any]:
    if len(items) <= 1:
        item = items[0] if items else {'error': tr('сервис не ответил, попробуйте позже')}
        if item.get('error'):
            return {'checked_at': _stamp(), 'error': item['error']}
        else:
            return {'checked_at': _stamp(), 'amount': item['amount'], 'currency': item['currency']}
    else:
        out = {'checked_at': _stamp(), 'items': items}
        if all((i['error'] for i in items)):
            out['error'] = items[0]['error']
        return out
async def _read(plugin: SellerPlugin, settings: Dict[str, Any]) -> Dict[str, Any]:
    # irreducible cflow, using cdg fallback
    # ***<module>._read: Failure: Compilation Error
    items = await asyncio.wait_for(READERS[plugin.manifest.id](plugin, settings), TIMEOUT)
        return _entry(items)
        except _FAILS as e:
                logger.warning(f'[Plugins] balance of «{plugin.manifest.id}» not read: {e}')
                return {'checked_at': _stamp(), 'error': _error_text(e)}
            except Exception as e:
                    logger.warning(f'[Plugins] unexpected error reading balance of «{plugin.manifest.id}»: {e}', exc_info=True)
                    return {'checked_at': _stamp(), 'error': _error_text(e)}
def _remember(pid: str, account: str, answer: Dict[str, Any], now: float) -> None:
    for old in [k for k, v in _cache.items() if now - v[0] >= TTL]:
        _cache.pop(old, None)
    if len(_cache) >= MAX_CACHED:
        _cache.pop(next(iter(_cache)), None)
    _cache[pid] = (now, account, answer)
async def collect(db: AsyncSession, refresh: str='') -> Dict[str, Dict[str, Any]]:
    # irreducible cflow, using cdg fallback
    # ***<module>.collect: Failure: Different control flow
    now = _now()
    out = {}
    todo = []
    for plugin in catalog.all_plugins():
            pid = plugin.manifest.id
            if pid not in READERS or not catalog.licensed(plugin) or (not plugin.manifest.is_open()):
                continue
            settings = (await catalog.load(db, plugin)).settings
            if not _filled(plugin, settings):
                continue
            account = _account(settings)
            hit = _cache.get(pid)
            if hit is not None and hit[1] == account:
                ttl = MIN_REFRESH_GAP if pid == refresh else FAIL_TTL if hit[2].get('error') else TTL
                if 0.0 <= now - hit[0] < ttl:
                    out[pid] = dict(hit[2])
                todo.append((plugin, settings, account))
            answers = await asyncio.gather(*[_read(p, s) for p, s, _ in todo])
            for (plugin, _settings, account), answer in zip(todo, answers, strict=True):
                _remember(plugin.manifest.id, account, answer, now)
                out[plugin.manifest.id] = dict(answer)
            return out