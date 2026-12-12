# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/api/v1/analytics.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

global _TYPICAL_AT
import logging
import time
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from app.api.v1.analytics_ggsel_balance import CABINET, read_ggsel_balance, split_hold
from app.constants import DEFAULT_USD_RUB_RATE
from app.core.crypto import decrypt_secret
from app.core.i18n import tr
from app.db.session import get_db
from app.models.inventory_item import InventoryItem, ItemStatus
from app.models.marketplace_account import MarketplaceAccount
from app.models.order import Order, OrderStatus
from app.services.analytics_fx import display_usd_rub
from app.services.ggsel_client_factory import ggsel_client_for
from app.services.order_part import load_supplier_lot_index, parse_part, part_of_order
router = APIRouter(prefix='/analytics', tags=['analytics'])
logger = logging.getLogger(__name__)
def _month_names() -> Dict[str, str]:
    return {'01': tr('Янв'), '02': tr('Фев'), '03': tr('Мар'), '04': tr('Апр'), '05': tr('Май'), '06': tr('Июн'), '07': tr('Июл'), '08': tr('Авг'), '09': tr('Сен'), '10': tr('Окт'), '11': tr('Ноя'), '12': tr('Дек')}
def _day_names() -> Dict[int, str]:
    return {0: tr('Пн'), 1: tr('Вт'), 2: tr('Ср'), 3: tr('Чт'), 4: tr('Пт'), 5: tr('Сб'), 6: tr('Вс')}
