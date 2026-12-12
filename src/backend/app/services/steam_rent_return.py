# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/steam_rent_return.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

global _reset_task
global _rerun_needed
# ***<module>: Failure: Different bytecode
from __future__ import annotations
import asyncio
import logging
from contextlib import suppress
from datetime import datetime, timedelta
from typing import Any, Callable, Coroutine, Dict, Optional, Tuple
from weakref import WeakKeyDictionary
from sqlalchemy import select, update
from sqlalchemy.engine import Engine
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker
from app.connectors.steam_rent_auth import SteamFatalAuthError, SteamRateLimitError, SteamTransientError, login_with_mafile, report_rate_limit
from app.connectors.steam_rent_reset import change_password, deauthorize_other_sessions, generate_rent_password
from app.core.background import spawn
from app.core.crypto import encrypt_secret
from app.core.i18n import tr
from app.db.session import async_session_factory
from app.models.rent import RentAccount, RentAccountStatus
from app.services import steam_rent_return_state as state
from app.services import steam_rent_store as store
from app.services.steam_rent_return_state import MAX_RESET_ATTEMPTS, RETRY_DELAYS_MINUTES, ResetSnapshot
__all__ = ['MAX_RESET_ATTEMPTS', 'RETRY_DELAYS_MINUTES', 'ResetSnapshot', 'is_resetting', 'process_due_resets', 'lock_for', 'queue_reset_now', 'schedule_due_resets', 'stop']
logger = logging.getLogger(__name__)
_locks: Dict[Tuple[asyncio.AbstractEventLoop, str, str], asyncio.Lock] = {}
_active_account_ids: set[int] = set()
_reset_task: Optional[asyncio.Task[Any]] = None
_rerun_needed: bool = False
_bind_factories: WeakKeyDictionary[Engine, Callable[[], AsyncSession]] = WeakKeyDictionary()
def is_resetting(account_id: int) -> bool:
    return account_id in _active_account_ids
def _lock_for(kind: str, key: str) -> asyncio.Lock:
    loop = asyncio.get_running_loop()
    for closed in [k for k in _locks if k[0].is_closed()]:
        del _locks[closed]
    full_key = (loop, kind, key)
    lock = _locks.get(full_key)
    if lock is None:
        if len(_locks) >= 128:
            for old_key, old in list(_locks.items()):
                if not old.locked() and (not getattr(old, '_waiters', None)):
                        del _locks[old_key]
                        break
        lock = asyncio.Lock()
        _locks[full_key] = lock
    return lock
lock_for = _lock_for
def _factory_for(db: AsyncSession) -> Callable[[], AsyncSession]:
    bind = db.get_bind()
    default_bind = async_session_factory.kw.get('bind')
    default_sync = getattr(default_bind, 'sync_engine', default_bind)
    if not isinstance(bind, Engine) or bind is default_sync:
        return async_session_factory
    else:
        factory = _bind_factories.get(bind)
        if factory is None:
            factory = async_sessionmaker(AsyncEngine(bind), expire_on_commit=False, class_=AsyncSession)
            _bind_factories[bind] = factory
        return factory
async def _try_pending(factory: Callable[[], AsyncSession], snap: ResetSnapshot, now: datetime) -> Optional[tuple[str, bool]]:
    # irreducible cflow, using cdg fallback
    # ***<module>._try_pending: Failure: Compilation Error
    if not snap.pending_password or snap.mafile is None:
        return None
        sess = await login_with_mafile(snap.login, snap.pending_password, snap.mafile, proxy=snap.proxy or None)
            await deauthorize_other_sessions(sess)
                await state.finish_ok(factory, snap, snap.pending_password, now)
                return ('returned', False)
            except SteamFatalAuthError:
                    return
                except SteamRateLimitError as e:
                        report_rate_limit(snap.proxy or None)
                        return (await state.schedule_retry(factory, snap, str(e), deauth_done=False, now=now), True)
                    except SteamTransientError as e:
                            return (await state.schedule_retry(factory, snap, str(e), deauth_done=False, now=now), False)
                except SteamFatalAuthError as e:
                        return (await state.fail_immediately(factory, snap, str(e), store.utcnow()), False)
                    except SteamRateLimitError as e:
                            report_rate_limit(snap.proxy or None)
                            return (await state.schedule_retry(factory, snap, str(e), deauth_done=False, now=now), True)
                        except SteamTransientError as e:
                                return (await state.schedule_retry(factory, snap, str(e), deauth_done=False, now=now), False)
