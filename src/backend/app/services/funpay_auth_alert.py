# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/funpay_auth_alert.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from __future__ import annotations
global _loaded
global _load_lock
import asyncio
import html
import logging
import time
from dataclasses import dataclass
from typing import Any, Awaitable, Dict, Optional, TypeVar
from sqlalchemy import delete, select
from app.connectors.funpay_auth_classifier import FunPayAuthRefused
from app.connectors.funpay_auth_classifier import is_profile_auth_error
from app.connectors.funpay_auth_classifier import is_runtime_auth_error
from app.connectors.funpay_auth_classifier import is_support_sso_auth_refusal
from app.connectors.funpay_auth_classifier import is_support_sso_response
from app.core.i18n import tr
from app.db.session import async_session_factory
from app.models.funpay_auth_state import FunPayAuthState
from app.models.marketplace_account import MarketplaceAccount
from app.services import notification_prefs
from app.services.telegram_notifier import TOPIC_IMPORTANT, TelegramNotifier
logger = logging.getLogger(__name__)
CONFIRM_WINDOW_SECONDS = 120.0
REMIND_INTERVAL_SECONDS = 21600.0
DIRECT_RETRY_COOLDOWN_SECONDS = 60.0
NOTIFY_KIND = 'funpay_auth'
_T = TypeVar('_T')
@dataclass
class _AuthState:
    status: str = 'ok'
    first_fail_at: Optional[float] = None
    fail_count: int = 0
    lost_at: Optional[float] = None
    last_alert_at: Optional[float] = None
    pending_alert: Optional[str] = None
_states: Dict[int, _AuthState] = {}
_locks: Dict[int, asyncio.Lock] = {}
_last_retry_at: Dict[int, float] = {}
_loaded: bool = False
_load_lock: Optional[asyncio.Lock] = None
def _now() -> float:
    return time.time()
def _in_retry_cooldown(account_id: int, now: float) -> bool:
    last = _last_retry_at.get(account_id)
    return last is not None and now - last < DIRECT_RETRY_COOLDOWN_SECONDS
def _lock(account_id: int) -> asyncio.Lock:
    lock = _locks.get(account_id)
    if lock is None:
        lock = _locks[account_id] = asyncio.Lock()
    return lock
def reset() -> None:
    global _loaded
    global _load_lock
    _states.clear()
    _locks.clear()
    _last_retry_at.clear()
    _loaded = False
    _load_lock = None
async def _ensure_loaded() -> None:
    # irreducible cflow, using cdg fallback
    global _loaded
    global _load_lock
    # ***<module>._ensure_loaded: Failure: Compilation Error
    if _loaded:
        return
    else:
        if _load_lock is None:
            _load_lock = asyncio.Lock()
        async with _load_lock:
            pass
        if _loaded:
            return
            async with async_session_factory() as db:
                active_ids = set((await db.execute(select(MarketplaceAccount.id).where(MarketplaceAccount.marketplace == 'funpay', MarketplaceAccount.is_active.is_(True), MarketplaceAccount.deleted_at.is_(None)))).scalars().all())
                rows = (await db.execute(select(FunPayAuthState))).scalars().all()
                stale_ids = [row.account_id for row in rows if row.account_id not in active_ids]
                if stale_ids:
                    await db.execute(delete(FunPayAuthState).where(FunPayAuthState.account_id.in_(stale_ids)))
                    await db.commit()
                        for row in rows:
                            if row.account_id not in active_ids:
                                continue
                            else:
                                _states[row.account_id] = _AuthState(status=row.status or 'ok', first_fail_at=row.first_fail_at, fail_count=int(row.fail_count or 0), lost_at=row.lost_at, last_alert_at=row.last_alert_at, pending_alert=row.pending_alert)
                        _loaded = True
async def _persist(account_id: int, st: _AuthState) -> None:
    # irreducible cflow, using cdg fallback
    # ***<module>._persist: Failure: Compilation Error
    async with async_session_factory() as db:
        row = await db.get(FunPayAuthState, account_id)
        if row is None:
            row = FunPayAuthState(account_id=account_id)
            db.add(row)
        row.status = st.status
        row.first_fail_at = st.first_fail_at
        row.fail_count = st.fail_count
        row.lost_at = st.lost_at
        row.last_alert_at = st.last_alert_at
        row.pending_alert = st.pending_alert
        await db.commit()
                pass
async def _delete_persisted(account_id: int) -> None:
    async with async_session_factory() as db:
        await db.execute(delete(FunPayAuthState).where(FunPayAuthState.account_id == account_id))
        await db.commit()
