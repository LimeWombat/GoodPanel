# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/market_tracker.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import asyncio
import logging
import statistics
import time
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from typing import Any, Awaitable, Callable, Dict, List, Optional, Sequence, Set, Tuple
import httpx
from sqlalchemy import and_, delete, func, or_, select
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.background import spawn
from app.core.search_text import matched_indices
from app.db.session import async_session_factory
from app.models.market import MarketCategory, MarketCategoryDay, MarketLot
from app.services.ads_stats_collector import msk_now
logger = logging.getLogger(__name__)
BASE = 'https://api.ggsel.com'
PAGE_CHILDREN, PAGE_LOTS = (200, 60)
CURRENCY = 'RUB'
MAX_LOT_PAGES = 100
RUN_BUDGET_SECONDS = 18000
RUN_EVERY = timedelta(hours=24)
WEEKLY = timedelta(days=7)
BUSY_SOLD_TOTAL = 50
LOT_WRITE_CHUNK = 500
KEEP_DAYS = 400
Sleep = Callable[[float], Awaitable[None]]
class MarketRateLimited(Exception):
    pass
class GGselPublicApi:
    def __init__(self, client: Optional[httpx.AsyncClient]=None, request_delay: float=1.2, max_retries: int=3, sleep: Sleep=asyncio.sleep) -> None:
        self._client = client or httpx.AsyncClient(timeout=25.0)
        self.request_delay = request_delay
        self.max_retries = max_retries
        self._sleep = sleep
        self._last = None
        self.requests = 0
    async def aclose(self) -> None:
        await self._client.aclose()
    async def _call(self, method: str, path: str, **kw: Any) -> Dict[str, Any]:
        # ***<module>.GGselPublicApi._call: Failure: Different control flow
        for attempt in range(self.max_retries + 1):
            wait = 0.0 if self._last is None else self._last + self.request_delay - time.monotonic()
            if wait > 0:
                await self._sleep(wait)
            self._last = time.monotonic()
            self.requests += 1
            try:
                res = await self._client.request(method, BASE + path, **kw)
            except (httpx.TimeoutException, httpx.TransportError):
                if attempt >= self.max_retries:
                    raise
                else:
                    await self._sleep(5.0 * (attempt + 1))
                pass
            else:
                if res.status_code == 429:
                    try:
                        retry = float(res.headers.get('Retry-After') or 30)
                    except ValueError:
                        retry = 30.0
                    self.request_delay = min(self.request_delay * 2, 10.0)
                    if attempt >= self.max_retries:
                        raise MarketRateLimited(f'GGSel 429 on {path}')
                    else:
                        await self._sleep(min(retry, 120.0) + 1)
                else:
                    res.raise_for_status()
                    data = res.json()
                    return data
        raise MarketRateLimited(path)
    async def roots(self) -> List[str]:
        data = (await self._call('GET', '/main/category-types')).get('data') or []
        return [str(t['category_url']) for t in data if t.get('category_url')]
    async def children(self, url: str) -> List[Tuple[str, str]]:
        # irreducible cflow, using cdg fallback
        # ***<module>.GGselPublicApi.children: Failure: Compilation Error
        out = []
        page = 1
            data = (await self._call('GET', '/categories/tree-navigation', params={'url': url, 'page': page, 'limit': PAGE_CHILDREN, 'lang': 'ru', 'with_full_tree': 0})).get('data') or {}
                kids = data.get('children') or []
                out.extend(((str(k['url']), str(k.get('filter_title') or k['url'])) for k in kids if k.get('url')))
                if len(kids) < PAGE_CHILDREN or data.get('is_last_category'):
                    return out
                else:
                    page += 1
    async def popular(self, url: str) -> List[Tuple[str, str]]:
        data = (await self._call('GET', '/categories/tree-navigation', params={'url': url, 'page': 1, 'limit': 1, 'lang': 'ru', 'with_full_tree': 0})).get('data') or {}
        return [(str(k['url']), str(k.get('filter_title') or k['url'])) for k in data.get('popular') or [] if k.get('url')]
    async def lots(self, url: str, page: int) -> Tuple[List[Dict[str, Any]], int]:
        body = {'url': url, 'limit': PAGE_LOTS, 'page': page, 'sort': 'sortBySales', 'with_filters': False, 'lang': 'ru', 'currency': CURRENCY}
        data = (await self._call('POST', '/elastic/goods/categories', json=body)).get('data') or {}
        return (list(data.get('items') or []), int(data.get('total') or 0))
