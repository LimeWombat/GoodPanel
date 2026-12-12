# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/ads_analytics.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from collections import defaultdict
from datetime import date, timedelta
from typing import Any, Dict, Iterable, List, Optional, Sequence
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.i18n import tr, tr_key
from app.core.search_text import Matcher
from app.models.ads import AdsBidDay, AdsCategory
from app.services.ads_stats_collector import msk_now
MIN_BID = 0.4
STEP = 0.01
PLACES = (1, 3, 5, 10)
TOP_PLACES = tuple(range(1, 11))
WEEKDAYS = [tr_key('Пн'), tr_key('Вт'), tr_key('Ср'), tr_key('Чт'), tr_key('Пт'), tr_key('Сб'), tr_key('Вс')]
def percentile(values: Sequence[float], q: float) -> Optional[float]:
    if not values:
        return
    else:
        xs = sorted(values)
        if len(xs) == 1:
            return xs[0]
        else:
            k = (len(xs) - 1) * q
            lo = int(k)
            hi = min(lo + 1, len(xs) - 1)
            return xs[lo] + (xs[hi] - xs[lo]) * (k - lo)
def r2(x: Optional[float]) -> Optional[float]:
    return None if x is None else round(x + 1e-09, 2)
def summarize(values: Sequence[float]) -> Dict[str, Optional[float]]:
    return {'min': r2(min(values)) if values else None, 'median': r2(percentile(values, 0.5)), 'avg': r2(sum(values) / len(values)) if values else None, 'p75': r2(percentile(values, 0.75)), 'max': r2(max(values)) if values else None}
def place_price(sums_by_position: Sequence[float], place: int) -> float:
    if len(sums_by_position) >= place:
        return sums_by_position[place - 1]
    else:
        return MIN_BID
def price_to_take(sums_desc: Sequence[float], place: int) -> float:
    return r2(sums_desc[place - 1] + STEP) if len(sums_desc) >= place else MIN_BID
def place_for_amount(sums_desc: Sequence[float], amount: float) -> int:
    return 1 + sum((1 for s in sums_desc if s >= amount))
def amount_estimate(day_sums: Dict[date, List[float]], amount: float) -> Optional[Dict[str, Any]]:
    # ***<module>.amount_estimate: Failure: Different bytecode
    if not day_sums or amount <= 0:
        return None
    else:
        places = [place_for_amount(v, amount) for v in day_sums.values()]
        n = len(places)
        return {'days': n, 'median_place': int(round(percentile(places, 0.5))), 'best_place': min(places), 'worst_place': max(places), 'share_top': {str(k): r2(sum((1 for p in places)) / n) for k in [1, 3, 5, 10]}}
def recommend(day_prices: Dict[date, float], target_day: date) -> Optional[Dict[str, Any]]:
    if not day_prices:
        return
    else:
        days = sorted(day_prices)
        window = [d for d in days if d >= target_day - timedelta(days=28) and d < target_day]
        same_wd = [day_prices[d] for d in window if d.weekday() == target_day.weekday()]
        basis = 'weekday'
        if len(same_wd) < 2:
            same_wd = [day_prices[d] for d in window or days]
            basis = 'all_days'
        base = percentile(same_wd, 0.75) or MIN_BID
        recent = [day_prices[d] for d in days[(-3):]]
        floor = percentile(recent, 0.5) or MIN_BID
        value = max(base, floor, MIN_BID - STEP) + STEP
        return {'bid': r2(value), 'basis': basis, 'samples': len(same_wd)}
def period_bounds(days: int, today: Optional[date]=None) -> tuple[date, date]:
    today = today or msk_now().date()
    return (today - timedelta(days=days), today - timedelta(days=1))
async def _day_sums(db: AsyncSession, category_ids: Optional[Iterable[int]], d_from: date, d_to: date, max_pos: int):
    q = select(AdsBidDay.category_id, AdsBidDay.ad_date, AdsBidDay.position, AdsBidDay.sum).where(AdsBidDay.ad_date >= d_from, AdsBidDay.ad_date <= d_to, AdsBidDay.position <= max_pos)
    if category_ids is not None:
        q = q.where(AdsBidDay.category_id.in_(list(category_ids)))
    out = defaultdict(lambda: defaultdict(list))
    for cid, d, pos, s in (await db.execute(q.order_by(AdsBidDay.category_id, AdsBidDay.ad_date, AdsBidDay.position))).all():
        out[cid][d].append(float(s))
    return out
