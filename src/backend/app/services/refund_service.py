# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/refund_service.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import html
import logging
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Any, Dict, Iterator, List, Optional, Set
import httpx
from sqlalchemy import inspect as sa_inspect
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.i18n import tr
from app.models.marketplace_account import MarketplaceAccount
from app.models.order import Order, OrderStatus
from app.services import money_journal
from app.services.funpay_order_status import SUPPLIER_OWNED, note_supplier_refund
from app.services.marketplace_delivery import MarketplaceDelivery
from app.services.review_sync import funpay_connector, ggsel_client
logger = logging.getLogger(__name__)
PLATI_OFFICE_URL = 'https://my.digiseller.com/inside/'
_in_progress: Set[int] = set()
_allow_reserving_var: ContextVar[bool] = ContextVar('refund_allow_reserving', default=False)
@contextmanager
def allow_reserving() -> Iterator[None]:
    token = _allow_reserving_var.set(True)
    try:
        yield
    finally:
        _allow_reserving_var.reset(token)
class RefundError(Exception):
    pass
def platform_order_id(order: Order) -> str:
    raw = str(order.external_order_id or '').strip()
    for prefix in ['gg-', 'gg_', 'plati-', 'fp-', '#']:
        if raw.lower().startswith(prefix):
            return raw[len(prefix):]
    return raw
async def _account(db: AsyncSession, order: Order) -> Optional[MarketplaceAccount]:
    if order.marketplace_account_id:
        acc = await db.get(MarketplaceAccount, order.marketplace_account_id)
        if acc is not None:
            return acc
    return (await db.execute(select(MarketplaceAccount).where(MarketplaceAccount.marketplace == order.marketplace, MarketplaceAccount.is_active == True).order_by(MarketplaceAccount.id))).scalars().first()
def _money(value: float, currency: Optional[str]) -> str:
    cur = (currency or 'RUB').upper()
    if cur in ['RUB', 'RUR']:
        return f'{value:g} ₽'
    else:
        return f'{value:g} {cur}'
def _no(reason: str, site_url: Optional[str]=None) -> Dict[str, Any]:
    return {'supported': False, 'reason': reason, 'site_url': site_url}
async def quote(db: AsyncSession, order: Order, amount: Optional[float]=None) -> Dict[str, Any]:
    pid = platform_order_id(order)
    if str(order.status).lower() == OrderStatus.REFUNDED.value:
        return _no(tr('Деньги по этому заказу уже возвращены'))
    else:
        if not _allow_reserving_var.get() and str(order.status).lower() == OrderStatus.RESERVING.value:
            return _no(tr('Заказ сейчас выкупается у поставщика — подождите завершения перед возвратом'))
        else:
            if order.marketplace == 'digiseller':
                return _no(tr('Plati не даёт делать возврат через API. Верните деньги в кабинете Digiseller: найдите заказ по номеру в поиске сверху и нажмите возврат в карточке заказа.'), PLATI_OFFICE_URL)
            else:
                if order.marketplace not in ['funpay', 'ggsel']:
                    return _no(tr('Возврат для площадки {marketplace} не поддерживается', marketplace=order.marketplace))
                else:
                    account = await _account(db, order)
                    if account is None:
                        return _no(tr('Аккаунт площадки этого заказа не подключён к панели'))
                    else:
                        notes = []
                        if order.marketplace == 'funpay':
                            full = round(float(order.total_price or 0), 2)
                            if amount is not None and abs(amount - full) > 0.01:
                                raise RefundError(tr('FunPay возвращает только всю сумму заказа'))
                            else:
                                notes = [tr('Покупателю вернётся вся сумма заказа — {_money}, с вашего баланса FunPay.', _money=_money(full, order.currency)), tr('FunPay может удалить отзыв покупателя по этому заказу.'), tr('Отменить возврат нельзя.')]
                                return {'supported': True, 'marketplace': 'funpay', 'platform_order_id': pid, 'order_amount': full, 'currency': order.currency or 'RUB', 'amount': full, 'partial': False, 'charge': full, 'charge_currency': order.currency or 'RUB', 'notes': notes, 'site_url': f'https://funpay.com/orders/{pid}/'}
                        else:
                            client = await ggsel_client(account)
                            try:
                                card = await client.fetch_web_order(pid)
                            except RuntimeError as e:
                                raise RefundError(str(e)) from e
                            refund_info = card.get('refund') or {}
                            if refund_info.get('amount'):
                                return _no(tr('GGSel уже вернул по этому заказу {value} {value2}', value=refund_info.get('amount'), value2=refund_info.get('currency') or ''))
                            else:
                                full = round(float(card.get('amount') or order.total_price or 0), 2)
                                currency = str(card.get('currency') or order.currency or 'RUB')
                                take = full if amount is None else round(float(amount), 2)
                                if take <= 0 or take > full + 0.001:
                                    raise RefundError(tr('Сумма возврата должна быть от 0 до {full:g} {currency}', full=full, currency=currency))
                                else:
                                    try:
                                        calc = await client.refund_quote(pid, take)
                                    except RuntimeError as e:
                                        raise RefundError(str(e)) from e
                                    charge = round(float(calc.get('refund_amount') or 0), 2)
                                    notes = [tr('Покупателю вернётся {_money} в течение 5 дней.', _money=_money(take, currency)), tr('С вашего баланса GGSel спишется ${charge:.2f}. Комиссии GGSel и платёжной системы не возвращаются, разницу курса оплачиваете вы.', charge=charge), tr('Отменить возврат нельзя.')]
                                    return {'supported': True, 'marketplace': 'ggsel', 'platform_order_id': pid, 'order_amount': full, 'currency': currency, 'amount': take, 'partial': True, 'charge': charge, 'charge_currency': 'USD', 'notes': notes, 'site_url': f'https://seller.ggsel.com/orders/{pid}'}