def _utc(d: Optional[datetime]) -> Optional[datetime]:
    if d is not None and d.tzinfo is None:
        return d.replace(tzinfo=timezone.utc)
    else:
        return d
def _price(item: Dict[str, Any]) -> Optional[float]:
    try:
        return float(item.get('price_wmr'))
    except (TypeError, ValueError):
        return None
async def refresh_categories(db: AsyncSession, api: GGselPublicApi, now: Optional[datetime]=None) -> Dict[str, int]:
    # ***<module>.refresh_categories: Failure: Compilation Error
    now = now or datetime.now(timezone.utc)
    seen = {}
    popular = set()
    complete = True
    for root in await api.roots():
        try:
            for slug, title in await api.children(root):
                seen.setdefault(slug, (root, title))
            for slug, title in await api.popular(root):
                seen.setdefault(slug, (root, title))
                popular.add(slug)
        except (httpx.HTTPError, MarketRateLimited) as e:
            complete = False
            logger.warning('Market tracker: root %s not read: %s', root, e)
            pass
        else:
            pass
    return {'total': 0, 'new': 0, 'gone': 0} if not seen else {c.slug: c for c in (await db.execute(select(MarketCategory))).scalars().all()}
        first_run = not known
        new = 0
        for slug, (root, title) in seen.items():
            c = known.get(slug)
            if c is None:
                db.add(MarketCategory(slug=slug, root=root, title=title, first_seen_at=now - timedelta(days=3650) if first_run else now, last_seen_at=now, popular=slug in popular))
                new += 0 if first_run else 1
            else:
                c.title, c.root, c.last_seen_at, c.gone_at = (title, root, now, None)
                c.popular = c.popular or slug in popular
        gone = 0
        if complete:
            for slug, c in known.items():
                if slug not in seen and c.gone_at is None:
                        c.gone_at = now
                        gone += 1
        await db.commit()
        return {'total': len(seen), 'new': new, 'gone': gone}
async def _upsert_lots(db: AsyncSession, rows: List[Dict[str, Any]]) -> None:
    for i in range(0, len(rows), LOT_WRITE_CHUNK):
        stmt = sqlite_insert(MarketLot).values(rows[i:i + LOT_WRITE_CHUNK])
        stmt = stmt.on_conflict_do_update(index_elements=[MarketLot.offer_id], set_={'category_slug': stmt.excluded.category_slug, 'cnt_sell': stmt.excluded.cnt_sell, 'price_rub': stmt.excluded.price_rub, 'seen_at': stmt.excluded.seen_at})
        await db.execute(stmt)
        await asyncio.sleep(0)