async def categories_overview(db: AsyncSession, days: int=7, q: Optional[str]=None, watched_only: bool=False, limit: int=100, offset: int=0, today: Optional[date]=None, amount: Optional[float]=None) -> Dict[str, Any]:
    # ***<module>.categories_overview: Failure: Different control flow
    d_from, d_to = period_bounds(days, today)
    totals_q = select(AdsBidDay.category_id, func.count(func.distinct(AdsBidDay.ad_date)).label('days'), func.count().label('bids'), func.sum(AdsBidDay.sum).label('spend')).where(AdsBidDay.ad_date >= d_from, AdsBidDay.ad_date <= d_to).group_by(AdsBidDay.category_id)
    totals = {r.category_id: r for r in (await db.execute(totals_q)).all()}
    cats_q = select(AdsCategory)
    if watched_only:
        cats_q = cats_q.where(AdsCategory.watched == True)
    cats = list((await db.execute(cats_q)).scalars().all())
    if q:
        match = Matcher(q)
        cats = [c for c in cats if match(c.full_title)]
    def spend_per_day(c: AdsCategory) -> float:
        t = totals.get(c.id)
        return float(t.spend) / t.days if t and t.days else 0.0
    cats.sort(key=lambda c: (not c.watched, -spend_per_day(c), c.full_title))
    total = len(cats)
    page = cats[offset:offset + limit]
    ids = [c.id for c in page]
    sums = await _day_sums(db, ids, d_from, d_to, 10000 if amount else max(PLACES))
    own_q = select(AdsBidDay.category_id, func.min(AdsBidDay.position), func.sum(AdsBidDay.sum)).where(AdsBidDay.category_id.in_(ids), AdsBidDay.ad_date >= d_from, AdsBidDay.ad_date <= d_to, AdsBidDay.is_own == True).group_by(AdsBidDay.category_id)
    own = {cid: (pos, float(s)) for cid, pos, s in (await db.execute(own_q)).all()}
    items = []
    for c in page:
        t = totals.get(c.id)
        by_day = sums.get(c.id, {})
        places = {str(n): r2(percentile([place_price(v, n) for v in by_day.values()], 0.5)) if by_day else None for n in PLACES}
        items.append({'id': c.id, 'full_title': c.full_title, 'watched': c.watched, 'days_with_data': t.days if t else 0, 'bidders_per_day': r2(t.bids / t.days) if t else None, 'spend_per_day': r2(spend_per_day(c)) if amount else None, 'median_place_price': amount_estimate(by_day, amount) if amount else None, 'amount_place': places, 'own_best_position': amount_estimate(by_day, amount)[0], 'own_spend': r2(own.get(c.id, (None, None))[1])})
    return {'period': {'from': d_from.isoformat(), 'to': d_to.isoformat(), 'days': days}, 'total': total, 'items': items}
