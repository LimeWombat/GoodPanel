# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/market_picks.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from collections import defaultdict
from datetime import date
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from app.models.ads import AdsBidDay, AdsCategory, AdsDayCategory
from app.models.market import MarketCategory
from app.services.ads_analytics import MIN_BID, amount_estimate, percentile, period_bounds, price_to_take, r2
from app.services.ads_opportunities import GroupMatcher, demand_groups, observed_dates
from app.services.ads_stats_collector import msk_now
from app.services.catalog_demand_view import build_coverage, latest_rows, norm
from app.services.market_link import build_index, link_report
from app.services.market_tracker import WindowSales, window_sales
TOP_PLACE = 3
CHEAP_MARGIN = 0.05
MIN_SOLD = 5
LIST_LIMIT = 30
MIN_CATEGORY_DAYS = 3
THIN_DAY_SHARE = 0.5
def published_group_keys(rows: Sequence[Any], lots: Sequence[Any]) -> Set[str]:
    live = defaultdict(set)
    for lot in lots:
        if lot.status != 'paused':
            live[str(lot.category_type or '')].add(str(lot.nova_item_id or ''))
    return {norm(r.group_name) for r in rows if r.nova_id in live.get(r.category, set())}
def category_start_dates(cats: Sequence[AdsCategory], first_bid: Dict[int, date], first_captured: Dict[int, date]) -> Dict[int, date]:
    out = {}
    for c in cats:
        seen = msk_now(c.first_seen_at).date() if c.first_seen_at else None
        dates = [d for d in [seen, first_bid.get(c.id), first_captured.get(c.id)] if d is not None]
        if dates:
            out[c.id] = min(dates)
    return out
def day_coverage(observed: Sequence[date], starts: Dict[int, date]) -> List[Dict[str, Any]]:
    counts = {d: sum((1 for s in starts.values() if s <= d)) for d in observed}
    top = max(counts.values(), default=0)
    return [{'date': d.isoformat(), 'categories': n, 'thin': top > 0 and n < top * THIN_DAY_SHARE} for d, n in counts.items()]
def _market_demand(link: Optional[Tuple[str, str]], win: WindowSales, days: int) -> Dict[str, Any]:
    # ***<module>._market_demand: Failure: Different control flow
    out = link[0] if link else {'market_slug': None, 'market_sold_per_day': None, 'market_revenue_per_day': None, 'market_covered_days': 0}
    if not link:
        return out
    else:
        covered = min(win.covered.get(link[0], 0), days)
        out['market_covered_days'] = covered
        if covered:
            out['market_sold_per_day'] = r2(win.sold.get(link[0], 0.0) / covered)
            out['market_revenue_per_day'] = round(win.revenue.get(link[0], 0.0) / covered)
        return out
def _row(c: AdsCategory, comp: Dict[str, Any], group: Any, own_group: bool, own_days: int, counted_days: int=0) -> Dict[str, Any]:
    return {'id': c.id, 'full_title': c.full_title, 'demand_group': group[0], 'sold': group[1], 'own_lot': own_group, 'own_days': own_days, 'counted_days': counted_days, 'low_data': counted_days < MIN_CATEGORY_DAYS, **comp}
