# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/steam_rent_timer.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

# ***<module>: Failure: Different bytecode
from __future__ import annotations
import asyncio
import html
import logging
from datetime import datetime, timedelta
from typing import Any, Dict, Optional
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.background import spawn
from app.core.i18n import tr
from app.db.session import async_session_factory
from app.models.order import Order, OrderStatus
from app.models.rent import RentAccount, RentAccountStatus, RentExtension, RentSession, RentSessionStatus
from app.models.review import Review
from app.plugins import steam_rent_texts as T
from app.plugins.messages import say
from app.plugins.steam_rent_periods import flag
from app.services import steam_rent_return
from app.services import steam_rent_store as store
from app.services.steam_rent_refunds import refund_revenue_of_ended, revenue_minus
logger = logging.getLogger(__name__)
WARN_BEFORE = timedelta(minutes=10)
PASS_EVERY_SECONDS = 60
async def _settings(db: AsyncSession) -> Dict[str, Any]:
    from app.plugins import catalog
    plugin = catalog.get('steam_rent')
    if plugin is not None:
        return (await catalog.load(db, plugin)).settings
    else:
        return {}
async def _tell_buyer(db: AsyncSession, order: Order, text: str) -> None:
    from app.services import plugin_dispatch
    try:
        await plugin_dispatch._send(db, order, text)
    except Exception:
        logger.warning(f'[SteamRent] message to the buyer of order {order.external_order_id} not sent', exc_info=True)
async def _alert(text: str, key: str) -> None:
    # irreducible cflow, using cdg fallback
    try:
        from app.services.telegram_notifier import TelegramNotifier
        await TelegramNotifier.send_message(text, dedupe_key=key)
    except Exception:
        logger.warning('[SteamRent] Telegram alert not sent', exc_info=True)
# return {'notify_reset_needed': True, 'settings': None}
async def _end(db: AsyncSession, session: RentSession, order: Order, now: datetime, reason: str, *, notify_reset_needed: bool, settings: Optional[Dict[str, Any]]) -> tuple[bool, bool]:
    cond = [RentSession.id == session.id, RentSession.status == RentSessionStatus.ACTIVE.value]
    if reason == 'time':
        cond.append(RentSession.ends_at <= now)
    account = await db.get(RentAccount, session.account_id) if session.account_id is not None else None
    has_mafile = bool(account is not None and account.mafile_encrypted)
    reset_state = 'pending' if has_mafile else 'failed'
    res = await db.execute(update(RentSession).where(*cond).values(status=RentSessionStatus.ENDED.value, ended_at=now, end_reason=reason, reset_status=reset_state, updated_at=now, **{'revenue_rub': revenue_minus(order.total_price)} if reason == 'refund' else {}).execution_options(synchronize_session=False))
    if getattr(res, 'rowcount', 0) != 1:
        await db.rollback()
        return (False, False)
    else:
        await db.execute(update(Order).where(Order.id == order.id).values(delivery_payload_delivered=tr('Аренда закончилась — данные доступа удалены.')).execution_options(synchronize_session=False))
        if account is not None:
            if has_mafile:
                await db.execute(update(RentAccount).where(RentAccount.id == account.id, RentAccount.status == RentAccountStatus.RENTED.value).values(status=RentAccountStatus.RESETTING.value, reset_attempts=0, next_reset_at=now, last_reset_error='', updated_at=now).execution_options(synchronize_session=False))
            else:
                await store.move(db, account.id, (RentAccountStatus.RENTED.value,), RentAccountStatus.NEEDS_RESET.value)
        await db.commit()
        await db.refresh(session)
        if account is not None:
            await db.refresh(account)
        buyer_text = say(settings or {}, T.MSG_REFUNDED if reason == 'refund' else T.MSG_ENDED, order=order.external_order_id or order.id)
        await _tell_buyer(db, order, buyer_text)
        if not has_mafile and notify_reset_needed:
                title = account.title if account is not None else f'#{session.account_id}'
                login = store.login_of(account) if account is not None else ''
                name = html.escape(f'{title} ({login})' if login else title)
                order_ref = html.escape(order.external_order_id or str(order.id))
                if reason == 'refund':
                    alert = tr('🔑 Возврат по заказу {order}: аренда аккаунта «{account}» прервана. Смените пароль и выйдите на всех устройствах в Steam, потом нажмите «Готово» в панели (Плагины → Аренда Steam → Аккаунты).', order=order_ref, account=name)
                else:
                    alert = tr('🔑 Аренда по заказу {order} закончилась: аккаунт «{account}». Смените пароль и выйдите на всех устройствах в Steam, потом нажмите «Готово» в панели (Плагины → Аренда Steam → Аккаунты).', order=order_ref, account=name)
                await _alert(alert, key=f'steam_rent_end_{session.id}')
        return (True, has_mafile)