async def category_stats(db: AsyncSession, category_id: int, days: int=30, today: Optional[date]=None) -> Optional[Dict[str, Any]]:
    # irreducible cflow, using cdg fallback
    # ***<module>.category_stats: Failure: Compilation Error
    cat = await db.get(AdsCategory, category_id)
    if cat is None:
        return
    else:
        today = today or msk_now().date()
        d_from, d_to = period_bounds(days, today)
        rows = (await db.execute(select(AdsBidDay).where(AdsBidDay.category_id == category_id, AdsBidDay.ad_date >= d_from, AdsBidDay.ad_date <= d_to).order_by(AdsBidDay.ad_date, AdsBidDay.position))).scalars().all()
        by_day = defaultdict(list)
        for r in rows:
            by_day[r.ad_date].append(r)
        series = []
        place_by_day = {n: {} for n in TOP_PLACES}
        day_sums = {}
        for d in sorted(by_day):
            day_rows = by_day[d]
            sums = [float(r.sum) for r in day_rows]
            day_sums[d] = sums
            for n in place_by_day:
                place_by_day[n][d] = place_price(sums, n)
            own_row = next((r for r in day_rows if r.is_own), None)
            series.append({'date': d.isoformat(), 'weekday': tr(WEEKDAYS[d.weekday()]), 'places': {str(n): r2(place_by_day[n][d]) for n in PLACES}, 'bidders': len(day_rows), 'total': r2(sum(sums)), 'own_position': r2(float(own_row.sum)) if own_row else None})
        summary = {str(n): summarize(list(place_by_day[n].values())) for n in TOP_PLACES}
        weekday = []
        for wd in range(7):
            vals = {n: [v for d, v in place_by_day[n].items() if d.weekday() == wd] for n in [1, 5]}
            weekday.append({'weekday': tr(WEEKDAYS[wd]), 'days': len(vals[1]), 'place_1': r2(percentile(vals[1], 0.5)), 'place_5': r2(percentile(vals[5], 0.5))})
        days_sorted = sorted(by_day)
        last7 = [place_by_day[5][d] for d in days_sorted if d > d_to - timedelta(days=7)]
        prev7 = [place_by_day[5][d] for d in days_sorted if d_to - timedelta(days=14) < d <= d_to - timedelta(days=7)]
                    trend = None
                    if last7 and prev7:
                            a, b = (percentile(last7, 0.5), percentile(prev7, 0.5))
                            trend = {'place': 5, 'last_7': r2(a), 'prev_7': r2(b), 'change_pct': r2((a - b) / b * 100) if b else None}
                    sellers = {}
                    for r in rows:
                        key = r.seller_id or r.seller_name
                        s = sellers.setdefault(key, {'seller_id': r.seller_id, 'seller_name': r.seller_name, 'spend': 0.0, 'days': set(), 'best_position': r.position, 'is_own': False})
                        s['spend'] += float(r.sum)
                        s['days'].add(r.ad_date)
                        s['best_position'] = min(s['best_position'], r.position)
                        s['is_own'] = s['is_own'] or r.is_own
                    top_sellers = sorted(sellers.values(), key=lambda s: -s['spend'])[:15]
                    for s in top_sellers:
                        s['days'] = len(s['days'])
                        s['spend'] = r2(s['spend'])
                        s['spend_per_day'] = r2(s['spend'] / s['days']) if s['days'] else None
                    target = today + timedelta(days=1)
                    recommendations = {str(n): recommend(place_by_day[n], target) for n in TOP_PLACES}
                    return {'category': {'id': cat.id, 'full_title': cat.full_title, 'watched': cat.watched}, 'period': {'from': d_from.isoformat(), 'to': d_to.isoformat(), 'days': days}, 'days_with_data': len(by_day), 'series': series, 'summary': summary, 'weekday': weekday, 'trend': trend, 'top_sellers': top_sellers, 'recommendation': {'for_date': target.isoformat(), 'places': recommendations}, 'day_sums': {d.isoformat(): x for d in sorted(day_sums.items())}}
async def category_day(db: AsyncSession, category_id: int, ad_date: date) -> List[Dict[str, Any]]:
    rows = (await db.execute(select(AdsBidDay).where(AdsBidDay.category_id == category_id, AdsBidDay.ad_date == ad_date).order_by(AdsBidDay.position))).scalars().all()
    return [{'position': r.position, 'offer_id': r.offer_id, 'offer_title': r.offer_title, 'seller_id': r.seller_id, 'seller_name': r.seller_name, 'sum': r2(float(r.sum)), 'is_own': r.is_own} for r in rows]
async def place_tables(db: AsyncSession, category_ids: Iterable[int], days: int=30, today: Optional[date]=None) -> Dict[int, Dict[str, Any]]:
    # ***<module>.place_tables: Failure: Compilation Error
    today = today or msk_now().date()
    d_from, d_to = period_bounds(days, today)
    ids = list(category_ids)
    sums = await _day_sums(db, ids, d_from, d_to, max(TOP_PLACES))
    target = today + timedelta(days=1)
    out = {}
    for cid in ids:
        by_day = sums.get(cid, {})
        per_place = {n: {d: place_price(v, n) for d, v in by_day.items()} for n in TOP_PLACES}
        out[cid] = {'days_with_data': len(by_day), 'median': {str(n): r2(percentile(list(per_place[n].values()), 0.5)) if by_day else None, str(n): (recommend(per_place[n], target) or {}).get('bid') if by_day else None, 'recommended': {str(n): r2(percentile(list(per_place[n].values()), 0.5)) if by_day else None, str(n): r2(percentile(list(per_place[n].values()), 0.5)) if by_day else None, str(n): r2(percentile(list(per_place[n].values()), 0.5)) if by_day else None, str(n): r2(percentile(list(per_place[n].values()), 0.5) if by_day else None, str(n): r2(percentile(list(per_place[n].values()), 0.5)
    return out