def collapse_by_game(rows: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    best = {}
    count = defaultdict(int)
    for r in rows:
        key = norm(r['demand_group'])
        count[key] += 1
        cur = best.get(key)
        if cur is None or (r['take_price'], r['bidders_per_day']) < (cur['take_price'], cur['bidders_per_day']):
            best[key] = r
    return [{**r, 'other_categories': count[key] - 1} for key, r in best.items()]
async def build_picks(db: AsyncSession, lots: Sequence[Any], days: int=7, amount: Optional[float]=None, min_sold: int=MIN_SOLD, limit: int=LIST_LIMIT, today: Optional[date]=None, own_category_ids: Optional[Set[int]]=None) -> Dict[str, Any]:
    # ***<module>.build_picks: Failure: Different control flow
    d_from, d_to = period_bounds(days, today)
    observed = await observed_dates(db, d_from, d_to)
    sums = defaultdict(lambda: defaultdict(list))
    bid_rows = await db.execute(select(AdsBidDay.category_id, AdsBidDay.ad_date, AdsBidDay.sum).where(AdsBidDay.ad_date >= d_from, AdsBidDay.ad_date <= d_to, AdsBidDay.is_own == False).order_by(AdsBidDay.category_id, AdsBidDay.ad_date, AdsBidDay.position))
    for cid, d, s in bid_rows.all():
        sums[cid][d].append(float(s))
    observed = sorted(set(observed) | {d for by_day in sums.values() for d in by_day})
    own_days = defaultdict(set)
    own_rows = await db.execute(select(AdsBidDay.category_id, AdsBidDay.ad_date).where(AdsBidDay.ad_date >= d_from, AdsBidDay.ad_date <= d_to, AdsBidDay.is_own == True))
    for cid, d in own_rows.all():
        own_days[cid].add(d)
    snapshot_at, demand_rows, prev = await latest_rows(db)
    match_group = GroupMatcher(demand_groups(demand_rows))
    own_keys = published_group_keys(demand_rows, lots)
    cats = list((await db.execute(select(AdsCategory))).scalars().all())
    first_bid = {cid: d for cid, d in (await db.execute(select(AdsBidDay.category_id, func.min(AdsBidDay.ad_date)).group_by(AdsBidDay.category_id))).all()}
    first_captured = {cid: d for cid, d in (await db.execute(select(AdsDayCategory.category_id, func.min(AdsDayCategory.ad_date)).group_by(AdsDayCategory.category_id))).all()}
    starts = category_start_dates(cats, first_bid, first_captured)
    tracker_cats = (await db.execute(select(MarketCategory.slug, MarketCategory.root, MarketCategory.title).where(MarketCategory.gone_at.is_(None)))).all()
    link = build_index([(a, b, c) for a, b, c in tracker_cats])
    win = await window_sales(db, days, d_to)
    ranked = []
    by_group = defaultdict(list)
    for c in cats:
        if not observed:
            break
        else:
            group = match_group(c.full_title)
            if not group or group[1] < min_sold:
                continue
            else:
                start = starts.get(c.id)
                counted = [d for d in observed if start is not None and d >= start]
                if not counted:
                    continue
                else:
                    day_sums = {d: sums.get(c.id, {}).get(d, []) for d in counted}
                    takes = [price_to_take(day_sums[d], TOP_PLACE) for d in counted]
                    take = r2(percentile(takes, 0.5)) or MIN_BID
                    comp = {'take_price': take, 'take_price_max': r2(max(takes)), 'place_1': r2(percentile([price_to_take(day_sums[d], 1) for d in counted], 0.5)), 'bidders_per_day': r2(sum((len(v) for v in day_sums.values())) / len(counted))}
                    if amount is not None:
                        est = amount_estimate(day_sums, amount)
                        comp['amount_place'] = est['median_place'] if est else None
                        comp['amount_top3_share'] = est['share_top']['3'] if est else None
                        if not est or est['median_place'] > TOP_PLACE:
                            continue
                    comp.update(_market_demand(link.resolve(c.full_title), win, days))
                    norm_group = norm(group[0])
                    row = _row(c, comp, group, own_category_ids is not None and c.id in own_category_ids, len(own_days.get(c.id, ())), len(counted))
                    ranked.append(row)
                    by_group[norm_group].append(row)
    per_day_mode = any((r['market_sold_per_day'] is not None for r in ranked))
    for r in ranked:
        if per_day_mode:
            r['sold_per_dollar'] = r2(r['market_sold_per_day'] / max(r['take_price'], MIN_BID)) if r['market_sold_per_day'] is not None else None
        else:
            r['sold_per_dollar'] = r2(r['sold'] / max(r['take_price'], MIN_BID))
    cheap = collapse_by_game([r for r in ranked if r['take_price'] <= MIN_BID + CHEAP_MARGIN + 1e-09])
    if per_day_mode:
        cheap.sort(key=lambda r: (-(r['market_sold_per_day'] if r['market_sold_per_day'] is not None else (-1)), r['take_price']))
        value = [r for r in collapse_by_game(ranked) if r['sold_per_dollar'] is not None]
    else:
        cheap.sort(key=lambda r: (-r['sold'], r['take_price'], r['bidders_per_day']))
        value = collapse_by_game(ranked)
    value.sort(key=lambda r: (-r['sold_per_dollar'], r['take_price']))
    cov = build_coverage(demand_rows, lots, prev, can_publish=True)
    missing = []
    seen = set()
    for m in cov['missing']:
        key = norm(m['group'])
        if not m['publishable'] or key in own_keys or key in seen or (m['sold'] or 0) < min_sold:
            continue
        else:
            seen.add(key)
            cands = by_group.get(key, [])
            best = min(cands, key=lambda r: (r['take_price'], r['bidders_per_day'])) if cands else None
            market = _market_demand(link.resolve(f"Игры > {m['group']}"), win, days)
            missing.append({'group': m['group'], 'category': m['category'], 'nova_id': m['nova_id'], 'name': m['name'], 'sold': m['sold'], 'margin_rub': m['margin_rub'], 'our_price_rub': m['our_price_rub'], 'market_sold_per_day': market['market_sold_per_day'], 'market_revenue_per_day': market['market_revenue_per_day'], 'ads_category': best})
    missing.sort(key=lambda x: (-(x['market_sold_per_day'] or 0) if per_day_mode else 0, -(x['sold'] or 0), x['ads_category']['take_price'] if x['ads_category'] else 9999))
    return {'period': d_from.isoformat(), 'demand_mode': {'from': d_to.isoformat(), 'to': days, 'days': len(observed), 'observed_days': day_coverage(observed, starts)}, 'params': 'per_day' if per_day_mode else 'total', 'demand_snapshot_at': {'amount': amount, 'place': TOP_PLACE, 'min_sold': min_sold, 'min_bid': MIN_BID}, 'missing': {'cheap_top': len(cheap), 'per_dollar': len(value), 'missing': len(missing)}}
async def link_overview(db: AsyncSession) -> Dict[str, Any]:
    tracker_cats = (await db.execute(select(MarketCategory.slug, MarketCategory.root, MarketCategory.title).where(MarketCategory.gone_at.is_(None)))).all()
    titles = list((await db.execute(select(AdsCategory.full_title))).scalars().all())
    return link_report(titles, build_index([(a, b, c) for a, b, c in tracker_cats]))