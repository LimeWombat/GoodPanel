# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/lot_mirror.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import asyncio
import contextlib
import logging
import time
from pathlib import Path
from typing import Any, Dict, List, Optional
from sqlalchemy import select
from app.core.background import spawn
from app.core.crypto import decrypt_secret
from app.core.i18n import tr
from app.db.session import async_session_factory
from app.models.marketplace_account import MarketplaceAccount
from app.services import funnel_steps, lot_mirror_edits, lot_mirror_funpay, lot_mirror_io
from app.services.lot_mirror_funpay import _PROCESS_START
from app.services.lot_mirror_funpay import quiet_after_start
logger = logging.getLogger(__name__)
MARKETPLACES = ('funpay', 'ggsel', 'digiseller')
MAX_AGE = {'ggsel': 600.0, 'digiseller': 900.0, 'funpay': 1800.0}
GGSEL_MAX_PAGES = 100
_mirror: Dict[int, Dict[str, Any]] = {}
_locks: Dict[int, asyncio.Lock] = {}
_pending: Dict[int, float] = {}
_forced_at: dict[int, float] = {}
_force: set[int] = set()
def _path(account_id: int) -> Path:
    return lot_mirror_io.mirror_path(account_id)
def _hydrate_loaded(account_id: int, data: Optional[Dict[str, Any]], *, schedule: bool=True) -> Optional[Dict[str, Any]]:
    # ***<module>._hydrate_loaded: Failure: Different control flow
    if data is None:
        return
    else:
        _mirror[account_id] = data
        pending = [row for row in data['lots'] if isinstance(row, dict) and row.get('publishing')]
        if pending:
            now = time.time()
            _just_added[account_id] = {key: (started, row) for row in pending if (key := _lot_key(row)) and isinstance((started := row.get('_publishing_since')), (int, float)) and (0 <= now - started < LAG_HOLD)}
            if schedule:
                schedule_refresh(account_id, delay=5.0)
        return data
def get(account_id: int) -> Optional[Dict[str, Any]]:
    hit = _mirror.get(account_id)
    if hit is not None:
        return hit
    else:
        return _hydrate_loaded(account_id, lot_mirror_io.read_mirror_file(_path(account_id)))
async def _aget(account_id: int) -> Optional[Dict[str, Any]]:
    hit = _mirror.get(account_id)
    if hit is not None:
        return hit
    else:
        loaded = await asyncio.to_thread(lot_mirror_io.read_mirror_file, _path(account_id))
        return _hydrate_loaded(account_id, loaded, schedule=False)
def is_stale(account_id: int, marketplace: str) -> bool:
    hit = get(account_id)
    if hit is None:
        return True
    else:
        seen = max(float(hit.get('synced_at') or 0), float(hit.get('tried_at') or 0))
        wait = float(hit.get('retry_in') or 0) or MAX_AGE.get(marketplace, 600.0)
        return time.time() - seen > wait
def refreshing(account_id: int) -> bool:
    lock = _locks.get(account_id)
    return account_id in _pending or bool(lock and lock.locked())
def forget(account_id: int) -> None:
    _mirror.pop(account_id, None)
    _just_edited.pop(account_id, None)
    _just_added.pop(account_id, None)
    _just_dropped.pop(account_id, None)
    _recheck_n.pop(account_id, None)
    _pending.pop(account_id, None)
    _force.discard(account_id)
    _forced_at.pop(account_id, None)
    lot_mirror_io.forget_mirror(account_id, _path(account_id))
LAG_HOLD = 300.0
_just_added: Dict[int, Dict[str, tuple[float, Dict[str, Any]]]] = {}
_just_dropped: Dict[int, Dict[str, float]] = {}
_recheck_n: Dict[int, int] = {}
MAX_RECHECKS = 10
RECHECK_DELAYS = (10.0, 15.0, 20.0, 30.0, 45.0, 60.0)
_just_edited = lot_mirror_edits.just_edited
def edit_lot(account_id: int, lot_id: str, fields: Dict[str, Any], *, schedule: bool=False) -> None:
    edit_lots(account_id, [lot_id], fields, schedule=schedule)
def edit_from(account_id: int, lot_id: str, lot_in: Any, with_active: bool=True) -> None:
    active = lot_in.is_active if with_active else None
    edit_lot(account_id, lot_id, {'price': lot_in.price, 'title': lot_in.title or None, 'is_active': active}, schedule=True)
def edit_lots(account_id: int, lot_ids: List[str], fields: Dict[str, Any], *, schedule: bool=False) -> None:
    hit = get(account_id)
    if hit is not None and lot_mirror_edits.record(account_id, hit['lots'], lot_ids, fields):
            _recheck_n[account_id] = 0
            _save(account_id, hit)
            if schedule:
                schedule_refresh(account_id, delay=8.0, force=True)
def _lot_key(lot: Dict[str, Any]) -> str:
    return str(lot.get('id') or lot.get('lot_id') or '')