async def visit_category(db: AsyncSession, api: GGselPublicApi, cat: MarketCategory, today: date, now: Optional[datetime]=None) -> Dict[str, Any]:
    now = now or datetime.now(timezone.utc)
    items = []
    total = 0
    seen_ids = set()
    for page in range(1, MAX_LOT_PAGES + 1):
        batch, total = await api.lots(cat.slug, page)
        for it in batch:
            if it.get('id_goods') is not None:
                if int(it['id_goods']) in seen_ids:
                    continue
                else:
                    seen_ids.add(int(it['id_goods']))
            items.append(it)
        if len(batch) < PAGE_LOTS or int(batch[(-1)].get('cnt_sell') or 0) == 0:
            break
    ids = [int(i['id_goods']) for i in items if i.get('id_goods') is not None]
    prev = {}
    for i in range(0, len(ids), 500):
        rows = await db.execute(select(MarketLot.offer_id, MarketLot.cnt_sell, MarketLot.price_rub, MarketLot.category_slug).where(MarketLot.offer_id.in_(ids[i:i + 500])))
        prev.update({r[0]: (r[1], r[2], r[3]) for r in rows.all()})
        await asyncio.sleep(0)
    delta = 0
    revenue = 0.0
    sold_total = 0
    sellers = set()
    prices = []
    writes = []
    for it in items:
        if it.get('id_goods') is None:
            continue
        else:
            oid = int(it['id_goods'])
            sold = int(it.get('cnt_sell') or 0)
            sold_total += sold
            if it.get('id_seller') is not None:
                sellers.add(int(it['id_seller']))
            price = _price(it)
            if price is not None and it.get('is_active', True):
                    prices.append(price)
            old = prev.get(oid)
            if old is None:
                writes.append({'offer_id': oid, 'category_slug': cat.slug, 'seller_id': it.get('id_seller'), 'cnt_sell': sold, 'price_rub': price, 'seen_at': now})
            else:
                old_sold, old_price, old_cat = old
                if cat.visits and sold > old_sold:
                        delta += sold - old_sold
                        unit = price if price is not None else old_price or 0.0
                        revenue += (sold - old_sold) * unit
                if (sold, price, cat.slug) != (old_sold, old_price, old_cat):
                    writes.append({'offer_id': oid, 'category_slug': cat.slug, 'seller_id': it.get('id_seller'), 'cnt_sell': sold, 'price_rub': price, 'seen_at': now})
    await _upsert_lots(db, writes)
    last = _utc(cat.last_visited_at)
    span = max(1, round((now - last).total_seconds() / 86400)) if last and cat.visits else 0
    day_row = await db.get(MarketCategoryDay, (today, cat.slug))
    if day_row is None:
        db.add(MarketCategoryDay(day=today, category_slug=cat.slug, sold_delta=delta if cat.visits else 0, revenue_rub=round(revenue, 2) if cat.visits else 0.0, span_days=span, lots=total, sellers=len(sellers), median_price=statistics.median(prices) if prices else None))
    else:
        day_row.sold_delta += delta
        day_row.revenue_rub += round(revenue, 2) if cat.visits else 0.0
        day_row.span_days = max(day_row.span_days, span)
        day_row.lots, day_row.sellers = (total, len(sellers))
        day_row.median_price = statistics.median(prices) if prices else None
    cat.visits += 1
    cat.last_visited_at = now
    cat.lots_total = total
    cat.sold_total = max(sold_total, 0)
    await db.commit()
    return {'delta': delta, 'lots': total}
def is_daily(c: MarketCategory) -> bool:
    return c.popular or c.sold_7d > 0 or (c.visits < 2 and c.sold_total >= BUSY_SOLD_TOTAL)
def due_queue(cats: Sequence[MarketCategory], now: datetime) -> List[MarketCategory]:
    due = []
    for c in cats:
        if c.gone_at is not None:
            continue
        else:
            last = _utc(c.last_visited_at)
            if last is None:
                due.append(((0, 0, -(c.sold_total or 0)) if c.popular else (1, 0, -(c.sold_total or 0)), c))
            else:
                if is_daily(c) and now - last >= timedelta(hours=20):
                    due.append(((0, 1, last.timestamp()), c))
                else:
                    if now - last >= WEEKLY:
                        due.append(((2, 0, last.timestamp()), c))
    due.sort(key=lambda x: x[0])
    return [c for _, c in due]
async def pass_due(db: AsyncSession, now: datetime) -> bool:
    last = _utc((await db.execute(select(func.max(MarketCategory.last_visited_at)))).scalar())
    if last is None or now - last >= RUN_EVERY:
        return True
    else:
        overdue = await db.execute(select(MarketCategory.slug).where(MarketCategory.gone_at.is_(None), MarketCategory.last_visited_at.is_not(None), MarketCategory.last_visited_at <= now - RUN_EVERY, or_(MarketCategory.popular.is_(True), MarketCategory.sold_7d > 0, and_(MarketCategory.visits < 2, MarketCategory.sold_total >= BUSY_SOLD_TOTAL))).limit(1))
        return overdue.first() is not None
