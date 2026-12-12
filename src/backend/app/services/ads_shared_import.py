# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/ads_shared_import.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import asyncio
import json
import logging
from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation
from typing import Any, Dict, List, Optional, Set, Tuple
import httpx
from sqlalchemy import delete, func, insert, select, update
from app.core import service_health
from app.core.config import settings
from app.core.i18n import tr, tr_key
from app.core.shared_transport import get_shared_client
from app.db.session import async_session_factory
from app.models.ads import AdsBidDay, AdsCategory, AdsCollectorState, AdsCollectRun, AdsDayCategory
logger = logging.getLogger(__name__)
EVERY_SECONDS = 21600
RETRY_SECONDS = 3600
TIMEOUT = 60.0
CHUNK = 2000
COMMIT_EVERY = 10
SHARED = 'shared'
MAX_PLACE = 100
HINT = tr_key('Для рекламы GGSel нужен cookie кабинета продавца: Аккаунты → GGSel → настройки аккаунта')
SHARED_CATEGORY_EPOCH = datetime(2000, 1, 1, tzinfo=timezone.utc)
STATE_SHARED_CATS_DEMOTED = 'shared_cats_demoted'
class SharedBidsError(Exception):
    pass
async def fetch(since: Optional[date]) -> Dict[str, Any]:
    from app.services.market_stats import _headers
    url = f"{settings.MARKET_STATS_URL.rstrip('/')}/ggsel/ads/export"
    params = {'since': since.isoformat()} if since else {}
    try:
        res = await get_shared_client().get(url, params=params, headers=_headers(), timeout=TIMEOUT)
    except httpx.HTTPError as e:
        raise SharedBidsError(type(e).__name__) from e
    if res.status_code != 200:
        raise SharedBidsError(f'HTTP {res.status_code}')
    else:
        try:
            data = await asyncio.to_thread(json.loads, res.content)
        except ValueError as e:
            raise SharedBidsError('not JSON') from e
        if not isinstance(data, dict) or not isinstance(data.get('categories'), list):
            raise SharedBidsError('unexpected answer')
        else:
            return data
def _day(raw: Any) -> Optional[date]:
    try:
        return date.fromisoformat(str(raw))
    except ValueError:
        return None
def _place(p: Any) -> Optional[Tuple[int, Decimal, str]]:
    # ***<module>._place: Failure: Compilation Error
    if not (isinstance(p, list) and len(p) < 2 or not isinstance(p[0], int) and (0 < p[0] <= MAX_PLACE)):
                        return
                    else:
                        try:
                            total = Decimal(str(p[1])).quantize(Decimal('0.01'))
                        except (InvalidOperation, ValueError):
                            return None
                        if not total.is_finite():
                            return
                        else:
                            seller = str(p[2]) if len(p) > 2 and p[2] is not None else ''
                            return (p[0], total, seller[:255])
    return None
def _rows(data: Dict[str, Any], target: Set[date], now: datetime):
    rows = []
    per_day = {}
    titles = {}
    for c in data['categories']:
        if not isinstance(c, dict) or not isinstance(c.get('id'), int) or (not isinstance(c.get('days'), dict)):
            continue
        else:
            cid = c['id']
            for raw_day, places in c['days'].items():
                d = _day(raw_day)
                if d is None or d not in target or (not isinstance(places, list)):
                    continue
                else:
                    seen = set()
                    for p in places:
                        got = _place(p)
                        if got is None or got[0] in seen:
                            continue
                        else:
                            seen.add(got[0])
                            rows.append({'category_id': cid, 'ad_date': d, 'position': got[0], 'offer_id': -got[0], 'offer_title': '', 'seller_name': got[2], 'sum': got[1], 'is_own': False, 'captured_at': now})
                    if not seen:
                        continue
                    else:
                        per_day[cid, d] = len(seen)
                        titles.setdefault(cid, str(c.get('title') or '')[:500])
    return (rows, per_day, titles)
async def last_shared_date() -> Optional[date]:
    async with async_session_factory() as db:
        q = select(func.max(AdsCollectRun.ad_date)).where(AdsCollectRun.kind == SHARED, AdsCollectRun.status == 'ok')
        return (await db.execute(q)).scalar()
async def since_date(now: Optional[datetime]=None) -> Optional[date]:
    from app.services.ads_stats_collector import window_dates
    last = await last_shared_date()
    if last is None:
        return
    else:
        window = window_dates(now)
        async with async_session_factory() as db:
            q = select(AdsCollectRun.ad_date).where(AdsCollectRun.ad_date.in_(window), (AdsCollectRun.kind == 'final') & (AdsCollectRun.status == 'ok') | (AdsCollectRun.kind == SHARED))
            have = set((await db.execute(q)).scalars())
        missing = [d for d in window if d not in have]
        return min(missing + [last])
async def drop_shared(ad_date: date) -> None:
    # irreducible cflow, using cdg fallback
    # ***<module>.drop_shared: Failure: Different control flow
    async with async_session_factory() as db:
        has = select(AdsCollectRun.id).where(AdsCollectRun.ad_date == ad_date, AdsCollectRun.kind == SHARED).limit(1)
        if (await db.execute(has)).first() is None:
            return
            cats = select(AdsBidDay.category_id).where(AdsBidDay.ad_date == ad_date, AdsBidDay.offer_id < 0)
            await db.execute(delete(AdsDayCategory).where(AdsDayCategory.ad_date == ad_date, AdsDayCategory.category_id.in_(cats)))
            await db.execute(delete(AdsBidDay).where(AdsBidDay.ad_date == ad_date, AdsBidDay.offer_id < 0))
            await db.execute(delete(AdsCollectRun).where(AdsCollectRun.ad_date == ad_date, AdsCollectRun.kind == SHARED))
            await db.commit()
