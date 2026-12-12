# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/funpay_order_status.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import asyncio
import html
import logging
from typing import Optional
from sqlalchemy import event, inspect, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Session, SessionTransaction, object_session
from app.core.background import spawn
from app.core.i18n import tr, tr_in, tr_key
from app.models.order import Order, OrderStatus
logger = logging.getLogger(__name__)
SUPPLIER_OWNED = (OrderStatus.SUPPLIER_PROCESSING.value,)
SUPPLIER_REFUND_NOTE = tr_key('покупатель вернул деньги, пока поставщик ещё выдавал заказ')
DELIVERED_STATES = (OrderStatus.DELIVERED.value, OrderStatus.COMPLETED.value)
REFUND_AFTER_DELIVERY_NOTE = tr_key('FunPay вернул деньги покупателю уже после выдачи')
REFUND_BEFORE_MANUAL_NOTE = tr_key('FunPay вернул деньги покупателю до ручной выдачи: выдавать не нужно')
NOTED_ON_REFUND = (*DELIVERED_STATES, OrderStatus.REQUIRES_MANUAL.value, OrderStatus.FAILED.value)
_ALERTS = 'funpay_refund_alerts'
async def reread_status(db: AsyncSession, order: Order) -> None:
    if inspect(order).persistent:
        with db.no_autoflush:
            await db.refresh(order, attribute_names=['status', 'error_message', 'requires_manual'])
def refund_noted(order: Order) -> bool:
    return tr_in(SUPPLIER_REFUND_NOTE, order.error_message)
def note_supplier_refund(order: Order) -> bool:
    if order.status not in SUPPLIER_OWNED or refund_noted(order):
        return False
    else:
        previous = (order.error_message or '').strip()
        if previous:
            order.error_message = f'{tr(SUPPLIER_REFUND_NOTE)} | {previous}'[:500]
            return True
        else:
            order.error_message = tr(SUPPLIER_REFUND_NOTE)
            return True
def apply_funpay_status(order: Order, status_raw: str) -> bool:
    current = order.status
    if status_raw == 'refunded' and current in SUPPLIER_OWNED:
        return note_supplier_refund(order)
    else:
        if status_raw in ['completed', 'closed']:
            new = current if current in SUPPLIER_OWNED else OrderStatus.COMPLETED.value
        else:
            if status_raw == 'refunded':
                new = OrderStatus.REFUNDED.value
            else:
                if status_raw in ('paid', 'paid_waiting_delivery') and current in ('failed', 'pending'):
                    new = OrderStatus.PAID.value
                else:
                    new = current
        return set_status(order, new)
def set_status(order: Order, new: Optional[str]) -> bool:
    before = order.status
    if not new or new == before:
        return False
    else:
        order.status = new
        if new == OrderStatus.REFUNDED.value and before in NOTED_ON_REFUND:
                _note_refund(order, before)
        return True
def _note_refund(order: Order, before: str) -> None:
    after_delivery = before in DELIVERED_STATES
    note = tr(REFUND_AFTER_DELIVERY_NOTE if after_delivery else REFUND_BEFORE_MANUAL_NOTE)
    previous = (order.error_message or '').strip()
    order.error_message = f'{note} | {previous}'[:500] if previous else note
    if not after_delivery:
        order.requires_manual = False
    order_id = order.external_order_id or str(order.id)
    logger.warning(f'[FunPayStatus] order {order_id}: refunded by FunPay (was {before})')
    alert = (order_id, order.product_name or '', before, after_delivery)
    session = object_session(order)
    if session is None:
        _send_alerts([alert])
        return
    else:
        if _ALERTS not in session.info:
            session.info[_ALERTS] = []
            event.listen(session, 'after_commit', _alerts_committed)
            event.listen(session, 'after_soft_rollback', _alerts_rolled_back)
            event.listen(session, 'after_transaction_end', _alerts_transaction_ended)
        session.info[_ALERTS].append((session.get_nested_transaction() or session.get_transaction(), alert))
