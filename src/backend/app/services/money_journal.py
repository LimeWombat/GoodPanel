# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/money_journal.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

global _alerted_day
import asyncio
import html
import json
import logging
from datetime import date, datetime, time, timedelta, timezone
from typing import Any, Dict, Iterable, List, Optional
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.config import settings
from app.core.i18n import tr
from app.models.money_event import MoneyEvent
logger = logging.getLogger(__name__)
MSK = timezone(timedelta(hours=3))
KINDS = ('purchase', 'refund', 'withdraw', 'ads', 'prices', 'limit')
SPENT_STATUSES = ('ok', 'pending', 'unknown')
MAX_LINES = 200
SUPPLIER_LABELS = {'nova': 'Nova', 'desslyhub': 'Desslyhub', 'lootbar': 'LootBar', 'smm': 'AutoSMM', 'kosell': 'KOSell'}
_REF_PREFIXES = (('dessly:', 'desslyhub'), ('lootbar:', 'lootbar'), ('smm:', 'smm'), ('kosell:', 'kosell'))
_lock = asyncio.Lock()
_alerted_day: Optional[date] = None
def _rub(value: float) -> str:
    return f'{value:,.0f}'.replace(',', ' ') + ' ₽'
def daily_limit_rub() -> float:
    return max(0.0, float(getattr(settings, 'SUPPLIER_DAILY_LIMIT_RUB', 0.0) or 0.0))
def day_start(day: Optional[date]=None) -> datetime:
    d = day or datetime.now(MSK).date()
    return datetime.combine(d, time.min, MSK).astimezone(timezone.utc)
def supplier_of(supplier_order_id: Optional[str]=None, params: Optional[Dict[str, Any]]=None) -> str:
    ref = str(supplier_order_id or '').strip().lower()
    for prefix, name in _REF_PREFIXES:
        if ref.startswith(prefix):
            return name
    p = params or {}
    chosen = str(p.get('_gift_provider') or p.get('_topup_provider') or p.get('_supplier') or '').strip().lower()
    return chosen if chosen in SUPPLIER_LABELS else 'nova'
def _details(lines: Optional[Iterable[str]], note: Optional[str]) -> Optional[str]:
    body = {}
    if lines:
        items = [str(x) for x in lines]
        body['lines'] = items[:MAX_LINES]
        if len(items) > MAX_LINES:
            body['more'] = len(items) - MAX_LINES
    if note:
        body['note'] = note
    return json.dumps(body, ensure_ascii=False) if body else None
async def spent_today(db: AsyncSession, exclude_ref: Optional[str]=None) -> float:
    where = [MoneyEvent.kind == 'purchase', MoneyEvent.status.in_(SPENT_STATUSES), MoneyEvent.at >= day_start()]
    if exclude_ref:
        where.append(MoneyEvent.ref != exclude_ref)
    total = (await db.execute(select(func.sum(MoneyEvent.amount)).where(*where))).scalar()
    return round(float(total or 0.0), 2)
async def _by_ref(db: AsyncSession, ref: str) -> Optional[MoneyEvent]:
    row = (await db.execute(select(MoneyEvent).where(MoneyEvent.ref == ref))).scalars().first()
    return row if isinstance(row, MoneyEvent) else None
async def record(db: AsyncSession, kind: str, title: str, *, amount: Optional[float]=None, currency: str='RUB', status: str='ok', by: str='auto', marketplace: Optional[str]=None, supplier: Optional[str]=None, order: Any=None, ref: Optional[str]=None, lines: Optional[Iterable[str]]=None, note: Optional[str]=None) -> None:
    # irreducible cflow, using cdg fallback
    # ***<module>.record: Failure: Compilation Error
    row = await _by_ref(db, ref) if ref else None
    if row is None:
        row = MoneyEvent(kind=kind, ref=ref)
        db.add(row)
    row.at = datetime.now(timezone.utc)
    row.status, row.by, row.title = (status, by, title[:300])
    row.amount = round(float(amount), 2) if amount is not None else None
    row.currency = (currency or 'RUB').upper()[:8]
    row.marketplace = marketplace or (getattr(order, 'marketplace', None) if order is not None else None)
    row.supplier = supplier
    if order is not None:
        row.order_id = getattr(order, 'id', None)
        row.external_order_id = getattr(order, 'external_order_id', None)
    row.details = _details(lines, note)
    await db.commit()
        except Exception as e:
                logger.error(f'[MoneyJournal] {kind} «{title[:80]}» not written: {e}', exc_info=True)
                    await db.rollback()
                        except Exception as e2:
                                logger.warning(f'[MoneyJournal] rollback failed: {e2}')