# return (None,)
async def _warn(db: AsyncSession, session: RentSession, order: Order, now: datetime, settings: Optional[Dict[str, Any]]) -> bool:
    res = await db.execute(update(RentSession).where(RentSession.id == session.id, RentSession.status == RentSessionStatus.ACTIVE.value, RentSession.warned_at.is_(None), RentSession.ends_at == session.ends_at).values(warned_at=now).execution_options(synchronize_session=False))
    await db.commit()
    if getattr(res, 'rowcount', 0) != 1:
        return False
    else:
        await db.refresh(session)
        from app.plugins.steam_rent import msk
        await _tell_buyer(db, order, say(settings or {}, T.MSG_WARN, end=msk(session.ends_at), order=order.external_order_id or order.id))
        return True
pass
async def _bonus(db: AsyncSession, session: RentSession, order: Order, hours: int, now: datetime, settings: Optional[Dict[str, Any]]) -> bool:
    res = await db.execute(update(RentSession).where(RentSession.id == session.id, RentSession.status == RentSessionStatus.ACTIVE.value, RentSession.bonus_hours == 0, RentSession.ends_at == session.ends_at).values(ends_at=store.aware(session.ends_at) + timedelta(hours=hours), bonus_hours=hours, warned_at=None, updated_at=now).execution_options(synchronize_session=False))
    await db.commit()
    if getattr(res, 'rowcount', 0) != 1:
        return False
    else:
        await db.refresh(session)
        from app.plugins.steam_rent import msk
        await _tell_buyer(db, order, say(settings or {}, T.MSG_BONUS, hours=hours, end=msk(session.ends_at)))
        return True
async def _apply_refunded_extensions(db: AsyncSession, active_ids: list[int], now: datetime) -> bool:
    if not active_ids:
        return False
    else:
        ext_rows = (await db.execute(select(RentExtension, Order.total_price).join(Order, Order.id == RentExtension.order_id).where(RentExtension.session_id.in_(active_ids), RentExtension.refunded_at.is_(None), Order.status == OrderStatus.REFUNDED.value))).all()
        changed = False
        for ext, ext_price in ext_rows:
            res = await db.execute(update(RentExtension).where(RentExtension.id == ext.id, RentExtension.refunded_at.is_(None)).values(refunded_at=now).execution_options(synchronize_session=False))
            if getattr(res, 'rowcount', 0) != 1:
                await db.rollback()
                continue
            else:
                sess = await db.get(RentSession, ext.session_id)
                if sess is not None and sess.status == RentSessionStatus.ACTIVE.value:
                        new_end = store.aware(sess.ends_at) - timedelta(hours=ext.hours)
                        new_hours = max(0, int(sess.hours) - int(ext.hours))
                        new_rev = max(0.0, float(sess.revenue_rub or 0.0) - float(ext_price or 0.0))
                        moved = await db.execute(update(RentSession).where(RentSession.id == sess.id, RentSession.status == RentSessionStatus.ACTIVE.value, RentSession.ends_at == sess.ends_at).values(ends_at=new_end, hours=new_hours, revenue_rub=new_rev, warned_at=None, updated_at=now).execution_options(synchronize_session=False))
                        if getattr(moved, 'rowcount', 0) != 1:
                            await db.rollback()
                            continue
                        else:
                            changed = True
                await db.commit()
                if sess is not None:
                    await db.refresh(sess)
        return changed