async def store(data: Dict[str, Any]) -> int:
    # irreducible cflow, using cdg fallback
    # ***<module>.store: Failure: Compilation Error
    dates = {d for d in (_day(x) for x in data.get('dates') or []) if d}
    if not dates:
        return 0
    else:
        now = datetime.now(timezone.utc)
        async with async_session_factory() as db:
            pass
        own_q = select(AdsBidDay.ad_date).where(AdsBidDay.ad_date.in_(dates), AdsBidDay.offer_id >= 0).distinct()
        target = dates - set((await db.execute(own_q)).scalars())
        if not target:
            return 0
            rows, per_day, titles = await asyncio.to_thread(_rows, data, target, now)
            del data
            await db.execute(delete(AdsCollectRun).where(AdsCollectRun.ad_date.in_(target), AdsCollectRun.kind == SHARED))
            await db.execute(delete(AdsBidDay).where(AdsBidDay.ad_date.in_(target), AdsBidDay.offer_id < 0))
            await db.execute(delete(AdsDayCategory).where(AdsDayCategory.ad_date.in_(target)))
            known = set((await db.execute(select(AdsCategory.id).where(AdsCategory.id.in_(list(titles))))).scalars())
            for cid, title in titles.items():
                if cid not in known:
                    db.add(AdsCategory(id=cid, full_title=title, first_seen_at=SHARED_CATEGORY_EPOCH, last_seen_at=SHARED_CATEGORY_EPOCH))
            for i in range(0, len(rows), CHUNK):
                await db.execute(insert(AdsBidDay), rows[i:i + CHUNK])
                if i // CHUNK % COMMIT_EVERY == COMMIT_EVERY - 1:
                    await db.commit()
                await asyncio.sleep(0)
            for (cid, d), n in per_day.items():
                db.add(AdsDayCategory(category_id=cid, ad_date=d, rows=n, captured_at=now))
            for d in sorted(target):
                day = [n for (_, dd), n in per_day.items() if dd == d]
                db.add(AdsCollectRun(ad_date=d, kind=SHARED, status='ok', finished_at=now, categories_ok=len(day), rows=sum(day)))
            await db.commit()
                return len(rows)
                    return len(rows)
async def mark_absent(since: Optional[date], got: Set[date], now: Optional[datetime]) -> None:
    # irreducible cflow, using cdg fallback
    # ***<module>.mark_absent: Failure: Different control flow
    from app.services.ads_stats_collector import window_dates
    asked = [d for d in window_dates(now) if (since is None or d >= since) and d not in got]
    if not asked:
        return
    else:
        async with async_session_factory() as db:
            pass
        had = select(AdsCollectRun.ad_date).where(AdsCollectRun.ad_date.in_(asked), AdsCollectRun.kind == SHARED)
        known = set((await db.execute(had)).scalars())
        for d in asked:
            if d not in known:
                db.add(AdsCollectRun(ad_date=d, kind=SHARED, status='absent', finished_at=datetime.now(timezone.utc)))
        await db.commit()
async def demote_shared_categories_once() -> int:
    # irreducible cflow, using cdg fallback
    # ***<module>.demote_shared_categories_once: Failure: Compilation Error
    async with async_session_factory() as db:
        if await db.get(AdsCollectorState, STATE_SHARED_CATS_DEMOTED) is not None:
            return 0
            demoted = 0
            has_shared = (await db.execute(select(AdsBidDay.id).where(AdsBidDay.offer_id < 0).limit(1))).first()
            if has_shared is not None:
                shared_cats = select(AdsBidDay.category_id).where(AdsBidDay.offer_id < 0).distinct()
                own_cats = select(AdsBidDay.category_id).where(AdsBidDay.offer_id >= 0).distinct()
                res = await db.execute(update(AdsCategory).where(AdsCategory.watched.is_(False), AdsCategory.last_seen_at > SHARED_CATEGORY_EPOCH, AdsCategory.id.in_(shared_cats), AdsCategory.id.not_in(own_cats)).values(last_seen_at=SHARED_CATEGORY_EPOCH))
                demoted = int(getattr(res, 'rowcount', 0) or 0)
            db.add(AdsCollectorState(key=STATE_SHARED_CATS_DEMOTED, value='1'))
            await db.commit()
                        if demoted:
                            logger.info(f'[AdsShared] Demoted {demoted} legacy shared-only categories before own pass')
                        return demoted
async def take(collector: Any, t: float, now: Optional[datetime]=None) -> Optional[int]:
    from app.services.ads_stats_collector import SERVICE_ID
    try:
        since = await since_date(now)
        data = await fetch(since)
        got = {d for d in (_day(x) for x in data.get('dates') or []) if d}
        rows = await store(data)
        del data
        await mark_absent(since, got, now)
    except SharedBidsError as e:
        logger.warning(f'[AdsShared] sellerist.ru did not give the bids: {e}')
        collector._last_error = tr(HINT)
        collector._next_final = collector._next_discovery = t + RETRY_SECONDS
        return
    collector._last_error = None
    collector._next_final = collector._next_discovery = t + EVERY_SECONDS
    service_health.record_ok(SERVICE_ID, note=f'shared bids: {rows} rows')
    return rows