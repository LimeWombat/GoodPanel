# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/plugins/smm_settle.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

# ***<module>: Failure: Compilation Error
from __future__ import annotations
import logging
import time
from datetime import datetime, timedelta, timezone
from typing import TYPE_CHECKING, Any, Callable, Dict, Mapping, Optional
from sqlalchemy.ext.asyncio import AsyncSession
from app.connectors.smm_panel import SmmPanelDown, SmmPanelRefused, SmmPanelUnknown
from app.core.i18n import tr
from app.models.order import Order
from app.models.plugin_event import PluginEvent
from app.models.product import Product
from app.models.smm_order import SmmOrder, SmmOrderState
from app.plugins import smm_batch
from app.plugins import smm_messages as M
from app.plugins.messages import say
from app.plugins.seller import Outcome, PluginResult
from app.plugins.smm_panels import DEFAULT_PANEL, _aware, panels_of, parse_supplier_id
from app.services import money_journal, refund_service
if TYPE_CHECKING:
    from app.plugins.smm import SmmPlugin
logger = logging.getLogger(__name__)
RULES = ('manual', 'refund_part', 'refund_all')
async def _charge_rub(status: Dict[str, Any]) -> Optional[float]:
    charge = float(status.get('charge') or 0.0)
    currency = str(status.get('currency') or 'USD').strip().upper()
    if charge <= 0 or currency not in ['USD', 'RUB']:
        return None
    else:
        if currency == 'RUB':
            return round(charge, 2)
        else:
            from app.services.fx_rate_service import get_usd_rub_for_cost
            try:
                return round(charge * await get_usd_rub_for_cost(), 2)
            except Exception:
                logger.warning('[AutoSMM] the dollar rate is not available, the planned cost stays', exc_info=True)
                return
def _profit(order: Order, row: SmmOrder, spent: float) -> float:
    kept = max(0.0, float(order.total_price or 0.0) - row.refunded_rub)
    return round(kept * (1 - float(order.fee_share or 0.0)) - spent, 2)
async def _book_spent(db: AsyncSession, order: Order, row: SmmOrder, spent: Optional[float], note: str) -> None:
    if spent is None:
        return
    else:
        row.charge_rub = order.cost_rub = round(spent, 2)
        order.profit_rub = _profit(order, row, spent)
        await db.commit()
        await money_journal.adjust_purchase(db, order, spent, note)
def _manual(reason: str) -> PluginResult:
    return PluginResult(Outcome.MANUAL, reason=reason)
async def _refund(db: AsyncSession, order: Order, row: SmmOrder, amount: float, buyer_text: Callable[[str], str]) -> PluginResult:
    # irreducible cflow, using cdg fallback
    # ***<module>._refund: Failure: Compilation Error
    hand = tr('Верните {amount} ₽ вручную.', amount=f'{amount:g}')
    if row.settled in ['refunding', 'refunded']:
        return _manual(tr('возврат по этому заказу уже начинался, итог неизвестен — проверьте заказ на площадке, второй раз он не повторяется'))
        with refund_service.allow_reserving():
            quote = await refund_service.quote(db, order, amount)
            if not quote['supported']:
                return _manual(f"{quote['reason']} {hand}")
            else:
                if float(quote['amount']) > amount + 0.01:
                    return _manual(tr('площадка вернула бы {quoted} ₽ вместо {amount} ₽.', quoted=f"{float(quote['amount']):g}", amount=f'{amount:g}') + f' {hand}')
                else:
                    amount = float(quote['amount'])
                    row.settled = 'refunding'
                    await db.commit()
                with refund_service.allow_reserving():
                    result = await refund_service.refund(db, order, amount, float(quote['charge']))
                    row.settled, row.refunded_rub = ('refunded', amount)
                    order.profit_rub = _profit(order, row, float(order.cost_rub or 0.0))
                    await db.commit()
                    if not result.get('verified'):
                        return _manual(tr('возврат {amount} ₽ отправлен, но площадка пока не показала его в заказе — проверьте на сайте', amount=f'{amount:g}'))
                    else:
                        return PluginResult(Outcome.REFUNDED, message=buyer_text(f'{amount:g}'), reason=str(result.get('message') or ''))
            except refund_service.RefundError as e:
                    return _manual(f'{e} {hand}')
                    except refund_service.RefundError as e:
                            row.settled = 'manual'
                            await db.commit()
                            failed = tr('автовозврат не прошёл: {error}', error=e)
                            return _manual(f'{failed} {hand}')
match (False,):
    pass
async def settle(plugin: 'SmmPlugin', db: AsyncSession, order: Order, row: SmmOrder, status: Dict[str, Any], booked: bool, *, settings: Optional[Mapping[str, Any]]) -> PluginResult:
    texts = settings or {}
    kind = status['status']
    quantity = max(1, row.quantity)
    remains = max(int(status.get('remains') or 0), 0)
    if kind == 'partial' and remains == 0:
            kind = 'completed'
    charge = await _charge_rub(status)
    if not booked:
        if kind == 'completed':
            await _book_spent(db, order, row, charge, tr('выполнен: списано по данным панели'))
        else:
            if kind == 'canceled':
                await _book_spent(db, order, row, 0.0, tr('панель отменила заказ, деньги вернулись на её баланс'))
            else:
                planned = float(order.cost_rub or 0.0)
                spent = charge if charge is not None else round(planned * max(0, quantity - remains) / quantity, 2)
                note = tr('частично: выполнено {done} из {total}', done=max(0, quantity - remains), total=quantity)
                await _book_spent(db, order, row, spent, note)
    await db.commit()
    if kind == 'completed':
        return PluginResult(Outcome.DELIVERED, message=say(texts, M.MSG_DONE))
    else:
        total = round(float(order.total_price or 0.0), 2)
        share = round(total * min(remains, quantity) / quantity, 2) if kind == 'partial' else total
        rule = row.rule if row.rule in RULES else 'manual'
        done = max(0, quantity - remains)
        if kind == 'canceled':
            if rule == 'manual':
                return PluginResult(Outcome.REFUND, reason=tr('панель отменила заказ — верните покупателю {amount} ₽', amount=f'{total:g}'))
            else:
                return await _refund(db, order, row, total, lambda amount: say(texts, M.MSG_REFUND_CANCELED, amount=amount))
        else:
            if rule == 'manual':
                return _manual(tr('панель выполнила заказ частично, осталось {remains} из {total} — верните покупателю примерно {amount} ₽ или доделайте остаток вручную', remains=remains, total=quantity, amount=f'{share:g}'))
            else:
                if rule == 'refund_all':
                    return await _refund(db, order, row, total, lambda amount: say(texts, M.MSG_REFUND_ALL, done=done, total=quantity, amount=amount))
                else:
                    return await _refund(db, order, row, share, lambda amount: say(texts, M.MSG_REFUND_PART, done=done, total=quantity, amount=amount))