async def clear_account(account_id: Optional[int], *, marketplace: Optional[str]=None) -> None:
    if not account_id or (marketplace is not None and marketplace != 'funpay'):
        return None
    else:
        async with _lock(account_id):
            _states.pop(account_id, None)
            _last_retry_at.pop(account_id, None)
            await _delete_persisted(account_id)
async def _active_funpay_account(account_id: int) -> Optional[MarketplaceAccount]:
    async with async_session_factory() as db:
        stmt = select(MarketplaceAccount).where(MarketplaceAccount.id == account_id, MarketplaceAccount.marketplace == 'funpay', MarketplaceAccount.is_active.is_(True), MarketplaceAccount.deleted_at.is_(None))
        return (await db.execute(stmt)).scalar_one_or_none()
def _display_name(acc: MarketplaceAccount, fallback_name: Optional[str]) -> str:
    raw = (acc.name or fallback_name or '').strip()
    return raw if raw else f'FunPay #{acc.id}'
async def _deliver(text: str, dedupe_key: str) -> bool:
    if not notification_prefs.enabled(NOTIFY_KIND):
        return True
    else:
        try:
            sent = await TelegramNotifier.send_message(text, topic=TOPIC_IMPORTANT, kind=NOTIFY_KIND, dedupe_key=dedupe_key)
        except Exception:
            logger.warning('[FunPayAuthAlert] Telegram send raised', exc_info=True)
            return False
        if sent:
            return True
        else:
            tok, cid = TelegramNotifier.get_credentials()
            if not tok or not cid:
                logger.info('[FunPayAuthAlert] Telegram not configured; skipping alert')
                return True
            else:
                return False
def _lost_text(display_name: str) -> str:
    safe = html.escape(display_name)
    return tr('⚠️ FunPay: вход в аккаунт «{name}» слетел. Панель не видит заказы и не скрывает лоты при пустом складе. Обновите golden_key: «Аккаунты» → FunPay.', name=safe)
def _restored_text(display_name: str) -> str:
    safe = html.escape(display_name)
    return tr('✅ FunPay: вход в аккаунт «{name}» восстановлен.', name=safe)
async def record_ok(account_id: Optional[int], account_name: Optional[str]=None) -> None:
    # irreducible cflow, using cdg fallback
    # ***<module>.record_ok: Failure: Different control flow
    if not account_id:
        return
    else:
        await _ensure_loaded()
        cached = _states.get(account_id)
        if cached is None:
            return
        else:
            if cached.status == 'ok' and cached.first_fail_at is None and (cached.fail_count == 0) and (cached.pending_alert is None or (cached.pending_alert == 'ok' and _in_retry_cooldown(account_id, _now()))):
                return None
            else:
                async with _lock(account_id):
                    pass
        st = _states.get(account_id)
        now = _now()
        if st is None:
            return
            if st.status == 'ok' and st.first_fail_at is None and (st.fail_count == 0) and (st.pending_alert is None or (st.pending_alert == 'ok' and _in_retry_cooldown(account_id, now))):
                return
                acc = await _active_funpay_account(account_id)
                if acc is None:
                    _states.pop(account_id, None)
                    _last_retry_at.pop(account_id, None)
                    await _delete_persisted(account_id)
                    return
                    display_name = _display_name(acc, account_name)
                    if st.status == 'lost':
                        if st.last_alert_at is None and st.pending_alert == 'lost':
                            st.status = 'ok'
                            st.first_fail_at = None
                            st.fail_count = 0
                            st.lost_at = None
                            st.pending_alert = None
                            _last_retry_at.pop(account_id, None)
                            await _persist(account_id, st)
                            return
                            lost_ts = int(st.lost_at or now)
                            st.status = 'ok'
                            st.first_fail_at = None
                            st.fail_count = 0
                            st.last_alert_at = None
                            st.pending_alert = 'ok'
                            st.lost_at = float(lost_ts)
                            await _persist(account_id, st)
                            if await _deliver(_restored_text(display_name), f'funpay_auth:ok:{account_id}:{lost_ts}'):
                                st.pending_alert = None
                                st.lost_at = None
                                _last_retry_at.pop(account_id, None)
                                await _persist(account_id, st)
                            else:
                                _last_retry_at[account_id] = now
                            return
                        had_fail = st.first_fail_at is not None or st.fail_count > 0
                        if had_fail:
                            st.first_fail_at = None
                            st.fail_count = 0
                        if st.pending_alert == 'ok' and (not _in_retry_cooldown(account_id, now)):
                            lost_ts = int(st.lost_at or now)
                            if await _deliver(_restored_text(display_name), f'funpay_auth:ok:{account_id}:{lost_ts}'):
                                st.pending_alert = None
                                st.lost_at = None
                                _last_retry_at.pop(account_id, None)
                                await _persist(account_id, st)
                                return
                                _last_retry_at[account_id] = now
                            if had_fail:
                                await _persist(account_id, st)
