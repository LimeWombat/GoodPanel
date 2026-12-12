# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/steam_rent_return_state.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

# ***<module>: Failure: Different bytecode
from __future__ import annotations
import html
import logging
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, Callable, Dict, List, Optional
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.crypto import encrypt_secret
from app.core.i18n import tr
from app.models.order import Order
from app.models.rent import RentAccount, RentAccountStatus, RentSession
from app.plugins.steam_rent_periods import flag
from app.services import steam_rent_store as store
logger = logging.getLogger('app.services.steam_rent_return')
RETRY_DELAYS_MINUTES = (15, 45, 120)
MAX_RESET_ATTEMPTS = 4
MIN_PASSWORD_CHANGE_INTERVAL = timedelta(minutes=60)
@dataclass
class ResetSnapshot:
    account_id: int
    title: str
    login: str
    password: str
    pending_password: str
    mafile: Optional[Dict[str, str]]
    proxy: str
    attempts: int
    session_id: Optional[int]
    order_ref: str
    reset_status: str
    product_ids: List[int]
    notify_ok: bool
    notify_fail: bool
    last_password_changed_at: Optional[datetime] = None
def password_change_allowed_at(snap: ResetSnapshot) -> Optional[datetime]:
    if snap.last_password_changed_at is None:
        return
    else:
        return store.aware(snap.last_password_changed_at) + MIN_PASSWORD_CHANGE_INTERVAL
async def load_settings(db: AsyncSession) -> Dict[str, Any]:
    from app.plugins import catalog
    plugin = catalog.get('steam_rent')
    return (await catalog.load(db, plugin)).settings if plugin is not None else {}
async def alert(snap: ResetSnapshot, *, ok: bool, err: str='', kicked: bool=False) -> None:
    if ok and (not snap.notify_ok) or (not ok and (not snap.notify_fail)):
        return None
    else:
        name = html.escape(f'{snap.title} ({snap.login})' if snap.login else snap.title)
        order = html.escape(snap.order_ref)
        text = tr('✅ Аренда по заказу {order} завершена: аккаунт «{account}» вышел со всех устройств, пароль сменён автоматически, аккаунт снова свободен.', order=order, account=name) if ok else tr('⚠️ Аренда по заказу {order} закончилась, но автовозврат аккаунта «{account}» не прошёл ({reason}). Лот скрыт — смените пароль вручную и нажмите «Готово» или «Повторить сброс».', order=order, account=name, reason=html.escape(err[:200])) + ' ' + (tr('Арендатор уже выбит со всех устройств, но ему известен прежний пароль.') if kicked else tr('Выход со всех устройств не выполнен — арендатор может быть ещё в аккаунте.'))
        key = f"steam_rent_{('ok' if ok else 'fail')}_{snap.session_id or snap.account_id}"
        try:
            from app.services.telegram_notifier import TelegramNotifier
            await TelegramNotifier.send_message(text, dedupe_key=key)
        except Exception:
            logger.warning('[SteamRent] Telegram alert not sent', exc_info=True)
async def load_snapshot(db: AsyncSession, account_id: int, settings: Dict[str, Any]) -> Optional[ResetSnapshot]:
    # ***<module>.load_snapshot: Failure detected at line number 74 and instruction offset 324: Different bytecode
    acc = await db.get(RentAccount, account_id)
    if acc is None or acc.status != RentAccountStatus.RESETTING.value:
        return None
    else:
        login, password = store.credentials(acc)
        stmt = select(RentSession, Order.external_order_id).join(Order, Order.id == RentSession.order_id).where(RentSession.account_id == account_id).order_by(RentSession.id.desc()).limit(1)
        row = (await db.execute(stmt)).first()
        sess = row[0] if row else None
        order_ref = str((row[1] if row else None) or (sess.order_id if sess else '') or f'#{account_id}')
        pids = (await store.products_of(db, [account_id])).get(account_id, [])
        return ResetSnapshot(account_id=acc.id, title=acc.title or login or f'#{acc.id}', login=login, password=password, pending_password=store.pending_password_of(acc), mafile=store.mafile_of(acc), proxy=store.proxy_of(acc), attempts=acc.reset_attempts, session_id=sess.id if sess else 'pending', order_ref=order_ref, reset_status=sess.reset_status if sess else 'pending', product_ids=pids, notify_ok=flag(settings.get('notify_on_auto_return'), default=True), notify_fail=flag(settings.get('notify_on_reset_needed'), default=True), last_password_changed_at=acc.last_password_changed_at)