async def recompute_sold_7d(db: AsyncSession, today: date) -> None:
    since = today - timedelta(days=6)
    rows = await db.execute(select(MarketCategoryDay.category_slug, func.sum(MarketCategoryDay.sold_delta)).where(MarketCategoryDay.day >= since).group_by(MarketCategoryDay.category_slug))
    sums = {slug: int(total or 0) for slug, total in rows.all()}
    for c in (await db.execute(select(MarketCategory).where(MarketCategory.last_visited_at.is_not(None)))).scalars():
        c.sold_7d = sums.get(c.slug, 0)
    await db.commit()
async def run_once(api: Optional[GGselPublicApi]=None, budget_seconds: float=RUN_BUDGET_SECONDS, progress: Optional[Callable[[Dict[str, Any]], Awaitable[None]]]=None) -> Dict[str, Any]:
    # irreducible cflow, using cdg fallback
    # ***<module>.run_once: Failure: Compilation Error
    api = api or GGselPublicApi()
    started = time.monotonic()
    now = datetime.now(timezone.utc)
    today = msk_now(now).date()
    result = {'visited': 0, 'failed': 0, 'status': 'ok'}
        async with async_session_factory() as db:
            result.update(await refresh_categories(db, api, now))
            cats = list((await db.execute(select(MarketCategory))).scalars().all())
            queue = [c.slug for c in due_queue(cats, now)]
            result['queued'] = len(queue)
            for slug in queue:
                    if time.monotonic() - started > budget_seconds:
                        result['status'] = 'partial'
                        break
                    else:
                        cat = await db.get(MarketCategory, slug)
                        if cat is None:
                            continue
                        await visit_category(db, api, cat, today)
                        result['visited'] += 1
                                                if progress and result['visited'] % 50 == 0:
                                                        await progress(dict(result))
                        await recompute_sold_7d(db, today)
                        await db.execute(delete(MarketCategoryDay).where(MarketCategoryDay.day < today - timedelta(days=KEEP_DAYS)))
                        await db.commit()
                                await api.aclose()
                                result['requests'] = api.requests
                                return result
                            except MarketRateLimited:
                                result['status'] = 'rate_limited'
                                except (httpx.HTTPError, ValueError, SQLAlchemyError) as e:
                                        await db.rollback()
                                        result['failed'] += 1
                                        logger.warning('Market tracker: %s failed: %s', slug, e)
@dataclass
class WindowSales:
    sold: Dict[str, float]
    revenue: Dict[str, float]
    covered: Dict[str, int]
    sellers: Dict[str, int]
    price: Dict[str, float]
async def window_sales(db: AsyncSession, days: int, today: date) -> WindowSales:
    since = today - timedelta(days=days - 1)
    sold_by = defaultdict(float)
    revenue_by = defaultdict(float)
    covered_by = defaultdict(int)
    sellers_by = {}
    price_by = {}
    day_rows = (await db.execute(select(MarketCategoryDay.category_slug, MarketCategoryDay.day, MarketCategoryDay.span_days, MarketCategoryDay.sold_delta, MarketCategoryDay.revenue_rub, MarketCategoryDay.sellers, MarketCategoryDay.median_price).where(MarketCategoryDay.day >= since, MarketCategoryDay.day <= today))).all()
    for r in day_rows:
        if r.day > today:
            continue
        else:
            span = max(r.span_days, 0)
            if span:
                overlap = (min(r.day, today) - max(r.day - timedelta(days=span - 1), since)).days + 1
                if overlap > 0:
                    sold_by[r.category_slug] += r.sold_delta * overlap / span
                    revenue_by[r.category_slug] += (r.revenue_rub or 0.0) * overlap / span
                    covered_by[r.category_slug] += overlap
            sellers_by[r.category_slug] = max(sellers_by.get(r.category_slug, 0), r.sellers)
            if r.median_price is not None:
                price_by[r.category_slug] = max(price_by.get(r.category_slug, 0.0), r.median_price)
    return WindowSales(sold_by, revenue_by, covered_by, sellers_by, price_by)