async def record_auth_failed(account_id: int, account_name: Optional[str]=None, reason: str='') -> None:
    # irreducible cflow, using cdg fallback
    # ***<module>.record_auth_failed: Failure: Different control flow
    await _ensure_loaded()
    async with _lock(account_id):
        acc = await _active_funpay_account(account_id)
        if acc is None:
            _states.pop(account_id, None)
            _last_retry_at.pop(account_id, None)
            await _delete_persisted(account_id)
            return
            display_name = _display_name(acc, account_name)
            now = _now()
            st = _states.get(account_id)
            if st is None:
                st = _states[account_id] = _AuthState()
            if st.status == 'ok':
                if st.first_fail_at is None or st.fail_count <= 0:
                    st.first_fail_at = now
                    st.fail_count = 1
                    await _persist(account_id, st)
                    return
                    if now - st.first_fail_at < CONFIRM_WINDOW_SECONDS:
                        st.fail_count += 1
                        return
                        st.fail_count += 1
                        st.status = 'lost'
                        st.lost_at = now
                        st.last_alert_at = None
                        st.pending_alert = 'lost'
                        await _persist(account_id, st)
                        logger.warning(f'[FunPayAuthAlert] FunPay auth lost for account #{account_id} ({display_name}): {reason}')
                        if await _deliver(_lost_text(display_name), f'funpay_auth:lost:{account_id}:{int(now)}'):
                            st.last_alert_at = now
                            st.pending_alert = None
                            _last_retry_at.pop(account_id, None)
                            await _persist(account_id, st)
                        else:
                            _last_retry_at[account_id] = now
                        return
                if st.pending_alert == 'lost':
                    if _in_retry_cooldown(account_id, now):
                        return
                        lost_ts = int(st.lost_at or now)
                        if await _deliver(_lost_text(display_name), f'funpay_auth:lost:{account_id}:{lost_ts}'):
                            st.last_alert_at = now
                            st.pending_alert = None
                            _last_retry_at.pop(account_id, None)
                            await _persist(account_id, st)
                        else:
                            _last_retry_at[account_id] = now
                        return
                    if (st.last_alert_at is None or now - st.last_alert_at >= REMIND_INTERVAL_SECONDS) and (not _in_retry_cooldown(account_id, now)):
                            bucket = int(now // REMIND_INTERVAL_SECONDS)
                            if await _deliver(_lost_text(display_name), f'funpay_auth:remind:{account_id}:{bucket}'):
                                st.last_alert_at = now
                                _last_retry_at.pop(account_id, None)
                                await _persist(account_id, st)
                            else:
                                _last_retry_at[account_id] = now
async def observe_profile(account: Any, profile: Dict[str, Any]) -> None:
    acc_id = getattr(account, 'id', None)
    if not acc_id:
        return
    else:
        acc_name = getattr(account, 'name', None)
        if isinstance(profile, dict) and profile.get('authenticated'):
            await record_ok(int(acc_id), account_name=acc_name)
        else:
            if is_profile_auth_error(profile):
                await record_auth_failed(int(acc_id), account_name=acc_name, reason='profile_unauthenticated')
async def observe_runner(account_id: int, runner_resp: Dict[str, Any], account_name: Optional[str]=None) -> None:
    if isinstance(runner_resp, dict) and runner_resp.get('error') == 'unauthorized':
            await record_auth_failed(account_id, account_name=account_name, reason='runner_unauthorized')
async def observe_call(account: Any, coro: Awaitable[_T], *, record_success: bool=True) -> _T:
    acc_id = getattr(account, 'id', None)
    acc_name = getattr(account, 'name', None)
    try:
        res = await coro
    except RuntimeError as exc:
        if acc_id and is_runtime_auth_error(exc):
                await record_auth_failed(int(acc_id), account_name=acc_name, reason='connector_runtime_auth_error')
        raise
    if record_success and acc_id:
            await record_ok(int(acc_id), account_name=acc_name)
    return res
async def observe_failure(account: Any, coro: Awaitable[_T]) -> _T:
    return await observe_call(account, coro, record_success=False)