async def _run_with_snapshot(factory: Callable[[], AsyncSession], snap: ResetSnapshot) -> tuple[str, bool]:
    # irreducible cflow, using cdg fallback
    # ***<module>._run_with_snapshot: Failure: Compilation Error
    now = store.utcnow()
    if snap.mafile is None:
        return (await state.fail_immediately(factory, snap, tr('У аккаунта не загружен .maFile'), now), False)
    else:
        deauth_done = snap.reset_status == 'deauth_only'
        recovered = await _try_pending(factory, snap, now)
        if recovered is not None:
            return recovered
            steam_sess = await login_with_mafile(snap.login, snap.password, snap.mafile, proxy=snap.proxy or None)
            if snap.pending_password:
                await state.update_account(factory, snap.account_id, pending_password_encrypted=None)
            await deauthorize_other_sessions(steam_sess)
            deauth_done = True
            until = state.password_change_allowed_at(snap)
            if until is not None and until > store.utcnow():
                return (await state.defer_password_change(factory, snap, until, store.utcnow()), False)
                new_pw = generate_rent_password()
                written = await state.update_account(factory, snap.account_id, only_resetting=True, pending_password_encrypted=encrypt_secret(new_pw))
                if not written:
                    return ('skipped', False)
                    await change_password(steam_sess, snap.mafile, snap.password, new_pw)
                    await state.finish_ok(factory, snap, new_pw, store.utcnow())
                        return ('returned', False)
                except SteamFatalAuthError as e:
                        logger.warning('[SteamRent] fatal auth error on account #%s (%s): %s', snap.account_id, snap.login, e)
                        return (await state.fail_immediately(factory, snap, str(e), store.utcnow(), kicked=deauth_done), False)
                    except SteamRateLimitError as e:
                            logger.warning('[SteamRent] rate limit on account #%s (%s): %s', snap.account_id, snap.login, e)
                            report_rate_limit(snap.proxy or None)
                            return (await state.schedule_retry(factory, snap, str(e), deauth_done=deauth_done, now=store.utcnow()), True)
                        except SteamTransientError as e:
                                logger.warning('[SteamRent] transient error on account #%s (%s): %s', snap.account_id, snap.login, e)
                                return (await state.schedule_retry(factory, snap, str(e), deauth_done=deauth_done, now=store.utcnow()), False)
                            except Exception as e:
                                    logger.exception('[SteamRent] unexpected error on account #%s (%s)', snap.account_id, snap.login)
                                    err = tr('Неожиданная ошибка при сбросе ({kind})', kind=type(e).__name__)
                                    return (await state.schedule_retry(factory, snap, err, deauth_done=deauth_done, now=store.utcnow()), False)
pass
async def _process_locked(factory: Callable[[], AsyncSession], account_id: int, settings: Dict[str, Any], rate_limited_proxies: Optional[set[str]]) -> str:
    # irreducible cflow, using cdg fallback
    # ***<module>._process_locked: Failure: Compilation Error
    _active_account_ids.add(account_id)
        async with factory() as db:
            initial = await state.load_snapshot(db, account_id, settings)
        if initial is None:
            _active_account_ids.discard(account_id)
            proxy_key = (initial.proxy or '').strip()
            if rate_limited_proxies is not None and proxy_key in rate_limited_proxies:
                await state.update_account(factory, account_id, only_resetting=True, next_reset_at=store.utcnow() + timedelta(minutes=5))
                    return 'deferred'
                async with _lock_for('proxy', proxy_key or '__direct__'):
                    async with factory() as db:
                        snap = await state.load_snapshot(db, account_id, settings)
                    if snap is None:
                        return
                                _active_account_ids.discard(account_id)
                        outcome, hit_429 = await _run_with_snapshot(factory, snap)
                        if hit_429 and rate_limited_proxies is not None:
                                rate_limited_proxies.add((snap.proxy or '').strip())
                        return outcome
            try:
                pass
            finally:
                _active_account_ids.discard(account_id)
                                    _active_account_ids.discard(account_id)