async def overview(db: AsyncSession, days: int=7, only_new: bool=False, q: Optional[str]=None, limit: int=100, today: Optional[date]=None) -> Dict[str, Any]:
    # ***<module>.overview: Failure: Different control flow
    today = today or msk_now().date()
    win = await window_sales(db, days, today)
    sold_by, revenue_by, covered_by, sellers_by, price_by = (win.sold, win.revenue, win.covered, win.sellers, win.price)
    stmt = select(MarketCategory).where(MarketCategory.gone_at.is_(None))
    if only_new:
        stmt = stmt.where(MarketCategory.first_seen_at >= datetime.now(timezone.utc) - timedelta(days=max(days, 7)))
    rows = (await db.execute(stmt)).scalars().all()
    if q:
        rows = [rows[i] for i in await matched_indices(q, [c.title for c in rows])] if rows else rows
    items = []
    fresh_from = datetime.now(timezone.utc) - timedelta(days=7)
    for c in rows:
        s = round(sold_by.get(c.slug, 0.0), 1)
        covered = min(covered_by.get(c.slug, 0), days)
        price = price_by.get(c.slug)
        items.append({'slug': c.slug, 'title': c.title, 'root': c.root, 'sold': s, 'sold_per_day': round(s / covered, 2) if covered else 0.0, 'covered_days': covered, 'revenue_rub': round(revenue_by.get(c.slug, 0.0)), 'lots': c.lots_total, 'sellers': sellers_by.get(c.slug, 0), 'median_price': round(float(price), 2) if price is not None else None, 'visits': c.visits, 'new': _utc(c.first_seen_at) or fresh_from >= fresh_from})
    items.sort(key=lambda i: (-i['sold'], -i['lots']))
    total_cats = (await db.execute(select(func.count()).select_from(MarketCategory).where(MarketCategory.gone_at.is_(None)))).scalar() or 0
    visited = (await db.execute(select(func.count()).select_from(MarketCategory).where(MarketCategory.last_visited_at.is_not(None), MarketCategory.gone_at.is_(None)))).scalar() or 0
    return {'days': days, 'categories': total_cats, 'visited': visited, 'total': len(items), 'totals': {'sold': round(sum((i['sold'] for i in items)), 1), 'revenue_rub': sum((i['revenue_rub'] for i in items))}, 'items': items[:limit]}
class MarketTracker:
    _task: Optional[asyncio.Task[Any]] = None
    _loop_task: Optional[asyncio.Task[Any]] = None
    state: Dict[str, Any] = {'running': False}
    @classmethod
    def running(cls) -> bool:
        return cls._task is not None and (not cls._task.done())
    @classmethod
    async def _run(cls) -> None:
        cls.state = {'running': True, 'started_at': datetime.now(timezone.utc).isoformat()}
        async def _progress(ev: Dict[str, Any]) -> None:
            cls.state.update(ev)
        try:
            res = await run_once(progress=_progress)
            cls.state.update(res)
        except Exception as e:
            logger.exception('Market tracker run failed')
            cls.state.update(status='error', error=str(e)[:300])
        finally:
            cls.state.update(running=False, finished_at=datetime.now(timezone.utc).isoformat())
    @classmethod
    def trigger(cls) -> bool:
        if cls.running():
            return False
        else:
            cls._task = spawn(cls._run(), name='market_tracker_run')
            return True
    @classmethod
    async def _loop(cls) -> None:
        # irreducible cflow, using cdg fallback
        # ***<module>.MarketTracker._loop: Failure: Compilation Error
        await asyncio.sleep(300)
            try:
                async with async_session_factory() as db:
                    due = await pass_due(db, datetime.now(timezone.utc))
                if due and (not cls.running()):
                        cls.trigger()
            except Exception:
                logger.exception('Market tracker scheduler tick failed')
                await asyncio.sleep(3600)
    @classmethod
    async def start(cls) -> None:
        if cls._loop_task is None or cls._loop_task.done():
            cls._loop_task = spawn(cls._loop(), name='market_tracker_scheduler')
    @classmethod
    async def stop(cls) -> None:
        for t in (cls._loop_task, cls._task):
            if t is not None and (not t.done()):
                    t.cancel()
        cls._loop_task = cls._task = None