STUCK_AFTER_HOURS = 72
ERROR_ESCALATE_HOURS = 3
POLL_MIN_INTERVAL_SECONDS = 60
def poll_blocked(plugin: 'SmmPlugin', order: Order, settings: Dict[str, Any]) -> bool:
    parsed = parse_supplier_id(order.supplier_order_id)
    panel = panels_of(settings).get(parsed[0]) if parsed else None
    if panel is None or time.monotonic() >= plugin._down_until.get(panel.url, 0.0):
        return False
    else:
        created = order.created_at
        return not (created is not None and datetime.now(timezone.utc) - _aware(created) > timedelta(hours=STUCK_AFTER_HOURS))
async def _status_trouble(db: AsyncSession, order: Order, row: SmmOrder, error: Exception, now: datetime) -> Optional[PluginResult]:
    text = str(error)[:300]
    if row.error_since is None:
        row.error_since = now
        db.add(PluginEvent(plugin_id='smm', order_id=order.id, level='warning', text=tr('Панель не отдаёт статус заказа №{id}: {error}', id=row.panel_order_id, error=text)))
    row.last_error = text
    if now - _aware(row.error_since) > timedelta(hours=ERROR_ESCALATE_HOURS):
        return PluginResult(Outcome.MANUAL, reason=tr('панель больше {hours} ч не отдаёт статус заказа №{id}: {error}', hours=ERROR_ESCALATE_HOURS, id=row.panel_order_id, error=text))
async def check_progress(plugin: 'SmmPlugin', db: AsyncSession, order: Order, product: Product, settings: Dict[str, Any]) -> Optional[PluginResult]:
    # irreducible cflow, using cdg fallback
    # ***<module>.check_progress: Failure: Compilation Error
    row = await plugin._row(db, order.id)
    if row is None or not row.panel_order_id:
        return PluginResult(Outcome.MANUAL, reason=tr('нет данных о заказе в панели'))
    else:
        if row.settled == 'refunded':
            return PluginResult(Outcome.REFUNDED, reason=tr('возврат по этому заказу уже выполнен'))
        else:
            if row.settled == 'refunding':
                return _manual(tr('возврат по этому заказу уже начинался, итог неизвестен — проверьте заказ на площадке, второй раз он не повторяется'))
            else:
                since = _aware(row.submitted_at or row.created_at)
                now = datetime.now(timezone.utc)
                stuck = now - since > timedelta(hours=STUCK_AFTER_HOURS)
                if not stuck and row.checked_at is not None and ((now - _aware(row.checked_at)).total_seconds() < POLL_MIN_INTERVAL_SECONDS):
                    return
                else:
                    panel = panels_of(settings).get(row.panel or DEFAULT_PANEL)
                    if panel is None:
                        return PluginResult(Outcome.MANUAL, reason=tr('панель {id} больше не настроена в плагине — проверьте заказ №{order} в её кабинете', id=row.panel, order=row.panel_order_id))
                    else:
                        if not stuck and time.monotonic() < plugin._down_until.get(panel.url, 0.0):
                            return
                        else:
                            client = plugin.client_of(settings, panel)
                            row.checked_at = now
        status = await smm_batch.status_of(db, panel, client, row)
            row.error_since = row.last_error = None
            row.status, row.remains, row.checked_at = (status['status'], status['remains'], datetime.now(timezone.utc))
            if status['status'] in ['completed', 'partial', 'canceled']:
                booked = row.state == SmmOrderState.DONE.value and row.charge_rub is not None
                row.state = SmmOrderState.DONE.value
                return await settle(plugin, db, order, row, status, booked=booked, settings=settings)
            else:
                await db.commit()
                if stuck:
                    return PluginResult(Outcome.MANUAL, reason=tr('заказ висит в панели дольше {hours} ч, проверьте вручную', hours=STUCK_AFTER_HOURS))
            except (SmmPanelUnknown, SmmPanelRefused) as e:
                    if isinstance(e, SmmPanelDown):
                        plugin._down_until[panel.url] = time.monotonic() + POLL_MIN_INTERVAL_SECONDS
                    logger.warning(f'[AutoSMM] status of order {order.external_order_id} not read: {e}')
                    escalated = await _status_trouble(db, order, row, e, now) if isinstance(e, SmmPanelRefused) else None
                    if escalated is not None:
                        return escalated
                        if stuck:
                            return PluginResult(Outcome.MANUAL, reason=tr('заказ висит в панели дольше {hours} ч, проверьте вручную', hours=STUCK_AFTER_HOURS))