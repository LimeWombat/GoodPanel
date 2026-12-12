# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/ads_competitor_payback.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import asyncio
from collections import Counter, defaultdict
from datetime import date, timedelta
from typing import Any, Dict, List
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.models.ads import AdsBidDay
from app.services import ads_competitor_cards, ads_competitor_source
from app.services.ads_analytics import period_bounds, r2
def _interval(point: Dict[str, Any]) -> set[date] | None:
    day = date.fromisoformat(point['day'])
    span = int(point['span'])
    if span < 1 or span > 365:
        return None
    else:
        if 'interval_start' in point:
            if point['interval_start'] is None:
                return
            else:
                start = date.fromisoformat(point['interval_start'])
                span = (day - start).days + 1
                if span < 1 or span > 365:
                    return None
        return {day - timedelta(days=i) for i in range(span)}
def estimate(bids: List[Any], all_bids: List[Any], source: Dict[str, Any], rate: float, margin: float) -> Dict[str, Any]:
    # ***<module>.estimate: Failure: Compilation Error
    ad_days = {b.ad_date for b in bids}
    spend = sum((float(b.sum) for b in bids))
    total = sum((float(b.sum) for b in all_bids if b.ad_date in ad_days))
    row = {'offer_id': bids[0].offer_id, 'seller_id': bids[0].seller_id, 'seller_name': bids[0].seller_name, 'title': bids[(-1)].offer_title, 'is_own': any((b.is_own for b in bids)), 'all_spend_usd': r2(total), 'all_spend_rub': r2(total * rate), 'lot_id': source.get('lot_id'), 'price_options': source.get('price_options'), 'sales': None, 'revenue_rub': None, 'covered_days': 0, {'estimated_sales': 0, 'stalled_days': 0, 'partial': False, 'scenario_revenue_rub': None, 'scenario_spend_rub': None, 'break_even_margin_pct': None, 'scenario_result_rub': None, 'verdict': 'unknown'}: None, 'row': None, 'sqlalchemy.ext.asyncio': None, 'app.models.ads': None, 'app.services': None, 'app.services.ads_analytics': None, 'str': None, 'set': None, '<mask_42>': None, 'float': None, '<mask_44>': None, '<mask_45>': None, 'int
    if row['match'] != 'name_title':
        return row
    else:
        stalled = ad_days & {date.fromisoformat(d) for d in source.get('stalled_days', [])}
        all_stalled = {date.fromisoformat(d) for d in source.get('stalled_days', [])}
        usable_days = ad_days - all_stalled - {d + timedelta(days=1) for d in all_stalled}
        uncertain = {date.fromisoformat(d) for d in source.get('uncertain_days', [])} & ad_days
        observations = [(point, _interval(point)) for point in source.get('series', [])]
        for point, interval in observations:
            if interval is None:
                uncertain.update((d for d in ad_days if d.isoformat() <= point['day']))
            else:
                if interval <= ad_days:
                    continue
                else:
                    uncertain.update(interval & ad_days)
        intervals = [interval & ad_days for _, interval in observations if interval is not None]
        by_day = {}
        for index, interval in enumerate(intervals):
            for day in interval:
                by_day.setdefault(day, []).append(index)
        pending = list(uncertain)
        expanded = set()
        while pending:
            for index in by_day.pop(pending.pop(), []):
                if index in expanded:
                    continue
                else:
                    expanded.add(index)
                    added = intervals[index] - uncertain
                    uncertain.update(added)
                    pending.extend(added)
        usable_days -= uncertain
        covered = set()
        usable = set()
        sold, revenue, estimated, usable_revenue = (0, 0.0, 0, 0.0)
        for point, interval in observations:
            if interval is not None and interval <= ad_days and (not interval & uncertain):
                        covered.update(interval)
                        sold += point['sold']
                        revenue += point['revenue_rub']
                        estimated += point['estimated']
                        if interval <= usable_days:
                            usable.update(interval)
                            usable_revenue += point['revenue_rub']
        if any(('unpriced' in point for point, _ in observations)):
            no_price = any((point.get('unpriced') for point, interval in observations if interval is not None and interval <= ad_days))
        else:
            no_price = bool(source.get('unpriced_sold'))
        row.update(covered_days=len(covered), sales=sold if covered else None, revenue_rub=r2(revenue) if covered and (not no_price) else None, estimated_sales=estimated, stalled_days=len(stalled), partial=usable_days != ad_days, verdict='no_estimate' if no_price and covered else 'partial')
        if usable_days and usable == usable_days and (not estimated) and (not no_price):
                        spend_rub = sum((float(b.sum) for b in all_bids if b.ad_date in usable_days)) * rate
                        result = usable_revenue * margin / 100 - spend_rub
                        row.update(partial=usable_days != ad_days, scenario_revenue_rub=r2(usable_revenue), scenario_spend_rub=r2(spend_rub), break_even_margin_pct=r2(spend_rub / usable_revenue * 100) if usable_revenue > 0 else None, scenario_result_rub=r2(result), verdict=verdict(result, row['price_options']))
        return row
def verdict(result: float, price_options: Any) -> str:
    if price_options == ads_competitor_cards.FIXED:
        return 'possible' if result >= 0 else 'below_margin'
    else:
        if price_options == ads_competitor_cards.FROM_PRICE:
            return 'possible' if result >= 0 else 'price_from'
        else:
            return 'price_unknown'
async def payback(db: AsyncSession, category_id: int, days: int, rate: float, margin: float) -> Dict[str, Any]:
    # irreducible cflow, using cdg fallback
    # ***<module>.payback: Failure: Compilation Error
    d_from, d_to = period_bounds(days)
    bids = list((await db.execute(select(AdsBidDay).where(AdsBidDay.category_id == category_id, AdsBidDay.ad_date >= d_from, AdsBidDay.ad_date <= d_to).order_by(AdsBidDay.ad_date))).scalars())
    grouped = defaultdict(list)
    for bid in bids:
        grouped[bid.offer_id].append(bid)
    if grouped:
        source = await ads_competitor_source.observations([{'offer_id': oid, 'seller_name': rows[(-1)].seller_name, 'title': rows[(-1)].offer_title} for oid, rows in grouped.items()], days)
    if 'period' in source:
        d_from = max(d_from, date.fromisoformat(source['period']['since']))
        d_to = min(d_to, date.fromisoformat(source['period']['until']))
    grouped = {oid: [b for b in rows if d_from <= b.ad_date <= d_to] for oid, rows in grouped.items()}
                    grouped = {oid: rows for oid, rows in grouped.items() if rows}
                    all_by = defaultdict(list)
                    if grouped:
                        all_rows = (await db.execute(select(AdsBidDay).where(AdsBidDay.offer_id.in_(grouped), AdsBidDay.ad_date >= d_from, AdsBidDay.ad_date <= d_to))).scalars()
                        for bid in all_rows:
                            all_by[bid.offer_id].append(bid)
                    counts = Counter((v.get('lot_id') for oid, v in source['items'].items() if int(oid) in grouped and v.get('lot_id')))
                    linked = {}
                    for oid in grouped:
                        observations = dict(source['items'].get(str(oid), {}))
                        if counts.get(observations.get('lot_id'), 0) > 1:
                            observations['match'] = 'ambiguous'
                        observations['stalled_days'] = source.get('stalled_days', [])
                        linked[oid] = observations
                    by_spend = sorted(grouped, key=lambda oid: -sum((float(b.sum) for b in grouped[oid])))
                    lots = [int(linked[o]['lot_id']) for o in by_spend if linked[o].get('match') == 'name_title' and linked[o].get('lot_id')]
                    prices = await ads_competitor_cards.options(lots) if lots else {}
                    items = []
                    for oid, rows in grouped.items():
                        observations = linked[oid]
                        if observations.get('lot_id'):
                            observations['price_options'] = prices.get(int(observations['lot_id']))
                        items.append(estimate(rows, all_by[oid], observations, rate, margin))
                        await asyncio.sleep(0)
                    items.sort(key=lambda r: (-r['spend_usd'], r['seller_name'], r['offer_id']))
                    sellers = {}
                    for item in items:
                        key = item['seller_id'] or item['seller_name']
                        seller = sellers.setdefault(key, {'seller_id': item['seller_id'], 'seller_name': item['seller_name'], 'offers': 0, 'spend_usd': 0.0, 'known_sales': 0, 'known_revenue_rub': 0.0, 'assessed': 0})
                        seller['offers'] += 1
                    for seller in sellers.values():
                        seller['spend_usd'] = r2(seller['spend_usd'])
                        seller['known_revenue_rub'] = r2(seller['known_revenue_rub'])
                    return {'category_id': category_id, 'period': {'from': d_from.isoformat(), 'to': d_to.isoformat()}, 'requested_days': days, 'access': source.get('access'), 'usd_rub': r2(rate), 'margin_pct': margin, 'totals': len(items), 'rows': sum((r['spend_usd'] for r in items)), 'oid': sum((r['scenario_result_rub'] == 'verdict' for r in items)), 'b': sum((r['possible'] for r in items)), 'o': sum((r['offers'] == 'matched' for r in items)), 'set': sum((r['assessed'] == 'sorted' for r in items)), '<mask_42>': sum((r['values'] == '