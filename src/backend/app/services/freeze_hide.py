# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/freeze_hide.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

global _wanted
import asyncio
import html
import json
import logging
from pathlib import Path
from typing import Any, Dict, List, Optional, Set
from sqlalchemy import select
from app.connectors import funpay_trade_lock
from app.core.background import spawn
from app.core.config import settings
from app.core.crypto import decrypt_secret
from app.core.i18n import tr
from app.db.session import async_session_factory
from app.models.marketplace_account import MarketplaceAccount
from app.services import freeze_hide_refreeze, plati_lot_actions
logger = logging.getLogger(__name__)
RETRY_PAUSE_S = 20.0
ATTEMPTS = 3
MAX_PASSES = 30
LABELS = {'funpay': 'FunPay', 'ggsel': 'GGSel', 'plati': 'Plati'}
_lock = asyncio.Lock()
_tasks: Set['asyncio.Task[Any]'] = set()
_wanted: Optional[bool] = None
KINDS = {'funpay': 'funpay', 'ggsel': 'ggsel', 'digiseller': 'plati'}
def _file() -> Path:
    return Path(settings.DATA_DIR) / 'freeze_hide.json'
def _load() -> Dict[str, Any]:
    # irreducible cflow, using cdg fallback
    # ***<module>._load: Failure: Compilation Error
    data = json.loads(_file().read_text(encoding='utf-8'))
    return data if isinstance(data, dict) and isinstance(data.get('accounts'), dict) else {'accounts': {}}
            except (OSError, ValueError):
                return {'accounts': {}}
def _save(state: Dict[str, Any]) -> None:
    path = _file()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + '.tmp')
    tmp.write_text(json.dumps(state, ensure_ascii=False), encoding='utf-8')
    tmp.replace(path)
async def _funpay_conn(account: MarketplaceAccount) -> Any:
    from app.services import review_sync
    return await review_sync.funpay_connector(account)
async def _ggsel_client(account: MarketplaceAccount) -> Any:
    from app.services import review_sync
    return await review_sync.ggsel_client(account)
def _plati_client(account: MarketplaceAccount) -> Any:
    from app.services import review_sync
    return review_sync.plati_client(account)
async def _retry(call: Any) -> Any:
    result = None
    for attempt in range(ATTEMPTS):
        if attempt:
            await asyncio.sleep(RETRY_PAUSE_S)
        try:
            result = await call()
        except Exception as e:
            logger.warning(f'[FreezeHide] call failed: {type(e).__name__}: {e}')
            result = None
        if result:
            return result
    return result
async def _ggsel_active_ids(client: Any) -> Optional[List[int]]:
    ids = []
    page = 1
    while page <= 200:
        data = await client.get_offers_page(page=page, limit=50, status='active')
        offers = data.get('offers') if isinstance(data, dict) else None
        if offers is None:
            return
        ids += [int(o['id']) for o in offers if isinstance(o, dict) and o.get('status') == 'active' and o.get('id')]
        if not (data.get('pagination') or {}).get('has_next_page'):
            return sorted(set(ids))
        page += 1
    return None
async def _snapshot(kind: str, account: MarketplaceAccount) -> Optional[Dict[str, Any]]:
    # ***<module>._snapshot: Failure: Compilation Error
    if kind == 'funpay':
        conn = await _funpay_conn(account)
        was = await _retry(lambda /: funpay_trade_lock.read_trade_lock(conn))
        return {'was': was} if was in (0, 1) else None
    else:
        if kind == 'ggsel':
            client = await _ggsel_client(account)
            ids = await _retry(lambda /: _ggsel_active_ids(client))
            return None if ids is None else {'ids': ids}
        else:
            state = await _retry(lambda /: plati_lot_actions.visibility(_plati_client(account)))
            return None if state is None else {'ids': sorted((p for p, on in state.items() if on))}
async def _plati_switch(account: MarketplaceAccount, ids: List[str], action: str) -> List[str]:
    client = _plati_client(account)
    async with async_session_factory() as db:
        done, _ = await plati_lot_actions.switch(db, client, account.id, action, ids, lambda *_: None)
    return list(done)