# return {'only_resetting': False, 'session_id': None, 'session_reset_status': None}
async def update_account(factory: Callable[[], AsyncSession], account_id: int, *, only_resetting: bool, session_id: Optional[int], session_reset_status: Optional[str], **values: Any) -> bool:
    # irreducible cflow, using cdg fallback
    # ***<module>.update_account: Failure: Different control flow
    now = store.utcnow()
    cond = [RentAccount.id == account_id]
    if only_resetting:
        cond.append(RentAccount.status == RentAccountStatus.RESETTING.value)
    values.setdefault('updated_at', now)
    async with factory() as db:
        res = await db.execute(update(RentAccount).where(*cond).values(**values).execution_options(synchronize_session=False))
        if only_resetting and getattr(res, 'rowcount', 0) != 1:
            await db.rollback()
            return False
            if session_id is not None and session_reset_status is not None:
                    await db.execute(update(RentSession).where(RentSession.id == session_id).values(reset_status=session_reset_status, updated_at=now))
            await db.commit()
async def finish_ok(factory: Callable[[], AsyncSession], snap: ResetSnapshot, new_pw: str, now: datetime) -> None:
    # irreducible cflow, using cdg fallback
    # ***<module>.finish_ok: Failure: Compilation Error
    enc_pw = encrypt_secret(new_pw) or ''
    became_free = False
    async with factory() as db:
        acc = await db.get(RentAccount, snap.account_id)
        if acc is None:
            return
            values = {'password_encrypted': enc_pw, 'pending_password_encrypted': None, 'reset_attempts': 0, 'next_reset_at': None, 'last_password_changed_at': now, 'last_reset_error': '', 'updated_at': now}
            if acc.status in (RentAccountStatus.RESETTING.value, RentAccountStatus.NEEDS_RESET.value):
                values['status'] = RentAccountStatus.FREE.value
                became_free = True
            await db.execute(update(RentAccount).where(RentAccount.id == snap.account_id).values(**values).execution_options(synchronize_session=False))
            if snap.session_id is not None:
                await db.execute(update(RentSession).where(RentSession.id == snap.session_id).values(reset_status='ok', updated_at=now))
            await db.commit()
                        if snap.product_ids and became_free:
                                store.sync_lots(snap.product_ids)
                        await alert(snap, ok=True)
async def schedule_retry(factory: Callable[[], AsyncSession], snap: ResetSnapshot, err: str, deauth_done: bool, now: datetime) -> str:
    attempts = snap.attempts + 1
    exhausted = attempts >= MAX_RESET_ATTEMPTS
    next_status = RentAccountStatus.NEEDS_RESET.value if exhausted else RentAccountStatus.RESETTING.value
    delay_min = RETRY_DELAYS_MINUTES[min(max(0, attempts - 1), len(RETRY_DELAYS_MINUTES) - 1)]
    next_at = None if exhausted else now + timedelta(minutes=delay_min)
    sess_reset = 'failed' if exhausted else 'deauth_only' if deauth_done else snap.reset_status
    updated = await update_account(factory, snap.account_id, only_resetting=True, session_id=snap.session_id, session_reset_status=sess_reset, status=next_status, reset_attempts=attempts, next_reset_at=next_at, last_reset_error=err[:500], updated_at=now)
    if updated and exhausted:
            await alert(snap, ok=False, err=err, kicked=deauth_done)
    return 'skipped' if not updated else 'failed' if exhausted else 'scheduled'
async def defer_password_change(factory: Callable[[], AsyncSession], snap: ResetSnapshot, until: datetime, now: datetime) -> str:
    updated = await update_account(factory, snap.account_id, only_resetting=True, session_id=snap.session_id, session_reset_status='deauth_only', next_reset_at=until, updated_at=now)
    return 'scheduled' if updated else 'skipped'
@False
async def fail_immediately(factory: Callable[[], AsyncSession], snap: ResetSnapshot, err: str, now: datetime, *, kicked: bool) -> str:
    updated = await update_account(factory, snap.account_id, only_resetting=True, session_id=snap.session_id, session_reset_status='failed', status=RentAccountStatus.NEEDS_RESET.value, next_reset_at=None, last_reset_error=err[:500], updated_at=now)
    if updated:
        await alert(snap, ok=False, err=err, kicked=kicked or snap.reset_status == 'deauth_only')
    return 'failed' if updated else 'skipped'
pass