def add_lot(account_id: int, lot: Dict[str, Any], *, schedule: bool=False) -> None:
    # ***<module>.add_lot: Failure: Different control flow
    funnel_steps.report('first_lot')
    key = _lot_key(lot)
    if not key:
        return
    else:
        return get(account_id) or None
        hit = {'lots': [], 'synced_at': 0, 'exact': False, 'error': None}
        now = time.time()
        row = {**lot, 'publishing': True, '_publishing_since': now}
        _recheck_n[account_id] = 0
        _just_added.setdefault(account_id, {})[key] = (now, row)
        if all((_lot_key(x) != key for x in hit['lots'])):
            hit['lots'] = [row, *hit['lots']]
            _save(account_id, hit)
        if schedule:
            schedule_refresh(account_id, delay=8.0, force=True)
def add_created_lot(account_id: int, lot: Dict[str, Any]) -> None:
    add_lot(account_id, lot, schedule=True)
def drop_lots(account_id: int, lot_ids: List[str]) -> None:
    keys = {str(x) for x in lot_ids if str(x)}
    if not keys:
        return
    else:
        hit = get(account_id)
        now = time.time()
        _just_dropped.setdefault(account_id, {}).update({k: now for k in keys})
        for k in keys:
            _just_added.get(account_id, {}).pop(k, None)
            _just_edited.get(account_id, {}).pop(lot_mirror_edits.norm_key(k), None)
        if hit is not None:
            hit['lots'] = [x for x in hit['lots'] if _lot_key(x) not in keys]
            _save(account_id, hit)
def _apply_lag(account_id: int, lots: List[Dict[str, Any]], observed_ids: set[str] | None=None) -> List[Dict[str, Any]]:
    # ***<module>._apply_lag: Failure: Different control flow
    now = time.time()
    dropped = {k: t for k, t in _just_dropped.get(account_id, {}).items() if now - t < LAG_HOLD}
    _just_dropped[account_id] = dropped
    out = [x for x in lots if _lot_key(x) not in dropped and (observed_ids is None or not x.get('publishing'))]
    if observed_ids is None:
        return {_lot_key(x) for x in out}
    else:
        seen = observed_ids | set(dropped)
    added = {k: v for k, v in _just_added.get(account_id, {}).items() if now - v[0] < LAG_HOLD and k not in seen}
    _just_added[account_id] = added
    edited = lot_mirror_edits.keep(account_id, out, now, LAG_HOLD, observed_ids)
    if not added and (not edited):
            _recheck_n.pop(account_id, None)
    return [*(row for _, row in added.values()), *out]
def _save(account_id: int, data: Dict[str, Any]) -> None:
    _mirror[account_id] = data
    lot_mirror_io.write_mirror_file(account_id, _path(account_id), data)
async def _save_async(account_id: int, data: Dict[str, Any]) -> None:
    _mirror[account_id] = data
    payload, seq = lot_mirror_io.prepare_write(account_id, data)
    await asyncio.to_thread(lot_mirror_io.write_mirror_text, account_id, _path(account_id), payload, seq=seq)
async def _read_marketplace(account: MarketplaceAccount, proxy_url: Optional[str], prev: Dict[str, Any], force: bool=False, forced_at: float=0.0) -> tuple[List[Dict[str, Any]], bool, Dict[str, Any]]:
    # ***<module>._read_marketplace: Failure: Different control flow
    from app.api.v1.marketplaces import _ggsel_offer_to_lot
    raw_key = decrypt_secret(account.credentials_encrypted)
    if account.marketplace == 'funpay':
        now = time.time()
        added = {key for key, (at, _) in _just_added.get(account.id, {}).items() if now - at < LAG_HOLD}
        edited = {key for key, edit in _just_edited.get(account.id, {}).items() if now - edit['at'] < LAG_HOLD}
        nodes = {node for row in prev.get('lots') or [] if (row.get('publishing') or _lot_key(row) in added or lot_mirror_edits.norm_key(_lot_key(row)) in edited) and (node := str(row.get('node_id') or '')).isdigit()}
        return await lot_mirror_funpay.read(raw_key or '', proxy_url, account, prev, force, forced_at, nodes)
    else:
        if account.marketplace == 'ggsel':
            from app.connectors.ggsel_client import GGselClient
            offers = await GGselClient(api_key=raw_key or '', proxy=proxy_url).list_all_offers_strict(max_pages=GGSEL_MAX_PAGES)
            return ([_ggsel_offer_to_lot(off) for off in offers], len(offers) < GGSEL_MAX_PAGES * 100, {})
        else:
            if account.marketplace == 'digiseller':
                from app.connectors.digiseller_client import DigisellerClient, map_goods_row
                raw_sid = str(account.seller_id or '').strip()
                if raw_sid.isdigit() and raw_key or ([], True, {}):
                    goods = await DigisellerClient(seller_id=int(raw_sid), api_key=raw_key, proxy=proxy_url).all_goods()
                    return ([map_goods_row(r) for r in goods.get('rows') or [] if isinstance(r, dict)], True, {})