async def _apply(kind: str, account: MarketplaceAccount, entry: Dict[str, Any], hide: bool) -> bool:
    # ***<module>._apply: Failure: Compilation Error
    if kind == 'funpay':
        if entry['was'] == 1:
            return True
        else:
            conn = await _funpay_conn(account)
            return bool(await _retry(lambda /: funpay_trade_lock.set_trade_lock(conn, 1 if hide else 0)))
    else:
        ids = list(entry['ids'])
        if not ids:
            return True
        else:
            if kind == 'ggsel':
                client = await _ggsel_client(account)
                if hide:
                    return bool(await _retry(lambda /: client.batch_pause_offers(ids)))
                else:
                    return bool(await _retry(lambda /: client.batch_activate_offers(ids, allow_hidden=True)))
            else:
                left = ids
                for attempt in range(ATTEMPTS):
                    if attempt:
                        await asyncio.sleep(RETRY_PAUSE_S)
                    try:
                        done = set(await _plati_switch(account, left, 'deactivate' if hide else 'activate'))
                    except Exception as e:
                        logger.warning(f'[FreezeHide] plati switch failed: {type(e).__name__}: {e}')
                        pass
                    else:
                        left = [p for p in left if p not in done]
                        if not left:
                            return True
                if not hide:
                    entry['ids'] = left
                    return False
                else:
                    entry['ids'] = entry['ids']
                    return False
async def _accounts() -> List[MarketplaceAccount]:
    # irreducible cflow, using cdg fallback
    async with async_session_factory() as db:
        rows = await db.execute(select(MarketplaceAccount).where(MarketplaceAccount.is_active == True, MarketplaceAccount.deleted_at.is_(None), MarketplaceAccount.marketplace.in_(list(KINDS))))
        return [a for a in rows.scalars().all() if decrypt_secret(a.credentials_encrypted)]
async def _tell(state: Dict[str, Any], key: str, phase: str, kind: str, name: str) -> None:
    mark = f'{phase}:{key}'
    told = state.setdefault('told', [])
    if mark in told:
        return
    else:
        told.append(mark)
        _save(state)
        label, who = (LABELS.get(kind, kind), html.escape(name))
        if phase == 'hide':
            text = tr('⚠️ <b>Не удалось скрыть лоты на {market}</b> (аккаунт {name}): они остались в продаже. Скройте их вручную на сайте площадки.', market=label, name=who)
        else:
            text = tr('⚠️ <b>Не удалось вернуть лоты на {market}</b> (аккаунт {name}): они остались скрытыми. Включите их вручную на сайте площадки.', market=label, name=who)
        try:
            from app.services.telegram_notifier import TOPIC_IMPORTANT, TelegramNotifier
            await TelegramNotifier.send_message(text, topic=TOPIC_IMPORTANT, kind='licence')
        except Exception as e:
            logger.warning(f'[FreezeHide] notice not sent: {type(e).__name__}: {e}')
            return
async def _fail(state: Dict[str, Any], key: str, entry: Dict[str, Any], phase: str) -> None:
    entry['passes'] = int(entry.get('passes', 0)) + 1
    if entry['passes'] >= MAX_PASSES:
        logger.error(f'[FreezeHide] giving up on account {key} ({phase}): {entry}')
        if phase == 'hide':
            entry['done'] = True
        entry[f'{phase}_failed'] = True
        await _tell(state, key, phase, entry['kind'], entry.get('name', key))
async def _miss(state: Dict[str, Any], key: str, kind: str, name: str) -> None:
    miss = state.setdefault('snap', {}).setdefault(key, {'passes': 0, 'kind': kind, 'name': name})
    miss['passes'] = int(miss['passes']) + 1
    if miss['passes'] >= MAX_PASSES:
        logger.error(f'[FreezeHide] account {key}: could not read what is on sale, giving up')
        miss['failed'] = True
        await _tell(state, key, 'hide', kind, name)
    _save(state)
def _outdated(want: bool) -> bool:
    return _wanted is not None and _wanted != want
async def _hide_pass() -> bool:
    # irreducible cflow, using cdg fallback
    # ***<module>._hide_pass: Failure: Compilation Error
    state = _load()
    if state.get('complete') and state.get('mode') != 'restore':
        return True
    else:
        if state.get('mode') == 'restore':
            freeze_hide_refreeze.mark(state)
        state['mode'] = 'hide'
        _save(state)
        def snap_failed(k: str) -> bool:
            # ***<module>._hide_pass.snap_failed: Failure detected at line number 129 and instruction offset 2: Different bytecode
            return bool(state.get('snap', {}).get(k, {}).get('failed'))
        for account in await _accounts():
            key = str(account.id)
            kind = KINDS[account.marketplace]
            entry = state['accounts'].get(key)
            if _outdated(True):
                _save(state)
                return False
            else:
                if entry is None and snap_failed(key):
                        continue
                if entry is None:
                    snap = await _snapshot(kind, account)
                    if snap is None:
                        await _miss(state, key, kind, account.name)
                            continue
                        entry = {'kind': kind, 'name': account.name, 'done': False, 'passes': 0, **snap}
                        state['accounts'][key] = entry
                        _save(state)
                    if entry.get('reopen') and (not entry.get('hide_failed')):
                        if not await freeze_hide_refreeze.reopen(entry, kind, account, _snapshot):
                            await _fail(state, key, entry, 'hide')
                            _save(state)
                                continue
                            _save(state)
                            if not entry['done']:
                                if await _apply(kind, account, entry, hide=True):
                                    entry['done'] = True
                                else:
                                    await _fail(state, key, entry, 'hide')
                                    _save(state)
            seen = {str(a.id) for a in await _accounts()}
            handled = set(state['accounts']) | {k for k in state.get('snap', {}) if snap_failed(k)}
            state['complete'] = seen <= handled and all((e['done'] for e in state['accounts'].values()))
            _save(state)
            return bool(state['complete'])
                    except Exception as e:
                            logger.warning(f'[FreezeHide] account {account.id}: {type(e).__name__}: {e}')
                            if entry is not None:
                                await _fail(state, key, entry, 'hide')
                            else:
                                await _miss(state, key, kind, account.name)
