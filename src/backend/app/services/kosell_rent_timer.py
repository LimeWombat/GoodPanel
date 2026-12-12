# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/kosell_rent_timer.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from __future__ import annotations
import asyncio
import html
import logging
from datetime import datetime, timedelta
from typing import Any, Callable, Dict, Optional
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession
from app.connectors.kosell_client import KosellClient, KosellError, clean_api_key, find_product
from app.core.background import spawn
from app.core.crypto import encrypt_secret
from app.core.i18n import tr
from app.db.session import async_session_factory
from app.models import kosell as kosell_model
from app.models.kosell import KosellRental, KosellRentalKind, KosellRentalStatus, aware
from app.models.order import Order, OrderStatus
from app.models.product import Product
from app.plugins import kosell_rent_texts as T
from app.plugins.messages import say
from app.plugins.seller import Outcome, PluginResult
logger = logging.getLogger(__name__)
WARN_BEFORE = timedelta(minutes=10)
PASSWORD_WAIT_LIMIT = timedelta(minutes=15)
PASS_EVERY_SECONDS = 60
def _rub(value: Any) -> str:
    return f'{float(value or 0):.2f}'.rstrip('0').rstrip('.')
def _client(api_key: str) -> KosellClient:
    return KosellClient(api_key)
async def _settings(db: AsyncSession) -> Dict[str, Any]:
    from app.plugins import catalog
    plugin = catalog.get('kosell_rent')
    return (await catalog.load(db, plugin)).settings if plugin is not None else {}
async def _tell_buyer(db: AsyncSession, order: Order, text: str) -> None:
    from app.services import plugin_dispatch
    try:
        await plugin_dispatch._send(db, order, text)
    except Exception:
        logger.warning(f'[KOSell] message to buyer of order {order.external_order_id} not sent', exc_info=True)
async def _alert(text: str, key: str) -> None:
    # irreducible cflow, using cdg fallback
    try:
        from app.services.telegram_notifier import TelegramNotifier
        await TelegramNotifier.send_message(text, dedupe_key=key)
    except Exception:
        logger.warning('[KOSell] Telegram alert not sent', exc_info=True)
async def alert_recovered(order: Order, uid: str) -> None:
    text = tr('KOSell: аренда найдена после потери ответа (заказ {order}, аренда {uid})', order=order.external_order_id or str(order.id), uid=uid)
    await _alert(text, key=f'kosell_recovered_{order.id}')
async def title_for_product(client_fn: Callable[[Dict[str, Any]], KosellClient], settings: Dict[str, Any], ks_pid: int, fallback: str) -> str:
    # irreducible cflow, using cdg fallback
    # ***<module>.title_for_product: Failure: Compilation Error
    if clean_api_key(settings.get('api_key')):
        prod = find_product(await client_fn(settings).products(), ks_pid)
        if prod and prod.get('name'):
            return str(prod['name'])
            return fallback
                except KosellError:
                    logger.warning('[KOSell] cached products lookup failed for title')
async def check_password_progress(db: AsyncSession, order: Order, product: Product, settings: Dict[str, Any], client_fn: Callable[[Dict[str, Any]], KosellClient], supplier_prefix: str) -> Optional[PluginResult]:
    row = await kosell_model.by_order(db, order.id)
    if row is None or not row.rental_uid:
        return PluginResult(Outcome.MANUAL, reason=tr('нет записи аренды KOSell для заказа'))
    else:
        pw = ''
        try:
            pw = str((await client_fn(settings).credentials(row.rental_uid)).get('steam_password') or '').strip()
        except KosellError as e:
            logger.warning('[KOSell] check_progress credentials(%s): %s', row.rental_uid, e.code)
        now = kosell_model.utcnow()
        if pw:
            row.password_encrypted, row.updated_at = (encrypt_secret(pw), now)
            await db.commit()
            title = await title_for_product(client_fn, settings, row.kosell_product_id, product.name or '')
            msg = T.delivery_text(title, row.steam_login or '', pw, row.hours, row.expires_at or now, settings)
            sid = f'{supplier_prefix}{row.rental_uid}'
            return PluginResult(Outcome.DELIVERED, message=msg, supplier_order_id=sid, cost_rub=row.cost_rub)
        else:
            if now - aware(row.created_at) > PASSWORD_WAIT_LIMIT:
                why = tr('KOSell не выдал пароль — отправьте покупателю вручную (логин: {login})', login=row.steam_login or '?')
                return PluginResult(Outcome.MANUAL, reason=why)