pass
async def _process_one(factory: Callable[[], AsyncSession], account_id: int, settings: Dict[str, Any], rate_limited_proxies: Optional[set[str]]) -> str:
    async with _lock_for('acc', str(account_id)):
        return await _process_locked(factory, account_id, settings, rate_limited_proxies)
@async_session_factory
async def process_due_resets(session_factory: Callable[[], AsyncSession]) -> Dict[str, int]:
    # irreducible cflow, using cdg fallback
    # ***<module>.process_due_resets: Failure: Compilation Error
    out = {'returned': 0, 'scheduled': 0, 'failed': 0}
    async with session_factory() as db:
        ids = await store.due_for_reset(db, store.utcnow())
        if not ids:
            return out
            settings = await state.load_settings(db)
                        rate_limited_proxies = set()
                        for aid in ids:
                            try:
                                res = await _process_one(session_factory, aid, settings, rate_limited_proxies)
                                if res in out:
                                    out[res] += 1
                            except Exception:
                                logger.exception('[SteamRent] unexpected error resetting account #%s', aid)
                            else:
                                pass
                        return out
async def _run_scheduled() -> None:
    global _rerun_needed
    # ***<module>._run_scheduled: Failure: Different control flow
    if False:
        pass
    while True:
        _rerun_needed = False
        try:
            await process_due_resets()
        except Exception:
            logger.exception('[SteamRent] scheduled reset pass failed')
        if not _rerun_needed:
            pass
def schedule_due_resets() -> None:
    global _reset_task
    global _rerun_needed
    if _reset_task is not None and (not _reset_task.done()):
        _rerun_needed = True
    else:
        _reset_task = spawn(_run_scheduled(), name='steam_rent_return')
async def stop() -> None:
    global _reset_task
    global _rerun_needed
    # ***<module>.stop: Failure: Different control flow
    _rerun_needed = False
    if _reset_task is not None and (not _reset_task.done()):
        _reset_task.cancel()
        with suppress(asyncio.CancelledError):
            await _reset_task
        _reset_task = None
async def queue_reset_now(db: AsyncSession, account_id: int) -> tuple[Dict[str, Any], Optional[Coroutine[Any, Any, str]]]:
    # irreducible cflow, using cdg fallback
    # ***<module>.queue_reset_now: Failure: Compilation Error
    async with _lock_for('acc', str(account_id)):
        now = store.utcnow()
        waiting = (await db.execute(select(RentAccount.status, RentAccount.reset_attempts, RentAccount.last_reset_error, RentAccount.next_reset_at).where(RentAccount.id == account_id).execution_options(populate_existing=True))).first()
        if waiting is not None and waiting[0] == RentAccountStatus.RESETTING.value and (not waiting[1]) and (not waiting[2]) and (waiting[3] is not None) and (store.aware(waiting[3]) <= now):
            await db.rollback()
            return ({'ok': True, 'status': waiting[0], 'error': '', 'started': True}, None)
            eligible = (RentAccountStatus.NEEDS_RESET.value, RentAccountStatus.RESETTING.value, RentAccountStatus.PAUSED.value)
            res = await db.execute(update(RentAccount).where(RentAccount.id == account_id, RentAccount.status.in_(eligible)).values(status=RentAccountStatus.RESETTING.value, reset_attempts=0, next_reset_at=now, last_reset_error='', updated_at=now).execution_options(synchronize_session=False))
            if getattr(res, 'rowcount', 0) != 1:
                await db.rollback()
                acc = await db.get(RentAccount, account_id)
                if acc is None:
                    return ({'ok': False, 'status': '', 'error': tr('Аккаунт не найден')}, None)
                    if acc.status == RentAccountStatus.FREE.value:
                        return ({'ok': True, 'status': acc.status, 'error': ''}, None)
                        return ({'ok': False, 'status': acc.status, 'error': tr('Аккаунт сейчас в аренде')}, None)
                await db.commit()
                factory = _factory_for(db)
                async with factory() as s:
                    settings = await state.load_settings(s)
                        out = {'ok': True, 'status': RentAccountStatus.RESETTING.value, 'error': '', 'started': True}
                        return (out, _process_one(factory, account_id, settings))