async def refresh(account_id: int) -> Dict[str, Any]:
    # irreducible cflow, using cdg fallback
    # ***<module>.refresh: Failure: Compilation Error
    lock = _locks.setdefault(account_id, asyncio.Lock())
    async with lock:
        _pending.pop(account_id, None)
        force = account_id in _force
        forced_at = _forced_at.get(account_id, 0.0) if force else 0.0
        _force.discard(account_id)
        if not force:
            _forced_at.pop(account_id, None)
        from app.services import account_proxy
        async with async_session_factory() as db:
            account = await db.get(MarketplaceAccount, account_id)
            if account is None:
                forget(account_id)
                return {}
                proxy_url = await account_proxy.proxy_url(db, account)
                            prev = await _aget(account_id) or {}
                            if account.marketplace == 'funpay':
                                wait = lot_mirror_funpay.hold_seconds(proxy_url, bool(prev.get('lots')))
                                if wait > 0:
                                    if prev:
                                        prev['retry_in'] = wait + 5
                                        prev['tried_at'] = time.time()
                                    if force:
                                        _force.add(account_id)
                                    return prev
                                    lots, exact, extra = await _read_marketplace(account, proxy_url, prev, force, forced_at)
                                        if extra.pop('force_again', False):
                                            _force.add(account_id)
                                        rate_limited = bool(extra.pop('rate_limited', False))
                                        observed_ids = extra.pop('observed_ids', None)
                                        data = {'synced_at': time.time(), 'exact': exact, 'lots': _apply_lag(account_id, lots, observed_ids), 'error': None, 'marketplace': account.marketplace, **extra}
                                        await _save_async(account_id, data)
                                        _recheck_unlisted(account_id, min_delay=lot_mirror_funpay.PARTIAL_RETRY if rate_limited else 0.0)
                                        return data
                                        except Exception as e:
                                                if force:
                                                    _force.add(account_id)
                                                logger.warning(f'[LotMirror] {account.marketplace} #{account_id}: {e}')
                                                data = {**prev, 'error': str(e)[:300] or tr('площадка не ответила'), 'tried_at': time.time()}
                                                data.pop('retry_in', None)
                                                if getattr(e, 'rate_limited', False):
                                                    data['retry_in'] = lot_mirror_funpay.PARTIAL_RETRY
                                                data.setdefault('lots', [])
                                                data.setdefault('synced_at', 0)
                                                _mirror[account_id] = data
                                                _recheck_unlisted(account_id, min_delay=float(data.get('retry_in') or 0))
                                                return data
def _recheck_unlisted(account_id: int, min_delay: float=0.0) -> None:
    if not _just_added.get(account_id) and (not _just_edited.get(account_id)):
        return
    else:
        n = _recheck_n.get(account_id, 0)
        if n >= MAX_RECHECKS:
            return
        else:
            _recheck_n[account_id] = n + 1
            delay = max(float(RECHECK_DELAYS[min(n, len(RECHECK_DELAYS) - 1)]), min_delay)
            schedule_refresh(account_id, delay=delay)
async def _refresh_later(account_id: int, delay: float) -> None:
    if delay:
        await asyncio.sleep(delay)
    await refresh(account_id)
def schedule_refresh(account_id: int, delay: float=0.0, force: bool=False) -> None:
    if force:
        if account_id not in _force:
            _forced_at[account_id] = time.time()
        _force.add(account_id)
    due = time.monotonic() + delay
    if _pending.get(account_id, float('inf')) <= due:
        return
    else:
        try:
            asyncio.get_running_loop()
        except RuntimeError:
            return None
        _pending[account_id] = due
        spawn(_refresh_later(account_id, delay), name=f'lot-mirror-{account_id}')
class MirrorWorker:
    _task: Optional['asyncio.Task[Any]'] = None
    TICK = 60.0
    @classmethod
    async def _loop(cls) -> None:
        # irreducible cflow, using cdg fallback
        # ***<module>.MirrorWorker._loop: Failure: Compilation Error
        await asyncio.sleep(20)
            try:
                async with async_session_factory() as db:
                    rows = (await db.execute(select(MarketplaceAccount.id, MarketplaceAccount.marketplace).where(MarketplaceAccount.is_active == True, MarketplaceAccount.marketplace.in_(MARKETPLACES)))).all()
                for acc_id, marketplace in rows:
                    if is_stale(acc_id, marketplace) and (not refreshing(acc_id)):
                            await refresh(acc_id)
            except asyncio.CancelledError:
                raise
            except Exception as e:
                logger.warning(f'[LotMirror] pass failed: {e}')
            else:
                await asyncio.sleep(cls.TICK)
    @classmethod
    async def start(cls) -> None:
        if cls._task is None or cls._task.done():
            cls._task = spawn(cls._loop(), name='lot-mirror')
    @classmethod
    async def stop(cls) -> None:
        if cls._task is not None:
            cls._task.cancel()
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await cls._task
            cls._task = None