async def _end_rental(db: AsyncSession, rental: KosellRental, order: Order, now: datetime, reason: str, settings: Dict[str, Any]) -> bool:
    cond = [KosellRental.id == rental.id, KosellRental.status == KosellRentalStatus.ACTIVE.value]
    if reason == 'time':
        cond.append(KosellRental.expires_at <= now)
    res = await db.execute(update(KosellRental).where(*cond).values(status=KosellRentalStatus.ENDED.value, ended_at=now, end_reason=reason, updated_at=now).execution_options(synchronize_session=False))
    if getattr(res, 'rowcount', 0) != 1:
        await db.rollback()
        return False
    else:
        await db.execute(update(Order).where(Order.id == order.id).values(delivery_payload_delivered=tr('Аренда закончилась — данные доступа удалены.')).execution_options(synchronize_session=False))
        await db.commit()
        await db.refresh(rental)
        if reason == 'refund' and rental.rental_uid:
                api_key = clean_api_key(settings.get('api_key'))
                terminated = False
                err_note = ''
                if api_key:
                    try:
                        await _client(api_key).terminate(rental.rental_uid)
                        terminated = True
                    except KosellError as e:
                        err_note = e.code
                    else:
                        pass
                else:
                    err_note = 'no_api_key'
                if not terminated:
                    order_ref = html.escape(order.external_order_id or str(order.id))
                    uid_ref = html.escape(rental.rental_uid)
                    await _alert(tr('🔑 Возврат по заказу {order} (аренда KOSell {uid}): не удалось завершить автоматически ({error}) — завершите аренду вручную на KOSell.', order=order_ref, uid=uid_ref, error=html.escape(err_note)), key=f'kosell_terminate_{rental.rental_uid}')
        buyer_msg = say(settings, T.MSG_REFUNDED if reason == 'refund' else T.MSG_ENDED, order=order.external_order_id or order.id)
        await _tell_buyer(db, order, buyer_msg)
        return True
async def _warn_rental(db: AsyncSession, rental: KosellRental, order: Order, now: datetime, settings: Dict[str, Any]) -> bool:
    if rental.expires_at is None:
        return False
    else:
        res = await db.execute(update(KosellRental).where(KosellRental.id == rental.id, KosellRental.status == KosellRentalStatus.ACTIVE.value, KosellRental.warned_at.is_(None), KosellRental.expires_at == rental.expires_at).values(warned_at=now).execution_options(synchronize_session=False))
        await db.commit()
        if getattr(res, 'rowcount', 0) != 1:
            return False
        else:
            await db.refresh(rental)
            await _tell_buyer(db, order, say(settings, T.MSG_WARN, end=kosell_model.msk(rental.expires_at), order=order.external_order_id or order.id))
            return True
async def _undo_extension(db: AsyncSession, ext: KosellRental, order: Order, now: datetime, settings: Dict[str, Any]) -> bool:
    res = await db.execute(update(KosellRental).where(KosellRental.id == ext.id, KosellRental.end_reason == 'merged').values(end_reason='merged_refunded', updated_at=now).execution_options(synchronize_session=False))
    await db.commit()
    if getattr(res, 'rowcount', 0) != 1:
        return False
    else:
        outcome, parent = await kosell_model.shift_active_rent(db, ext.parent_id, -ext.hours, now) if ext.parent_id else (kosell_model.NOT_ACTIVE, None)
        if outcome == kosell_model.CONFLICT:
            await db.execute(update(KosellRental).where(KosellRental.id == ext.id, KosellRental.end_reason == 'merged_refunded').values(end_reason='merged', updated_at=now).execution_options(synchronize_session=False))
            await db.commit()
            logger.warning(f'[KOSell] refunded extension #{ext.id}: parent write kept losing the race, will retry')
            return False
        else:
            order_ref = html.escape(order.external_order_id or str(order.id))
            parent_end = aware(parent.expires_at) if parent is not None and parent.expires_at is not None else None
            if outcome == kosell_model.NOT_ACTIVE:
                await _alert(tr('🔑 Возврат продления, заказ {order}\nПокупатель вернул деньги за продление аренды на {hours} ч.\n• Аренда в панели уже закончилась.\n• Аренда на KOSell тоже уже закончилась, продление ({cost} ₽) не вернуть.', order=order_ref, hours=ext.hours, cost=_rub(ext.cost_rub)), key=f'kosell_ext_refund_{ext.id}')
                return True
            else:
                if parent_end is not None and parent_end <= now:
                    panel_line = tr('• Аренду в панели завершили, коды больше не выдаются.')
                    kosell_end = parent_end + timedelta(hours=ext.hours)
                else:
                    panel_line = tr('• Аренду в панели укоротили: теперь она до {new_end}, после этого коды не выдаются.', new_end=kosell_model.msk(parent_end) if parent_end else '—')
                    kosell_end = parent_end + timedelta(hours=ext.hours) if parent_end else None
                await _alert(tr('🔑 Возврат продления, заказ {order}\nПокупатель вернул деньги за продление аренды на {hours} ч.\n{panel_line}\n• На KOSell продление уже оплачено ({cost} ₽), их не вернуть. Там аренда идёт до {kosell_end} — если не хотите, чтобы покупатель доиграл, завершите её на KOSell вручную.', order=order_ref, hours=ext.hours, panel_line=panel_line, cost=_rub(ext.cost_rub), kosell_end=kosell_model.msk(kosell_end) if kosell_end else '—'), key=f'kosell_ext_refund_{ext.id}')
                if parent is not None and parent.expires_at is not None and (aware(parent.expires_at) <= now):
                            parent_order = await db.get(Order, parent.order_id)
                            if parent_order is not None:
                                await _end_rental(db, parent, parent_order, now, 'time', settings)
                return True