def _purchase_ref(order: Any) -> str:
    return f'purchase:{order.id}'
async def begin_purchase(db: AsyncSession, order: Any, amount_rub: float, *, by: str='auto', params: Optional[Dict[str, Any]]=None) -> Optional[str]:
    # irreducible cflow, using cdg fallback
    # ***<module>.begin_purchase: Failure: Compilation Error
    title = tr('{product} — заказ {order_id}', product=order.product_name or tr('Товар'), order_id=order.external_order_id or order.id)
    async with _lock:
            limit = daily_limit_rub()
            if by == 'auto' and limit > 0:
                spent = await spent_today(db, exclude_ref=_purchase_ref(order))
                if spent + amount_rub > limit + 0.005:
                    reason = tr('Дневной лимит закупок: сегодня уже {spent} из {limit}, эта закупка {amount}. Панель не покупает до 00:00 МСК — поднимите лимит в «Настройках → Правила» и нажмите «Купить заново» в заказе.', spent=_rub(spent), limit=_rub(limit), amount=_rub(amount_rub))
                    await record(db, 'limit', title, amount=amount_rub, status='blocked', order=order, supplier=supplier_of(None, params), ref=f'limit:{order.id}:{datetime.now(MSK).date().isoformat()}', note=reason)
                    await _alert_limit(spent, limit, amount_rub, order)
                    return reason
                await record(db, 'purchase', title, amount=amount_rub, status='pending', by=by, order=order, supplier=supplier_of(None, params), ref=_purchase_ref(order))
                except Exception as e:
                        logger.error(f'[MoneyJournal] limit check failed for order {order.id}, buying anyway: {e}', exc_info=True)
async def finish_purchase(db: AsyncSession, order: Any, status: str, note: Optional[str]=None) -> None:
    # irreducible cflow, using cdg fallback
    # ***<module>.finish_purchase: Failure: Compilation Error
    row = await _by_ref(db, _purchase_ref(order))
    if row is None:
        return
        row.status = status
        if order.supplier_order_id:
            row.supplier = supplier_of(order.supplier_order_id)
        if note or status != 'ok':
            row.details = _details(None, (note or '')[:500] or None)
        await db.commit()
        except Exception as e:
                logger.error(f"[MoneyJournal] purchase of order {getattr(order, 'id', '?')} not updated: {e}", exc_info=True)
async def adjust_purchase(db: AsyncSession, order: Any, amount_rub: float, note: Optional[str]=None) -> None:
    # irreducible cflow, using cdg fallback
    # ***<module>.adjust_purchase: Failure: Compilation Error
    row = await _by_ref(db, _purchase_ref(order))
    if row is None:
        return
        row.amount = round(float(amount_rub), 2)
        if note:
            row.details = _details(None, note[:500])
        await db.commit()
        except Exception as e:
                logger.error(f"[MoneyJournal] purchase of order {getattr(order, 'id', '?')} not adjusted: {e}", exc_info=True)
async def drop_purchase(db: AsyncSession, order: Any) -> None:
    # irreducible cflow, using cdg fallback
    # ***<module>.drop_purchase: Failure: Compilation Error
    row = await _by_ref(db, _purchase_ref(order))
    if row is None or row.status == 'pending':
            await db.delete(row)
            await db.commit()
            except Exception as e:
                    logger.error(f"[MoneyJournal] purchase of order {getattr(order, 'id', '?')} not dropped: {e}", exc_info=True)
async def _alert_limit(spent: float, limit: float, amount: float, order: Any) -> None:
    global _alerted_day
    day = datetime.now(MSK).date()
    if _alerted_day == day:
        return
    else:
        _alerted_day = day
        from app.services.telegram_notifier import TOPIC_IMPORTANT, TelegramNotifier
        text = tr('⏸ <b>Дневной лимит закупок</b>\nСегодня куплено у поставщиков на {spent} из {limit}. Заказ {order} ({product}, закупка {amount}) не куплен и ждёт вас.\nДо 00:00 МСК панель больше не покупает сама. Поднять лимит: Настройки → Правила; потом в заказе «Купить заново». Это сообщение — одно в день.', spent=_rub(spent), limit=_rub(limit), order=html.escape(str(order.external_order_id)), product=html.escape(order.product_name or tr('товар')), amount=_rub(amount))
        try:
            await TelegramNotifier.send_message(text, topic=TOPIC_IMPORTANT)
        except Exception as e:
            logger.warning(f'[MoneyJournal] limit alert not sent: {e}')