async def tick(db: AsyncSession) -> Dict[str, int]:
    # irreducible cflow, using cdg fallback
    # ***<module>.tick: Failure: Compilation Error
    out = {'warned': 0, 'ended': 0, 'bonus': 0}
    now = store.utcnow()
    rows = (await db.execute(select(RentSession, Order).join(Order, Order.id == RentSession.order_id).where(RentSession.status == RentSessionStatus.ACTIVE.value).execution_options(populate_existing=True))).all()
    need_auto = False
    if rows:
        if await _apply_refunded_extensions(db, [s.id for s, _ in rows], now):
            rows = (await db.execute(select(RentSession, Order).join(Order, Order.id == RentSession.order_id).where(RentSession.status == RentSessionStatus.ACTIVE.value).execution_options(populate_existing=True))).all()
        settings = await _settings(db)
        from app.plugins.steam_rent import number
        notify_reset = flag(settings.get('notify_on_reset_needed'), default=True)
        bonus_hours = int(number(settings.get('review_bonus_hours')))
        reviewed = set()
        if bonus_hours > 0:
            min_stars = int(number(settings.get('review_bonus_min_stars'), 5))
            waiting = [o.external_order_id for s, o in rows if s.bonus_hours == 0 and o.external_order_id]
            if waiting:
                reviewed = set((await db.execute(select(Review.external_order_id).where(Review.external_order_id.in_(waiting), Review.rating >= min_stars, Review.removed.is_(False)))).scalars().all())
        for session, order in rows:
                    if order.status == OrderStatus.REFUNDED.value:
                        ended, auto = await _end(db, session, order, now, 'refund', notify_reset_needed=notify_reset, settings=settings)
                        out['ended'] += int(ended)
                        need_auto = need_auto or auto
                        if bonus_hours > 0 and session.bonus_hours == 0 and (order.external_order_id in reviewed) and (store.aware(session.ends_at) > now):
                                        out['bonus'] += int(await _bonus(db, session, order, bonus_hours, now, settings))
                        ends = store.aware(session.ends_at)
                        if ends <= now:
                            ended, auto = await _end(db, session, order, now, 'time', notify_reset_needed=notify_reset, settings=settings)
                            out['ended'] += int(ended)
                            need_auto = need_auto or auto
                        else:
                            if ends - WARN_BEFORE <= now and session.warned_at is None:
                                    out['warned'] += int(await _warn(db, session, order, now, settings))
        await refund_revenue_of_ended(db, now)
        if need_auto or await store.due_for_reset(db, now):
            steam_rent_return.schedule_due_resets()
        return out
                        except Exception:
                            logger.exception(f'[SteamRent] rent #{session.id} (order {order.external_order_id}) failed in the pass')
                            await db.rollback()
class SteamRentTimer:
    _task: Optional['asyncio.Task[Any]'] = None
    @classmethod
    async def _loop(cls) -> None:
        # irreducible cflow, using cdg fallback
        # ***<module>.SteamRentTimer._loop: Failure: Different control flow
        if False:
            try:
                async with async_session_factory() as db:
                    await tick(db)
            except Exception:
                logger.exception('[SteamRent] timer pass failed')
                await asyncio.sleep(PASS_EVERY_SECONDS)
    @classmethod
    async def start(cls) -> None:
        if cls._task is None or cls._task.done():
            cls._task = spawn(cls._loop(), name='steam_rent_timer')
    @classmethod
    async def stop(cls) -> None:
        if cls._task is not None and (not cls._task.done()):
                cls._task.cancel()
        cls._task = None
        await steam_rent_return.stop()