async def _verified(order: Order, account: MarketplaceAccount) -> bool:
    # irreducible cflow, using cdg fallback
    # ***<module>._verified: Failure: Compilation Error
    pid = platform_order_id(order)
        if order.marketplace == 'funpay':
            conn = await funpay_connector(account)
            return (await conn.fetch_order_details(pid)).get('status') == 'refunded'
            card = await (await ggsel_client(account)).fetch_web_order(pid)
            return bool((card.get('refund') or {}).get('amount')) or 'refund' in str(card.get('status') or '').lower()
            except Exception:
                logger.warning(f'[Refund] could not re-read order {order.external_order_id} after the refund', exc_info=True)
                    return False
async def _notify(order: Order, q: Dict[str, Any], verified: bool) -> None:
    from app.services.telegram_notifier import MARKETPLACE_LABELS, TOPIC_IMPORTANT, TelegramNotifier
    charge = f"${q['charge']:.2f}" if q['charge_currency'] == 'USD' else f"{q['charge']:g} {q['charge_currency']}"
    text = tr('↩️ <b>Возврат из панели</b> · {value}\nЗаказ: <code>{value2}</code>\nТовар: {value3}\nПокупателю: {amount:g} {value4} · списано с баланса: {charge}\n', value=html.escape(MARKETPLACE_LABELS.get(order.marketplace, order.marketplace)), value2=html.escape(q['platform_order_id']), value3=html.escape(str(order.product_name or '')[:150]), amount=q['amount'], value4=html.escape(q['currency']), charge=charge) + ('' if verified else tr('\n⚠️ Площадка приняла возврат, но ещё не показала его в заказе — проверьте на сайте.'))
    try:
        await TelegramNotifier.send_message(text, topic=TOPIC_IMPORTANT)
    except Exception:
        logger.exception('Refund alert failed')
async def refund(db: AsyncSession, order: Order, amount: Optional[float], expected_charge: float) -> Dict[str, Any]:
    # irreducible cflow, using cdg fallback
    # ***<module>.refund: Failure: Different control flow
    if order.id in _in_progress:
        raise RefundError(tr('Возврат по этому заказу уже выполняется'))
    else:
        order_lock_key = str(order.external_order_id or order.id)
        lock_acquired = False
        _in_progress.add(order.id)
        order_lock = await MarketplaceDelivery._get_order_lock(order_lock_key, purchase=False)
        lock_acquired = True
        async with order_lock:
            if sa_inspect(order).persistent:
                await db.refresh(order)
            q = await quote(db, order, amount)
            if not q['supported']:
                raise RefundError(q['reason'])
            else:
                if abs(float(q['charge']) - float(expected_charge)) > 0.01:
                    raise RefundError(tr('Сумма списания изменилась: вы подтвердили {expected_charge:g}, сейчас {charge:g} {charge_currency}. Откройте возврат заново и проверьте.', expected_charge=expected_charge, charge=q['charge'], charge_currency=q['charge_currency']))
                else:
                    account = await _account(db, order)
                    assert account is not None
                    pid = q['platform_order_id']
                    logger.warning(f"[Refund] {order.marketplace} order {pid}: refunding {q['amount']} {q['currency']}, charge {q['charge']} {q['charge_currency']} (confirmed by the seller)")
            try:
                if order.marketplace == 'funpay':
                    await (await funpay_connector(account)).refund_order(pid)
                else:
                    await (await ggsel_client(account)).refund_order(pid, q['amount'])
            except RuntimeError as e:
                raise RefundError(tr('Площадка не выполнила возврат: {e}', e=e)) from e
            except httpx.TransportError as e:
                logger.warning(f'[Refund] {order.marketplace} order {pid}: no answer to the refund ({type(e).__name__})')
                if not await _verified(order, account):
                    raise RefundError(tr('Площадка не ответила на возврат вовремя, и в заказе возврата пока нет. Проверьте заказ на сайте через пару минут, прежде чем повторять.')) from e
            verified = await _verified(order, account)
            if verified and order.status in SUPPLIER_OWNED:
                note_supplier_refund(order)
                order.requires_manual = False
            else:
                if verified:
                    order.status = OrderStatus.REFUNDED.value
                    order.requires_manual = False
                else:
                    order.requires_manual = True
            await db.commit()
            await money_journal.record(db, amount='refund', currency=tr('Возврат покупателю: {value} — заказ {value2}', value=order.product_name or tr('товар'), value2=order.external_order_id or order.id), status='seller', by=order, order='refund:', ref=f"{order.id}:{pid}:{q['amount']:g}", note='' if verified else tr('; площадка ещё не показала возврат в заказе'))
            await _notify(order, q, verified)
            return {'done': True, 'verified': verified, 'message': tr('Возврат выполнен: покупателю {amount:g} {currency}', amount=q['amount'], currency=q['currency']) if verified else tr('Площадка приняла возврат, но ещё не показала его в заказе — проверьте через пару минут')}