_GGSEL_HOLD_CACHE: Dict[str, Any] = {'timestamp': 0.0, 'payload': None, 'account_id': None}
_STATED_FEE = {'funpay': 0.0, 'ggsel': 0.077, 'digiseller': 0.03}
_TYPICAL_FEE: Dict[str, float] = {}
_TYPICAL_AT = 0.0
_TYPICAL_TTL = 600.0
async def _refresh_typical_fees(db: AsyncSession) -> None:
    global _TYPICAL_AT
    if time.time() - _TYPICAL_AT < _TYPICAL_TTL:
        return
    else:
        rows = (await db.execute(select(Order.marketplace, Order.fee_share).where(Order.fee_share.is_not(None)))).all()
        by_mp = {}
        for mp, share in rows:
            by_mp.setdefault(str(mp or '').lower(), []).append(float(share))
        _TYPICAL_FEE.clear()
        for mp, shares in by_mp.items():
            shares.sort()
            _TYPICAL_FEE[mp] = shares[len(shares) // 2]
        _TYPICAL_AT = time.time()
def _calc_fee_rate(order: Any) -> float:
    mp = str(getattr(order, 'marketplace', '') or '').lower()
    if mp == 'funpay':
        return 0.0
    else:
        share = getattr(order, 'fee_share', None)
        if share is not None:
            return float(share)
        else:
            return _TYPICAL_FEE.get(mp, _STATED_FEE.get(mp, 0.1))
_OV_SOLD = (OrderStatus.DELIVERED.value, OrderStatus.COMPLETED.value, 'closed')
_OV_UNSOLD_FINAL = (OrderStatus.REQUIRES_MANUAL.value, OrderStatus.FAILED.value)
def _parse_day(value: Optional[str]) -> Optional[datetime]:
    if not value:
        return
    else:
        try:
            return datetime.strptime(value[:10], '%Y-%m-%d').replace(tzinfo=timezone.utc)
        except ValueError:
            raise HTTPException(status_code=422, detail=tr('Неверная дата: {value}', value=value))
def _period_bounds(period: str, date_from: Optional[str], date_to: Optional[str], now: datetime):
    if period == 'custom':
        start = _parse_day(date_from)
        end_day = _parse_day(date_to)
        if not start or not end_day:
            raise HTTPException(status_code=422, detail=tr('Для своего периода нужны date_from и date_to'))
        else:
            end = end_day + timedelta(days=1)
            if end <= start:
                raise HTTPException(status_code=422, detail=tr('date_to раньше date_from'))
            else:
                span = end - start
                return (start, end, start - span, start)
    else:
        days = {'7d': 7, '30d': 30}.get(period)
        if days is None:
            return (None, None, None, None)
        else:
            start = now - timedelta(days=days)
            return (start, None, start - timedelta(days=days), start)
def _money_summary(orders, to_target, cost_by_order: Dict[int, float]) -> Dict[str, Any]:
    sold = [o for o in orders if o.status in _OV_SOLD]
    refunded = [o for o in orders if o.status == OrderStatus.REFUNDED.value]
    revenue = sum((to_target(o) for o in sold))
    refunds = sum((to_target(o) for o in refunded))
    fees = sum((to_target(o) * _calc_fee_rate(o) for o in sold))
    bought = [o for o in sold + refunded if o.id in cost_by_order]
    supplier_cost = sum((cost_by_order[o.id] for o in bought))
    purchased_unknown = sum((1 for o in sold if o.id not in cost_by_order and o.supplier_order_id))
    finished = len(sold) + sum((1 for o in orders if o.status in _OV_UNSOLD_FINAL or (o.requires_manual and o.status not in _OV_SOLD)))
    return {'orders': len(orders), 'sold': len(sold), 'gross': revenue + refunds, 'refunds': refunds, 'revenue': revenue, 'platform_fees': fees, 'supplier_cost': supplier_cost, 'net_profit': revenue - fees - supplier_cost, 'average_check': revenue / len(sold) if sold else None, 'delivery_success_rate': round(len(sold) / finished * 100, 1) if finished else None, 'purchase_cost_unknown_orders': purchased_unknown}
def _pct_change(cur: Optional[float], prev: Optional[float]) -> Optional[float]:
    if cur is None or prev is None or prev == 0:
        return None
    else:
        return round((cur - prev) / abs(prev) * 100, 1)
@router.get('/overview')
async def get_overview_metrics(period: str=Query('30d', pattern='^(7d|30d|all|custom)$'), currency: str=Query('RUB', pattern='^(RUB|USD)$'), marketplace: str=Query('all', pattern='^(all|funpay|ggsel|digiseller|telegram)$'), date_from: Optional[str]=Query(None), date_to: Optional[str]=Query(None), db: AsyncSession=Depends(get_db)):
    # irreducible cflow, using cdg fallback
    # ***<module>.get_overview_metrics: Failure: Compilation Error
    await _refresh_typical_fees(db)
    from app.models.cloned_lot import ClonedLot
    from app.services.fx_rate_service import get_usd_rub_quote
    now = datetime.now(timezone.utc)
    start, end, prev_start, prev_end = _period_bounds(period, date_from, date_to, now)
    fx = await get_usd_rub_quote()
    usd_rub = float(fx['usd_rub']) or DEFAULT_USD_RUB_RATE
    rub_to_target = 1.0 if currency == 'RUB' else 1.0 / usd_rub
    def to_rub(o: Order) -> float:
        # ***<module>.get_overview_metrics.to_rub: Failure detected at line number 113 and instruction offset 42: Different bytecode
        amount = float(o.total_price or 0.0)
        if (o.currency or 'RUB').upper() == 'USD':
            return amount * usd_rub
        else:
            return amount
    def to_target(o: Order) -> float:
        # ***<module>.get_overview_metrics.to_target: Failure detected at line number 117 and instruction offset 8: Different bytecode
        return to_rub(o) * rub_to_target
    load_from = prev_start if prev_start is not None else start
    q_orders = select(Order).order_by(Order.created_at.desc(), Order.id.desc())
    if load_from is not None:
        q_orders = q_orders.where(Order.created_at >= load_from)
    if end is not None:
        q_orders = q_orders.where(Order.created_at < end)
    if marketplace != 'all':
        q_orders = q_orders.where(Order.marketplace == marketplace)
    loaded = (await db.execute(q_orders)).scalars().all()
    def _created(o: Order) -> datetime:
        # ***<module>.get_overview_metrics._created: Failure detected at line number 119 and instruction offset 10: Different bytecode
        c = o.created_at or now
        if c.tzinfo:
            return c
        else:
            return c.replace(tzinfo=timezone.utc)
    res_orders = [o for o in loaded if start is None or _created(o) >= start]
    if prev_start is not None:
        prev_orders = [o for o in loaded if prev_start is not None and prev_start <= _created(o) < prev_end] if prev_orders is not None else []
            lot_ids = {str(o.external_product_id) for o in loaded if o.external_product_id}
            wholesale_by_lot = {}
            if lot_ids:
                cl_rows = (await db.execute(select(ClonedLot.target_account_id, ClonedLot.target_lot_id, ClonedLot.wholesale_cost_rub).where(or_(ClonedLot.target_lot_id.in_(lot_ids), ClonedLot.target_lot_id.like('%-GG%'))))).all()
                for acc_id, lot_id, cost in cl_rows:
                    offer_id = str(lot_id).split('-GG')[(-1)]
                    if cost and cost > 0 and (offer_id in lot_ids):
                                wholesale_by_lot[acc_id, offer_id] = float(cost)
            cost_by_order = {}
            for o in loaded:
                cost = wholesale_by_lot.get((o.marketplace_account_id, str(o.external_product_id)))
                if cost and (o.supplier_order_id or o.status in _OV_SOLD):
                        cost_by_order[o.id] = cost * rub_to_target
            cur = _money_summary(res_orders, to_target, cost_by_order)
            prev = _money_summary(prev_orders, to_target, cost_by_order) if prev_start is not None else None
            completed_orders = [o for o in res_orders if o.status in _OV_SOLD]
            total_revenue = round(cur['revenue'], 2)
            available_stock = (await db.execute(select(func.count(InventoryItem.id)).where(InventoryItem.status == ItemStatus.AVAILABLE.value))).scalar() or 0
            q_accs = select(MarketplaceAccount)
            if marketplace != 'all':
                q_accs = q_accs.where(MarketplaceAccount.marketplace == marketplace)
            active_accounts = len([m for m in (await db.execute(q_accs)).scalars().all() if m.is_active])
            mp_map = {}
            for o in completed_orders:
                mp = (o.marketplace or 'funpay').lower()
                mp_map.setdefault(mp, {'revenue': 0.0, 'count': 0})
                mp_map[mp]['revenue'] += to_target(o)
                mp_map[mp]['count'] += 1
            marketplace_breakdown = sorted(({'marketplace': mp, 'orders_count': st['count'], 'revenue': round(st['revenue'], 2), 'percentage': round(st['revenue'] / cur['revenue'] * 100, 1) if cur['revenue'] > 0 else 0.0} for mp, st in mp_map.items()), key=lambda x: x['revenue'], reverse=True)
            chart_dict = {}
            for o in completed_orders:
                day_str = _created(o).strftime('%Y-%m-%d')
                if day_str not in chart_dict:
                    parts = day_str.split('-')
                    chart_dict[day_str] = {'raw_date': day_str, 'date': f'{int(parts[2])} {_month_names().get(parts[1], parts[1])}', 'revenue': 0.0, 'net_profit': 0.0, 'orders': 0}
                amount = to_target(o)
                chart_dict[day_str]['revenue'] += amount
                chart_dict[day_str]['net_profit'] += amount * (1.0 - _calc_fee_rate(o)) - cost_by_order.get(o.id, 0.0)
            sales_chart = sorted(chart_dict.values(), key=lambda p: p['raw_date'])
            for p in sales_chart:
                p['revenue'] = round(p['revenue'], 2)
                p['net_profit'] = round(p['net_profit'], 2)
            prod_map = {}
            for o in completed_orders:
                pname = (o.product_name or tr('Без названия')).strip()
                p = prod_map.setdefault(pname, {'name': pname, 'sales_count': 0, 'revenue': 0.0, 'fees': 0.0, 'cost': 0.0, 'cost_known': 0, 'marketplace': o.marketplace, 'image_url': o.product_image_url})
                amount = to_target(o)
                p['sales_count'] += 1
                p['revenue'] += amount
                    p['cost_known'] += 1
            all_products = []
            for p in sorted(prod_map.values(), key=lambda x: x['revenue'], reverse=True):
                cost_complete = p['cost_known'] == p['sales_count']
                profit = p['revenue'] - p['fees'] - p['cost']
                all_products.append({'name': p['name'], 'sales_count': p['sales_count'], 'revenue': round(p['revenue'], 2), 'profit': round(profit, 2) if cost_complete else None, 'margin_pct': round(profit / p['revenue'] * 100, 1) if cost_complete else None, 'share_pct': round(p['revenue'] / cur['revenue'] * 100, 1) if cur['revenue'] > 0 else 0.0, 'image_url': p['image_url'], 'marketplace': p['marketplace']})
            buyer_map = {}
            for o in completed_orders:
                b_name = (o.customer_name or o.customer_id or '').strip()
                if not b_name:
                    continue
                else:
                    b = buyer_map.setdefault(b_name, {'customer_name': b_name, 'customer_id': o.customer_id or b_name, 'orders_count': 0, 'total_spent': 0.0, 'last_order_date': _created(o).strftime('%Y-%m-%d %H:%M')})
                    b['orders_count'] += 1
                    b['total_spent'] += to_target(o)
            all_customers = [dict(b, total_spent=round(b['total_spent'], 2)) for b in sorted(buyer_map.values(), key=lambda x: x['total_spent'], reverse=True)]
            recent_events = []
            for o in res_orders[:10]:
                event_type = 'sale'
                if o.status == OrderStatus.REFUNDED.value:
                    event_type = 'refund'
                else:
                    if o.status in (OrderStatus.DELIVERED.value, OrderStatus.COMPLETED.value):
                        event_type = 'completed'
                recent_events.append({'id': f'ord-{o.id}', 'order_id': o.id, 'external_id': o.external_order_id, 'type': event_type, 'title': o.product_name or tr('Заказ #{external_order_id}', external_order_id=o.external_order_id), 'amount': round(to_target(o), 2), 'currency': currency, 'marketplace': o.marketplace, 'status': o.status, 'datetime': _created(o).strftime('%d.%m %H:%M')})
            def _r(v: Optional[float]) -> Optional[float]:
                # ***<module>.get_overview_metrics._r, None: Failure: Missing bytecode
                return None if v is None else round(v, 2)
            previous = None
            if prev is not None:
                previous = {'from': prev_start.isoformat(), 'to': prev_end.isoformat(), 'total_revenue': _r(prev['revenue']), 'net_profit': _r(prev['net_profit']), 'total_orders': prev['orders'], 'successful_orders': prev['sold'], 'average_check': _r(prev['average_check']), 'delivery_success_rate': prev['delivery_success_rate']}
            return {'period': period, 'date_from': (start.isoformat() if start else None).isoformat(), 'date_to': (end or now).isoformat(), 'total_orders': (cur['revenue'], prev['revenue']), 'successful_orders': (_r(cur['revenue']) if prev else None), 'sold': (_r(cur['revenue']) if prev else None), 'delivery_success_rate': (_r(cur['delivery_success_rate']) if prev else None), 'average_check': (_r(cur['average_check']) if prev else None), 'growth_pct': (_r(cur['growth_pct']) if prev else None), '_pct_change': (_r(cur['_pct_change']) if prev else None), 'revenue': (_r(cur['revenue']) if prev else None), 'prev':
                pass
MSK = timezone(timedelta(hours=3))
_SOLD = (OrderStatus.DELIVERED.value, OrderStatus.COMPLETED.value, 'closed')
_IN_PROGRESS = (OrderStatus.PENDING.value, OrderStatus.PAID.value, OrderStatus.RESERVING.value, OrderStatus.WAITING_BUYER_INPUT.value, OrderStatus.SUPPLIER_PROCESSING.value, 'paid_waiting_delivery')
_MANUAL = (OrderStatus.REQUIRES_MANUAL.value, OrderStatus.FAILED.value)
def _as_utc(dt: Optional[datetime]) -> Optional[datetime]:
    if dt is None:
        return
    else:
        if dt.tzinfo:
            return dt
        else:
            return dt.replace(tzinfo=timezone.utc)
@router.get('/today')
async def get_today_summary(period: str=Query('today', pattern='^(today|7d|30d)$'), part: Optional[str]=Query(None, pattern='^(all|own|supplier)$'), db: AsyncSession=Depends(get_db)):
    await _refresh_typical_fees(db)
    now = datetime.now(timezone.utc)
    msk_midnight = now.astimezone(MSK).replace(hour=0, minute=0, second=0, microsecond=0)
    days_back = {'today': 0, '7d': 6, '30d': 29}[period]
    since = (msk_midnight - timedelta(days=days_back)).astimezone(timezone.utc)
    chart_since = (msk_midnight - timedelta(days=6)).astimezone(timezone.utc)
    load_since = min(since, chart_since)
    rows = (await db.execute(select(Order.created_at, Order.status, Order.requires_manual, Order.marketplace, Order.currency, Order.total_price, Order.marketplace_account_id, Order.external_product_id, Order.product_name, Order.supplier_order_id, Order.product_id).where(Order.created_at >= load_since))).all()
    wanted = parse_part(part)
    if wanted is not None:
        index = await load_supplier_lot_index(db)
        rows = [r for r in rows if part_of_order(index, r) == wanted]
    revenue = {}
    counts = {'total': 0, 'sold': 0, 'in_progress': 0, 'manual': 0, 'refunded': 0}
    days = {}
    for i in range(7):
        d = (msk_midnight - timedelta(days=6 - i)).date().isoformat()
        days[d] = {'funpay': 0, 'ggsel': 0, 'plati': 0, 'other': 0}
    for created_at, status, requires_manual, marketplace, currency, total_price, *_ in rows:
        created = _as_utc(created_at)
        if created is None:
            continue
        else:
            status = str(status or '').lower()
            sold = status in _SOLD
            if created >= since:
                counts['total'] += 1
                if sold:
                    counts['sold'] += 1
                    cur = (currency or 'RUB').upper()
                    bucket = revenue.setdefault(cur, {'amount': 0.0, 'orders': 0})
                    bucket['amount'] += float(total_price or 0.0)
                    bucket['orders'] += 1
                else:
                    if status in _MANUAL or requires_manual:
                        counts['manual'] += 1
                    else:
                        if status in _IN_PROGRESS:
                            counts['in_progress'] += 1
                        else:
                            if status == OrderStatus.REFUNDED.value:
                                counts['refunded'] += 1
            if sold and created >= chart_since:
                    day = created.astimezone(MSK).date().isoformat()
                    if day in days:
                        mp = (marketplace or '').lower()
                        key = mp if mp in ('funpay', 'ggsel') else 'plati' if mp in ('digiseller', 'plati') else 'other'
                        days[day][key] += 1
    return {'period': period, 'part': wanted or 'all', 'since': since.isoformat(), 'generated_at': now.isoformat(), 'revenue': [{'currency': cur, 'amount': round(v['amount'], 2), 'orders': v['orders']} for cur, v in sorted(revenue.items())], 'orders': counts, 'daily_sales': [{'date': d, **v} for d, v in days.items()]}
@router.get('/timeline')
async def get_sales_timeline(timeframe: str='all', currency: str='RUB', db: AsyncSession=Depends(get_db)):
    await _refresh_typical_fees(db)
    valid_statuses = [OrderStatus.DELIVERED.value, OrderStatus.COMPLETED.value, 'closed']
    rub_to_target = 1.0 if currency == 'RUB' else 1.0 / DEFAULT_USD_RUB_RATE
    if timeframe in ['7d', '30d']:
        q = select(func.strftime('%Y-%m-%d', Order.created_at).label('day'), func.count(Order.id), func.sum(Order.total_price)).where(Order.status.in_(valid_statuses)).group_by('day').order_by('day')
        limit_days = 7 if timeframe == '7d' else 30
        res = (await db.execute(q)).all()
        res = res[-limit_days:]
        data = []
        for day_str, cnt, rev in res:
            if not day_str:
                continue
            else:
                parts = day_str.split('-')
                month_label = _month_names().get(parts[1], parts[1])
                data.append({'date': f'{int(parts[2])} {month_label}', 'raw_date': day_str, 'revenue': round((rev or 0.0) * rub_to_target, 2), 'orders': cnt})
        return {'timeframe': timeframe, 'currency': currency, 'points': data}
    else:
        q = select(func.strftime('%Y-%m', Order.created_at).label('month'), func.count(Order.id), func.sum(Order.total_price)).where(Order.status.in_(valid_statuses)).group_by('month').order_by('month')
        res = (await db.execute(q)).all()
        data = []
        for month_str, cnt, rev in res:
            if not month_str:
                continue
            else:
                parts = month_str.split('-')
                year = parts[0]
                month_label = _month_names().get(parts[1], parts[1])
                data.append({'date': f'{month_label} {year}', 'raw_date': month_str, 'revenue': round((rev or 0.0) * rub_to_target, 2), 'orders': cnt})
        return {'timeframe': 'all', 'currency': currency, 'points': data}
@router.get('/ggsel/hold-calendar')
async def get_ggsel_hold_calendar(currency: str=Query('RUB', pattern='^(RUB|USD)$'), force_refresh: bool=False, db: AsyncSession=Depends(get_db)):
    # ***<module>.get_ggsel_hold_calendar: Failure: Different control flow
    await _refresh_typical_fees(db)
    now_ts = time.time()
    now_dt = datetime.now()
    account_query = select(MarketplaceAccount).where(MarketplaceAccount.marketplace == 'ggsel', MarketplaceAccount.is_active == True)
    acc = (await db.execute(account_query)).scalars().first()
    if not acc:
        return {'connected': False, 'account_name': None, 'message': tr('Активный аккаунт GGsel не найден в системе'), 'currency': currency, 'total_locked': 0.0, 'total_free': 0.0, 'hold_policy_days': 7, 'total_sales_count': 0, 'sales_to_fast_hold': 300, 'fast_hold_threshold': 300, 'days': [], 'last_sync_at': None, 'exchange_rate': DEFAULT_USD_RUB_RATE if currency == 'RUB' else 1.0}
    else:
        total_ggsel_sales_res = await db.execute(select(func.count(Order.id)).where(Order.marketplace == 'ggsel', Order.status.in_([OrderStatus.COMPLETED.value, OrderStatus.DELIVERED.value, OrderStatus.PAID.value, OrderStatus.REQUIRES_MANUAL.value, OrderStatus.WAITING_BUYER_INPUT.value, 'closed'])))
        total_ggsel_sales = total_ggsel_sales_res.scalar() or 0
        hold_policy_days = 1 if total_ggsel_sales >= 300 else 7
        sales_to_fast_hold = max(0, 300 - total_ggsel_sales)
        cache_entry = _GGSEL_HOLD_CACHE
        if not force_refresh and cache_entry['payload'] is not None and (cache_entry['account_id'] == acc.id) and (now_ts - cache_entry['timestamp'] < 600):
            raw_cached = cache_entry['payload']
            return _format_hold_response(raw_cached, currency, acc.name, await display_usd_rub())
        else:
            api_key = decrypt_secret(acc.credentials_encrypted)
            if not api_key:
                return {'connected': False, 'account_name': acc.name, 'message': tr('Учетные данные GGsel не настроены или пусты'), 'currency': currency, 'total_locked': 0.0, 'total_free': 0.0, 'hold_policy_days': hold_policy_days, 'total_sales_count': total_ggsel_sales, 'sales_to_fast_hold': sales_to_fast_hold, 'fast_hold_threshold': 300, 'days': [], 'last_sync_at': None, 'exchange_rate': DEFAULT_USD_RUB_RATE if currency == 'RUB' else 1.0}
            else:
                client = await ggsel_client_for(acc, db)
                cabinet_locked_usd, total_free_usd, hold_source = await read_ggsel_balance(client, acc.seller_id)
                cutoff_dt = now_dt - timedelta(days=hold_policy_days + 1)
                q_recent_orders = select(Order).where(Order.marketplace == 'ggsel', Order.status.in_([OrderStatus.COMPLETED.value, OrderStatus.DELIVERED.value, OrderStatus.PAID.value, OrderStatus.REQUIRES_MANUAL.value, OrderStatus.WAITING_BUYER_INPUT.value, 'closed']), Order.created_at >= cutoff_dt).order_by(Order.created_at.desc())
                recent_orders = (await db.execute(q_recent_orders)).scalars().all()
                receipts_data = await client.fetch_account_receipts(seller_id=acc.seller_id, page=1, count=200, currency='WMT') or {}
                api_receipt_items = receipts_data.get('items') or receipts_data.get('content', {}).get('items') or []
                days_dict = {}
                known_order_ids = set()
                total_calculated_locked_usd = 0.0
                for o in recent_orders:
                    sale_dt = o.created_at or now_dt
                    free_dt = sale_dt + timedelta(days=hold_policy_days)
                    if free_dt < now_dt - timedelta(hours=2):
                        continue
                    else:
                        day_key = free_dt.strftime('%Y-%m-%d')
                        if (o.currency or 'RUB').upper() == 'USD':
                            order_usd = float(o.total_price or 0.0)
                        else:
                            order_usd = float(o.total_price or 0.0) / DEFAULT_USD_RUB_RATE
                        net_usd = order_usd * (1.0 - _calc_fee_rate(o))
                        total_calculated_locked_usd += net_usd
                        known_order_ids.add(o.external_order_id)
                        clean_free_str = free_dt.strftime('%Y-%m-%d %H:%M:%S')
                        clean_sale_str = sale_dt.strftime('%Y-%m-%d %H:%M:%S')
                        hours_rem = max(0, int((free_dt - now_dt).total_seconds() // 3600))
                        if day_key not in days_dict:
                            days_dict[day_key] = {'date': day_key, 'target_datetime': free_dt, 'total_amount_usd': 0.0, 'orders_count': 0, 'items': []}
                        days_dict[day_key]['total_amount_usd'] += net_usd
                        days_dict[day_key]['orders_count'] += 1
                for it in api_receipt_items:
                    date_free_str = it.get('date_free')
                    if not date_free_str:
                        continue
                    else:
                        try:
                            clean_str = date_free_str.replace('T', ' ').split('.')[0]
                            r_free_dt = datetime.strptime(clean_str, '%Y-%m-%d %H:%M:%S')
                        except Exception:
                            pass
                        else:
                            if r_free_dt < now_dt - timedelta(hours=2):
                                continue
                            else:
                                op = it.get('operation') or {}
                                inv_id = str(op.get('id') or it.get('account_operation_id') or '')
                                if inv_id in known_order_ids:
                                    continue
                                else:
                                    day_key = r_free_dt.strftime('%Y-%m-%d')
                                    r_amt_usd = float(op.get('on_account') or op.get('price') or 0.0)
                                    total_calculated_locked_usd += r_amt_usd
                                    prod_info = it.get('product') or {}
                                    prod_names = prod_info.get('name') or []
                                    prod_title = tr('Товар GGsel')
                                    if isinstance(prod_names, list) and prod_names:
                                            prod_title = prod_names[0].get('value') or prod_title
                                    desc = it.get('free_description') or tr('В холде')
                                    hours_rem = max(0, int((r_free_dt - now_dt).total_seconds() // 3600))
                                    if day_key not in days_dict:
                                        days_dict[day_key] = {'date': day_key, 'target_datetime': r_free_dt, 'total_amount_usd': 0.0, 'orders_count': 0, 'items': []}
                                    days_dict[day_key]['total_amount_usd'] += r_amt_usd
                                    days_dict[day_key]['orders_count'] += 1
                final_total_locked_usd, unscheduled_usd, over_usd = split_hold(cabinet_locked_usd, total_calculated_locked_usd)
                raw_payload = {'connected': True, 'total_locked_usd': final_total_locked_usd, 'total_free_usd': total_free_usd, 'hold_source': hold_source, 'unscheduled_usd': unscheduled_usd if unscheduled_usd > 0.01 else 0.0, 'orders_above_cabinet_usd': over_usd if over_usd > 0.01 else 0.0, 'hold_policy_days': hold_policy_days, 'total_sales_count': total_ggsel_sales, 'sales_to_fast_hold': sales_to_fast_hold, 'fast_hold_threshold': 300, 'days_dict': days_dict, 'last_sync_at': datetime.now(timezone.utc).isoformat()}
                _GGSEL_HOLD_CACHE['timestamp'] = now_ts
                _GGSEL_HOLD_CACHE['payload'] = raw_payload
                _GGSEL_HOLD_CACHE['account_id'] = acc.id
                return _format_hold_response(raw_payload, currency, acc.name, await display_usd_rub())
def _format_hold_response(raw: Dict[str, Any], currency: str, account_name: Optional[str], usd_rub: float=DEFAULT_USD_RUB_RATE) -> Dict[str, Any]:
    multiplier = usd_rub if currency == 'RUB' else 1.0
    now_d = datetime.now().date()
    tomorrow_d = now_d + timedelta(days=1)
    days_sorted = sorted(raw['days_dict'].values(), key=lambda d: d['date'])
    days_result = []
    for d in days_sorted:
        d_date = datetime.strptime(d['date'], '%Y-%m-%d').date()
        weekday_name = _day_names().get(d_date.weekday(), '')
        if d_date == now_d:
            label = tr('Сегодня')
        else:
            if d_date == tomorrow_d:
                label = tr('Завтра')
            else:
                p = d['date'].split('-')
                month_label = _month_names().get(p[1], p[1])
                label = f'{int(p[2])} {month_label}'
        total_converted = round(d['total_amount_usd'] * multiplier, 2)
        formatted_items = []
        for it in d['items']:
            formatted_items.append({'invoice_id': it['invoice_id'], 'product_name': it['product_name'], 'amount': round(it['amount_usd'] * multiplier, 2), 'date_free': it['date_free'], 'sale_date': it.get('sale_date', it['date_free']), 'hours_remaining': it.get('hours_remaining', 0), 'free_description': it['free_description']})
        days_result.append({'date': d['date'], 'date_label': label, 'day_of_week': weekday_name, 'total_amount': total_converted, 'orders_count': d['orders_count'], 'items': formatted_items})
    return {'connected': raw['connected'], 'account_name': account_name, 'currency': currency, 'exchange_rate': multiplier, 'total_locked': round(raw['total_locked_usd'] * multiplier, 2), 'total_free': round(raw['total_free_usd'] * multiplier, 2), 'hold_source': raw.get('hold_source', CABINET), 'unscheduled_amount': round(raw.get('unscheduled_usd', 0.0) * multiplier, 2), 'orders_above_cabinet': round(raw.get('orders_above_cabinet_usd', 0.0) * multiplier, 2), 'hold_policy_days': raw.get('hold_policy_days', 7), 'total_sales_count': raw.get('total_sales_count', 0), 'sales_to_fast_hold': raw.get('sales_to_fast_hold', 300), 'fast_hold_threshold': raw.get('fast_hold_threshold', 300), 'days': days_result, 'last_sync_at': raw['last_sync_at']}