def _alerts_committed(session: Session) -> None:
    if session.in_nested_transaction():
        return
    else:
        queued, session.info[_ALERTS] = (session.info[_ALERTS], [])
        _send_alerts([alert for _, alert in queued])
def _alerts_rolled_back(session: Session, previous_transaction: SessionTransaction) -> None:
    session.info[_ALERTS] = [(txn, alert) for txn, alert in session.info[_ALERTS] if not _within(txn, previous_transaction)]
def _alerts_transaction_ended(session: Session, transaction: SessionTransaction) -> None:
    if transaction.parent is None and (not transaction.nested):
            session.info[_ALERTS] = []
def _within(txn: Optional[SessionTransaction], outer: SessionTransaction) -> bool:
    while txn is not None:
        if txn is outer:
            return True
        txn = txn.parent
    return False
def _send_alerts(alerts: list[tuple[str, str, str, bool]]) -> None:
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return None
    for order_id, product_name, before, after_delivery in alerts:
        spawn(_tell_refund(order_id, product_name, before, after_delivery), name=f'funpay-refund-alert-{order_id}')
async def _tell_refund(order_id: str, product_name: str, before: str, after_delivery: bool) -> None:
    from app.services.telegram_notifier import TOPIC_IMPORTANT, TelegramNotifier
    what_now = tr('Товар уже выдан: проверьте спор и деньги.') if after_delivery else tr('Заказ ещё не выдан: вручную НЕ выдавать.')
    text = tr('↩️ <b>FunPay вернул деньги покупателю</b>\n\n🧾 <b>Заказ №:</b> <code>{order_id}</code>\n🛒 <b>Товар:</b> {product}\n📦 <b>Статус был:</b> {before}\n\n{what_now}', order_id=html.escape(order_id), product=html.escape(product_name), before=html.escape(before), what_now=what_now)
    await TelegramNotifier.send_message(text, topic=TOPIC_IMPORTANT, kind='order_manual', dedupe_key=f'order_refund:funpay:{order_id}')
def apply_page_status(order: Order, new_status: object, fresh_unserved: bool) -> None:
    if not new_status:
        return
    else:
        if new_status == OrderStatus.REFUNDED.value and order.status in SUPPLIER_OWNED:
            note_supplier_refund(order)
        else:
            if page_status_allowed(order, str(new_status), fresh_unserved):
                set_status(order, str(new_status))
def page_status_allowed(order: Order, new_status: str, fresh_unserved: bool) -> bool:
    if order.status in SUPPLIER_OWNED:
        return False
    else:
        return not (fresh_unserved and new_status == OrderStatus.COMPLETED.value)
async def commit_new_order(db: AsyncSession, order: Order) -> bool:
    # irreducible cflow, using cdg fallback
    try:
        async with db.begin_nested():
            db.add(order)
            await db.flush()
    except IntegrityError:
        logger.info(f'[FunPay] order #{order.external_order_id} was created by a parallel pass')
        return False
    await db.commit()
    await db.refresh(order)
    return True
async def commit_funpay_order_update(db: AsyncSession, order: Order, ext_id: str, *, rename: bool=False) -> Order:
    if rename:
        try:
            async with db.begin_nested():
                with db.no_autoflush:
                    await db.execute(update(Order).where(Order.id == order.id).values(external_order_id=ext_id))
            with db.no_autoflush:
                await db.refresh(order, attribute_names=['external_order_id'])
        except IntegrityError:
            db.expunge(order)
            logger.info(f'[FunPay] order #{ext_id} collided on parallel update; using existing row')
            existing = (await db.execute(select(Order).where(Order.marketplace == 'funpay', Order.external_order_id == ext_id))).scalar_one_or_none()
            if existing is None:
                raise
            else:
                return existing
    await db.commit()
    return order