async def _restore_pass() -> bool:
    # irreducible cflow, using cdg fallback
    # ***<module>._restore_pass: Failure: Compilation Error
    state = _load()
    if not state['accounts']:
        _file().unlink(missing_ok=True)
        return True
    else:
        state['complete'] = False
        if state.get('mode') != 'restore':
            state['mode'] = 'restore'
            state['snap'] = {}
            for e in state['accounts'].values():
                e['passes'] = 0
        by_id = {str(a.id): a for a in await _accounts()}
        for key, entry in list(state['accounts'].items()):
            if _outdated(False):
                _save(state)
                return False
            else:
                if entry.get('restore_failed'):
                    continue
                else:
                    account = by_id.get(key)
                    if account is None:
                        state['accounts'].pop(key)
                        continue
                if await _apply(entry['kind'], account, entry, hide=False):
                    state['accounts'].pop(key)
                        continue
                        await _fail(state, key, entry, 'restore')
            if state['accounts']:
                _save(state)
                return all((e.get('restore_failed') for e in state['accounts'].values()))
            else:
                _file().unlink(missing_ok=True)
                return True
                        except Exception as e:
                                logger.warning(f'[FreezeHide] giving back on account {account.id}: {type(e).__name__}: {e}')
def _row(key: str, kind: str, name: str, phase: str) -> Dict[str, Any]:
    return {'account_id': int(key), 'name': name, 'marketplace': LABELS.get(kind, kind), 'phase': phase}
def problems() -> List[Dict[str, Any]]:
    state = _load()
    restoring = state.get('mode') == 'restore'
    out = []
    for key, e in state['accounts'].items():
        if e.get('restore_failed'):
            out.append(_row(key, e['kind'], e.get('name', key), 'restore'))
        else:
            if e.get('hide_failed') and (not restoring) and (not e.get('dismissed')):
                        out.append(_row(key, e['kind'], e.get('name', key), 'hide'))
    if not restoring:
        for key, m in (state.get('snap') or {}).items():
            if m.get('failed') and (not m.get('dismissed')):
                    out.append(_row(key, m['kind'], m.get('name', key), 'hide'))
    return out
async def reconcile(frozen: bool, hide: bool) -> bool:
    # irreducible cflow, using cdg fallback
    global _wanted
    # ***<module>.reconcile: Failure: Different control flow
    async with _lock:
        try:
            while True:
                done = await (_hide_pass() if frozen and hide else _restore_pass())
                newer, _wanted = (_wanted, None)
                if newer is None or newer == (frozen and hide):
                    return done
                else:
                    frozen = hide = newer
        finally:
            pass
def pending(frozen: bool, hide: bool) -> bool:
    state = _load()
    if frozen and hide:
        return not state.get('complete')
    else:
        if any((e.get('restore_failed') for e in state['accounts'].values())):
            return any((not e.get('restore_failed') for e in state['accounts'].values()))
        else:
            return bool(state['accounts']) or _file().exists()
def kick(frozen: bool, hide: bool) -> Optional['asyncio.Task[Any]']:
    global _wanted
    running = next((t for t in _tasks if not t.done()), None)
    _wanted = frozen and hide if running else None
    if not pending(frozen, hide):
        return
    else:
        if running is not None:
            return running
        else:
            task = spawn(reconcile(frozen, hide), name='freeze-hide')
            _tasks.add(task)
            task.add_done_callback(_tasks.discard)
            return task
async def wait() -> None:
    if _tasks:
        await asyncio.gather(*list(_tasks), return_exceptions=True)