async def _refunded_extensions(db: AsyncSession, now: datetime, settings_loader: Callable[[], Any]) -> int:
    rows = (await db.execute(select(KosellRental, Order).join(Order, Order.id == KosellRental.order_id).where(KosellRental.kind == KosellRentalKind.EXTEND.value, KosellRental.end_reason == 'merged', Order.status == OrderStatus.REFUNDED.value).execution_options(populate_existing=True))).all()
    if not rows:
        return 0
    else:
        settings, done = (await settings_loader(), 0)
        for ext, order in rows:
            try:
                done += int(await _undo_extension(db, ext, order, now, settings))
            except Exception:
                logger.exception(f'[KOSell] refunded extension #{ext.id} (order {order.external_order_id}) failed')
                await db.rollback()
            else:
                pass
        return done
async def tick(db: AsyncSession) -> Dict[str, int]:
    # irreducible cflow, using cdg fallback
    # ***<module>.tick: Failure: Compilation Error
    out = {'warned': 0, 'ended': 0}
    now = kosell_model.utcnow()
    out['extension_refunds'] = await _refunded_extensions(db, now, lambda /: _settings(db))
    rows = (await db.execute(select(KosellRental, Order).join(Order, Order.id == KosellRental.order_id).where(KosellRental.status == KosellRentalStatus.ACTIVE.value, KosellRental.kind == KosellRentalKind.RENT.value).execution_options(populate_existing=True))).all()
    if not rows:
        return out
    else:
        settings = await _settings(db)
        for rental, order in rows:
                if order.status == OrderStatus.REFUNDED.value:
                    out['ended'] += int(await _end_rental(db, rental, order, now, 'refund', settings))
                    if rental.expires_at is None:
                        continue
                        exp = aware(rental.expires_at)
                        if exp <= now:
                            out['ended'] += int(await _end_rental(db, rental, order, now, 'time', settings))
                        else:
                            if exp - WARN_BEFORE <= now and rental.warned_at is None:
                                    out['warned'] += int(await _warn_rental(db, rental, order, now, settings))
            return out
                        except Exception:
                            logger.exception(f'[KOSell] rental #{rental.id} (order {order.external_order_id}) failed in timer pass')
                            await db.rollback()
class KosellRentTimer:
    _task: Optional['asyncio.Task[Any]'] = None
    @classmethod
    async def _loop(cls) -> None:
        # irreducible cflow, using cdg fallback
        # ***<module>.KosellRentTimer._loop: Failure: Different control flow
        if False:
            try:
                async with async_session_factory() as db:
                    await tick(db)
            except Exception:
                logger.exception('[KOSell] timer pass failed')
                await asyncio.sleep(PASS_EVERY_SECONDS)
    @classmethod
    async def start(cls) -> None:
        if cls._task is None or cls._task.done():
            cls._task = spawn(cls._loop(), name='kosell_rent_timer')
    @classmethod
    async def stop(cls) -> None:
        if cls._task is not None and (not cls._task.done()):
                cls._task.cancel()
        cls._task = None