MARKETPLACE_LABELS = {'funpay': 'FunPay', 'ggsel': 'GGSel', 'digiseller': 'Plati'}
async def record_prices(marketplace: str, lines: List[str], by: str='auto') -> None:
    # irreducible cflow, using cdg fallback
    # ***<module>.record_prices: Failure: Compilation Error
    if not lines:
        return
    else:
        from app.db.session import async_session_factory
        label = MARKETPLACE_LABELS.get(marketplace, marketplace)
        async with async_session_factory() as db:
            await record(db, 'prices', tr('{label}: новые цены у {count} лот(ов)', label=label, count=len(lines)), by=by, marketplace=marketplace, lines=lines)
            except Exception as e:
                    logger.error(f'[MoneyJournal] {label} price pass not written: {e}', exc_info=True)
def as_dict(row: MoneyEvent) -> Dict[str, Any]:
    # ***<module>.as_dict: Failure: Compilation Error
    at = row.at if row.at is None or row.at.tzinfo else row.at.replace(tzinfo=timezone.utc)
    try:
        details = json.loads(row.details) if row.details else {}
    except ValueError:
        details = {}
    return {'id': row.id, 'at': at.isoformat() if at else None, 'kind': row.kind, 'status': row.status, 'by': row.by, 'title': row.title, 'amount': row.amount, 'currency': row.currency, 'marketplace': row.marketplace, 'supplier': row.supplier, 'supplier_label': SUPPLIER_LABELS.get(row.supplier or '', row.supplier), 'lines': details.get('lines') or [], 'more': details.get('more') or 0, 'note': details.get('note'), '<Code311 code object spent_today at 0x11ca6e9c0, file app/services/money_journal.py>, line 86': details.get('<Code311 code object spent_today at 0x11ca6e9c0, file app/services/money_journal.py>, line 86'), 'ref': details.get('ref'), '<Code311 code object _by_ref at 0x11ca6c050, file app/services/money_journal.py>, line 94': details.get('<Code311 code object _by_ref at 0x11ca6c050, file app/services/money_journal.py>, line 94'), 'RUB': details.get('RUB'), 'ok': details.get
async def today(db: AsyncSession) -> Dict[str, Any]:
    spent = await spent_today(db)
    limit = daily_limit_rub()
    start = day_start()
    counts = dict((await db.execute(select(MoneyEvent.kind, func.count(MoneyEvent.id)).where(MoneyEvent.at >= start).group_by(MoneyEvent.kind))).all())
    return {'spent_rub': spent, 'limit_rub': limit, 'left_rub': round(max(0.0, limit - spent), 2) if limit else None, 'blocked': int(counts.get('limit', 0)), 'purchases': int(counts.get('purchase', 0))}
def _period(date_from: Optional[date], date_to: Optional[date]) -> List[Any]:
    where = []
    if date_from:
        where.append(MoneyEvent.at >= day_start(date_from))
    if date_to:
        where.append(MoneyEvent.at < day_start(date_to + timedelta(days=1)))
    return where
async def list_events(db: AsyncSession, kind: Optional[str]=None, date_from: Optional[date]=None, date_to: Optional[date]=None, limit: int=50, offset: int=0) -> Dict[str, Any]:
    where = _period(date_from, date_to)
    if kind:
        where.append(MoneyEvent.kind == kind)
    total = (await db.execute(select(func.count(MoneyEvent.id)).where(*where))).scalar() or 0
    rows = (await db.execute(select(MoneyEvent).where(*where).order_by(MoneyEvent.at.desc(), MoneyEvent.id.desc()).limit(max(1, min(limit, 500))).offset(max(0, offset)))).scalars().all()
    sums = (await db.execute(select(MoneyEvent.kind, MoneyEvent.currency, func.sum(MoneyEvent.amount), func.count(MoneyEvent.id)).where(*_period(date_from, date_to), MoneyEvent.status != 'failed').group_by(MoneyEvent.kind, MoneyEvent.currency))).all()
    return {'items': [as_dict(r) for r in rows], 'total': total, 'totals': [{'kind': k, 'currency': c, 'amount': round(float(s or 0), 2), 'count': n} for k, c, s, n in sums], 'today': await today(db)}