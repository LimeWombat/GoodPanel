# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/ads_stats_collector.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import asyncio
import json
import logging
import re
import time
from datetime import date, datetime, timedelta, timezone
from decimal import ROUND_HALF_UP, Decimal
from typing import Any, Awaitable, Callable, Dict, List, Optional, Tuple
from sqlalchemy import delete, func, select, update
from sqlalchemy.exc import SQLAlchemyError
from app.core import service_health
from app.core.background import spawn
from app.core.crypto import decrypt_secret
from app.core.i18n import tr
from app.db.session import async_session_factory
from app.models.ads import AdsBidDay, AdsCategory, AdsCollectorState, AdsCollectRun, AdsDayCategory, AdsSearchTerm
from app.models.marketplace_account import MarketplaceAccount
from app.services.ads_collect_retry import error_text, final_delay, gave_up_dates, report_tick, run_final_dates
logger = logging.getLogger(__name__)
MSK = timezone(timedelta(hours=3))
WINDOW_DAYS = 10
FINAL_AFTER_MSK = (0, 30)
MAX_ATTEMPTS_PER_DATE = 3
MAX_PAGES = 20
PAGE_ROWS = 100
AUTH_RETRY_SECONDS = 3600
ERROR_RETRY_SECONDS = 1800
NOTIFY_EVERY_SECONDS = 21600
TICK_SECONDS = 60
FIRST_RUN_DELAY_SECONDS = 90
SERVICE_ID = 'ads_collector'
DISCOVERY_INTERVAL_SECONDS = 600
DISCOVERY_TERMS_PER_RUN = 15
SEARCH_DELAY_SECONDS = 6.0
SEARCH_BACKOFF_SECONDS = (1800, 3600, 7200, 14400, 21600)
MISSING_CHECK_SECONDS = 900
MISSING_REPEAT_SECONDS = 43200
KEPT_DAYS = 10
HISTORY_DAYS = 400
CONTROL_TERM = 'steam'
REFUSED_TERM = (-1)
STATE_SEARCH_BLOCKS = 'search_blocks'
STATE_SEARCH_UNTIL = 'search_blocked_until'
STATE_MISSING_ALERT = 'missing_alert'
TERM_REFRESH_DAYS = 7
KNOWN_CATEGORY_DAYS = 30
STATE_GAP = 'gap:'
MAX_ALL_PAGES = 200
GAP_STOP_WORDS = frozenset('steam key ключ ключи гифт gift авто автовыдача выдача моментально мгновенно быстро аккаунт аккаунта аккаунте покупка подписка на ваш ваш для pc пк ps ps4 ps5 xbox one series nintendo switch epic games edition издание deluxe ultimate gold premium standard все всех дополнения dlc бонус бонусы подарок ru rus россия рф снг kz global глобал region регион турция без guard лучшая цена скидка новый новая the and of for with игра игры game online'.split())
ClientFactory = Callable[[], Awaitable[Any]]
def title_terms(title: str) -> List[str]:
    return list(dict.fromkeys((w.lower()[:100] for w in re.findall('\\w{2,}', title or ''))))
def offer_query(title: str) -> Optional[str]:
    for w in title_terms(title):
        if len(w) >= 3 and (not w.isdigit()) and (w not in GAP_STOP_WORDS):
                    return w
    return
def msk_now(now: Optional[datetime]=None) -> datetime:
    return (now or datetime.now(timezone.utc)).astimezone(MSK)
def to_usd(value: Any) -> Decimal:
    return Decimal(str(value or 0)).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
def due_final_dates(done: Dict[date, bool], attempts: Dict[date, int], now: Optional[datetime]=None) -> List[date]:
    local = msk_now(now)
    today = local.date()
    dates = []
    for back in range(WINDOW_DAYS, 0, (-1)):
        d = today - timedelta(days=back)
        if back == 1 and (local.hour, local.minute) < FINAL_AFTER_MSK:
                continue
        if done.get(d) or attempts.get(d, 0) >= MAX_ATTEMPTS_PER_DATE:
            continue
        else:
            dates.append(d)
    return dates
def window_dates(now: Optional[datetime]=None) -> List[date]:
    return due_final_dates({}, {}, now)
async def default_client_factory():
    from app.services.ggsel_client_factory import ggsel_client_for
    async with async_session_factory() as db:
        rows = await db.execute(select(MarketplaceAccount).where(MarketplaceAccount.marketplace == 'ggsel', MarketplaceAccount.is_active == True).order_by(MarketplaceAccount.id))
        accounts = rows.scalars().all()
    for acc in accounts:
        raw = decrypt_secret(acc.credentials_encrypted) if acc.credentials_encrypted else None
        client = await ggsel_client_for(acc, raw_key=raw or '')
        if client.cookies:
            return client
async def ggsel_connected() -> bool:
    async with async_session_factory() as db:
        found = await db.execute(select(MarketplaceAccount.id).where(MarketplaceAccount.marketplace == 'ggsel', MarketplaceAccount.is_active == True).limit(1))
        return found.first() is not None
class AdsStatsCollector:
    request_delay: float = 1.0
    client_factory: ClientFactory = staticmethod(default_client_factory)
    _task: Optional[asyncio.Task] = None
    _missing_task: Optional[asyncio.Task] = None
    _started_at: Optional[float] = None
    _next_final: float = 0.0
    _next_discovery: float = 0.0
    _search_blocks: int = 0
    _search_note: Optional[str] = None
    _state_loaded: bool = False
    _next_missing_check: float = 0.0
    _last_notify: float = 0.0
    _last_error: Optional[str] = None
    _last_final: List[Tuple[str, str, int]] = []
    _lock: Optional[asyncio.Lock] = None
    @classmethod
    def reset(cls) -> None:
        cls._next_final = cls._next_discovery = cls._last_notify = 0.0
        cls._search_blocks = 0
        cls._search_note = None
        cls._state_loaded = False
        cls._next_missing_check = 0.0
        cls._last_error = None
        cls._last_final = []
        cls._started_at = None
        cls._lock = None
    @classmethod
    def wake(cls) -> None:
        cls._next_final = 0.0
        if not cls._search_blocks:
            cls._next_discovery = 0.0
    @classmethod
    def _get_lock(cls) -> asyncio.Lock:
        if cls._lock is None:
            cls._lock = asyncio.Lock()
        return cls._lock
    @staticmethod
    async def _get_state(key: str) -> Optional[str]:
        # irreducible cflow, using cdg fallback
        async with async_session_factory() as db:
            row = await db.get(AdsCollectorState, key)
            return row.value if row else None
    @staticmethod
    async def _set_state(key: str, value: Optional[str]) -> None:
        # irreducible cflow, using cdg fallback
        async with async_session_factory() as db:
            row = await db.get(AdsCollectorState, key)
            if value is None:
                if row is not None:
                    await db.delete(row)
            else:
                if row is None:
                    db.add(AdsCollectorState(key=key, value=value))
                else:
                    row.value = value
                    row.updated_at = datetime.now(timezone.utc)
            await db.commit()
    @classmethod
    async def _load_state(cls) -> None:
        if cls._state_loaded:
            return
        else:
            cls._state_loaded = True
            try:
                blocks = int(await cls._get_state(STATE_SEARCH_BLOCKS) or 0)
                until = float(await cls._get_state(STATE_SEARCH_UNTIL) or 0)
            except Exception as e:
                logger.warning(f'[AdsStatsCollector] cannot read saved state: {e}')
                return
            cls._search_blocks = blocks
            if until > time.time():
                cls._next_discovery = max(cls._next_discovery, until)
                cls._search_note = cls._block_note(until)
                cls._last_error = cls._search_note
    @staticmethod
    def _block_note(until: float) -> str:
        at = datetime.fromtimestamp(until, MSK).strftime('%d.%m %H:%M')
        return tr('GGsel временно ограничил поиск ставок, повтор после {at} МСК; сессия в порядке', at=at)
    @classmethod
    async def _mark_interrupted(cls) -> int:
        # irreducible cflow, using cdg fallback
        async with async_session_factory() as db:
            res = await db.execute(update(AdsCollectRun).where(AdsCollectRun.status == 'running').values(status='interrupted', finished_at=datetime.now(timezone.utc), error=tr('Прервано перезапуском сервиса; день будет продолжен')))
            await db.commit()
            return res.rowcount or 0
    @classmethod
    async def _pause(cls) -> None:
        service_health.heartbeat(SERVICE_ID)
        if cls.request_delay:
            await asyncio.sleep(cls.request_delay)
    @classmethod
    async def fetch_categories(cls, client, ad_date: date) -> List[Dict[str, Any]]:
        # ***<module>.AdsStatsCollector.fetch_categories: Failure: Different bytecode
        out = []
        for page in range(1, MAX_PAGES + 1):
            res = await client.ads_list_categories(ad_date, page=page, rows=PAGE_ROWS)
            await cls._pause()
            out.extend((c for c in res['data'] if c.get('id')))
            if page >= int((res.get('pagination') or {}).get('total_pages') or 1):
                return out
        return out
    @classmethod
    async def fetch_bids(cls, client, category_id: int, ad_date: date) -> List[Dict[str, Any]]:
        # ***<module>.AdsStatsCollector.fetch_bids: Failure: Different control flow
        rows = []
        for page in range(1, MAX_PAGES + 1):
            res = await client.ads_list_bids(category_id, ad_date, page=page, rows=PAGE_ROWS)
            await cls._pause()
            for item in res['data']:
                offer = item.get('offer') or {}
                seller = item.get('seller') or {}
                if not offer.get('id'):
                    continue
                else:
                    rows.append({'position': len(rows) + 1, 'offer_id': int(offer['id']), 'offer_title': str(offer.get('title') or '')[:500], 'seller_id': int(seller['id']) if seller.get('id') else None, 'seller_name': to_usd(item.get('sum')), 'sum': bool(item.get('is_own'))})
            if page >= int((res.get('pagination') or {}).get('total_pages') or 1):
                return rows
        return rows
    @staticmethod
    async def _upsert_categories(db, categories: List[Dict[str, Any]]) -> int:
        now = datetime.now(timezone.utc)
        new = 0
        terms = set()
        for c in categories:
            terms.update(title_terms(c.get('full_category_title') or ''))
            cat = await db.get(AdsCategory, int(c['id']))
            if cat is None:
                db.add(AdsCategory(id=int(c['id']), full_title=str(c.get('full_category_title') or '')[:500], first_seen_at=now, last_seen_at=now))
                new += 1
            else:
                cat.last_seen_at = now
                if c.get('full_category_title'):
                    cat.full_title = str(c['full_category_title'])[:500]
        if terms:
            known = set((await db.execute(select(AdsSearchTerm.term).where(AdsSearchTerm.term.in_(terms)))).scalars().all())
            for t in terms - known:
                db.add(AdsSearchTerm(term=t))
        await db.flush()
        return new
    @staticmethod
    async def _save_day(db, category_id: int, ad_date: date, rows: List[Dict[str, Any]]) -> None:
        await db.execute(delete(AdsBidDay).where(AdsBidDay.category_id == category_id, AdsBidDay.ad_date == ad_date))
        await db.execute(delete(AdsDayCategory).where(AdsDayCategory.category_id == category_id, AdsDayCategory.ad_date == ad_date))
        now = datetime.now(timezone.utc)
        seen = set()
        for r in rows:
            if r['offer_id'] in seen:
                continue
            else:
                seen.add(r['offer_id'])
                db.add(AdsBidDay(category_id=category_id, ad_date=ad_date, captured_at=now, **r))
        db.add(AdsDayCategory(category_id=category_id, ad_date=ad_date, rows=len(seen), captured_at=now))
    @classmethod
    async def run_final(cls, client, ad_date: date, kind: str='final') -> AdsCollectRun:
        # irreducible cflow, using cdg fallback
        # ***<module>.AdsStatsCollector.run_final: Failure: Compilation Error
        from app.connectors.ggsel_client import GGselAdsAuthError, GGselAdsRateLimited
        from app.services.ads_collect_retry import finish_run
        async with async_session_factory() as db:
            run = AdsCollectRun(ad_date=ad_date, kind=kind, status='running')
            db.add(run)
            await db.commit()
                try:
                    top = [] if kind == 'topup' else await cls.fetch_categories(client, ad_date)
                    await cls._upsert_categories(db, top)
                    known = (await db.execute(select(AdsCategory.id).where(cls._known_filter()))).scalars().all()
                    ids = list(dict.fromkeys([int(c['id']) for c in top] + list(known)))
                    saved = set((await db.execute(select(AdsDayCategory.category_id).where(AdsDayCategory.ad_date == ad_date))).scalars().all())
                    if saved:
                        logger.info(f'[AdsStatsCollector] {ad_date}: carrying on, {len(saved)} categories already saved')
                    ids = [cid for cid in ids if cid not in saved]
                    await db.commit()
                    ok = failed = saved_rows = 0
                    for cid in ids:
                        service_health.heartbeat(SERVICE_ID)
                        try:
                            rows = await cls.fetch_bids(client, cid, ad_date)
                            await cls._save_day(db, cid, ad_date, rows)
                            run.categories_ok, run.rows = (ok + 1, saved_rows + len(rows))
                            await db.commit()
                            ok += 1
                            saved_rows += len(rows)
                        except (GGselAdsAuthError, GGselAdsRateLimited):
                            raise
                        except Exception as e:
                            await db.rollback()
                            failed += 1
                            error = tr('Категория {cid}: {item}', cid=cid, item=error_text(e)[:300])
                            run.categories_ok, run.categories_failed, run.rows, run.error = (ok, failed, saved_rows, error)
                            logger.warning(f'[AdsStatsCollector] {ad_date} category {cid} failed: {error}')
                        else:
                            pass
                    run.status = 'ok' if failed == 0 else 'partial'
                except GGselAdsAuthError as e:
                    await db.rollback()
                    run.status = 'auth_error'
                    run.error = error_text(e)[:500]
                    raise
                except Exception as e:
                    await db.rollback()
                    run.status = 'error'
                    run.error = error_text(e)[:500]
                    raise
                    await finish_run(db, run)
                    await db.refresh(run)
                    return run
    @classmethod
    async def run_discovery(cls, client, now: Optional[datetime]=None, limit: int=DISCOVERY_TERMS_PER_RUN) -> int:
        # irreducible cflow, using cdg fallback
        # ***<module>.AdsStatsCollector.run_discovery: Failure: Different control flow
        from app.connectors.ggsel_client import GGselAdsForbidden
        today = msk_now(now).date()
        stale = datetime.now(timezone.utc) - timedelta(days=TERM_REFRESH_DAYS)
        found = 0
        async with async_session_factory() as db:
            if not (await db.execute(select(AdsSearchTerm.term).limit(1))).first():
                titles = (await db.execute(select(AdsCategory.id, AdsCategory.full_title).where(cls._known_filter()))).all()
                await cls._upsert_categories(db, [{'id': i, 'full_category_title': t} for i, t in titles])
                await db.commit()
            terms = (await db.execute(select(AdsSearchTerm).where((AdsSearchTerm.last_queried_at == None) | (AdsSearchTerm.last_queried_at < stale)).where(AdsSearchTerm.results != REFUSED_TERM).order_by(AdsSearchTerm.last_queried_at.is_not(None), AdsSearchTerm.last_queried_at, AdsSearchTerm.term).limit(limit))).scalars().all()
            for term in terms:
                try:
                    res = await client.ads_list_categories(today, page=1, rows=PAGE_ROWS, q=term.term)
                except GGselAdsForbidden:
                    if cls.request_delay:
                        await asyncio.sleep(SEARCH_DELAY_SECONDS)
                    await client.ads_list_categories(today, page=1, rows=1, q=CONTROL_TERM)
                    logger.warning(f'[AdsStatsCollector] GGsel не принимает слово поиска «{term.term}», пропускаю его')
                    term.last_queried_at = datetime.now(timezone.utc)
                    term.results = REFUSED_TERM
                    await db.commit()
                else:
                    if cls.request_delay:
                        await asyncio.sleep(SEARCH_DELAY_SECONDS)
                    cats = [c for c in res['data'] if c.get('id')]
                    found += await cls._upsert_categories(db, cats)
                    term.last_queried_at = datetime.now(timezone.utc)
                    term.results = len(cats)
                    await db.commit()
                return found
    @staticmethod
    def _known_filter():
        since = datetime.now(timezone.utc) - timedelta(days=KNOWN_CATEGORY_DAYS)
        return (AdsCategory.watched == True) | (AdsCategory.last_seen_at >= since)
    @classmethod
    async def fetch_all_offers(cls, client, ad_date: date) -> Dict[int, str]:
        # ***<module>.AdsStatsCollector.fetch_all_offers: Failure: Different bytecode
        out = {}
        for page in range(1, MAX_ALL_PAGES + 1):
            res = await client.ads_list_bids(None, ad_date, page=page, rows=PAGE_ROWS)
            await cls._pause()
            for item in res['data']:
                offer = item.get('offer') or {}
                if offer.get('id'):
                    out.setdefault(int(offer['id']), str(offer.get('title') or ''))
            if page >= int((res.get('pagination') or {}).get('total_pages') or 1):
                return out
        return out
    @classmethod
    async def scan_gap(cls, client, ad_date: date) -> Dict[str, Any]:
        listed = await cls.fetch_all_offers(client, ad_date)
        async with async_session_factory() as db:
            saved = set((await db.execute(select(AdsBidDay.offer_id).where(AdsBidDay.ad_date == ad_date).distinct())).scalars().all())
        missing = [title for oid, title in listed.items() if oid not in saved]
        counts = {}
        for title in missing:
            q = offer_query(title)
            if q:
                counts[q] = counts.get(q, 0) + 1
        return {'listed': len(listed), 'missing': len(missing), 'queue': sorted(counts, key=lambda w: (-counts[w], w))}
    @classmethod
    async def _gap(cls, ad_date: date) -> Optional[Dict[str, Any]]:
        raw = await cls._get_state(STATE_GAP + ad_date.isoformat())
        return json.loads(raw) if raw else None
    @classmethod
    async def _set_gap(cls, ad_date: date, gap: Dict[str, Any]) -> None:
        await cls._set_state(STATE_GAP + ad_date.isoformat(), json.dumps(gap, ensure_ascii=False))
    @classmethod
    async def _unsaved_known(cls, ad_date: date) -> int:
        # irreducible cflow, using cdg fallback
        # ***<module>.AdsStatsCollector._unsaved_known: Failure: Compilation Error
        async with async_session_factory() as db:
            saved = select(AdsDayCategory.category_id).where(AdsDayCategory.ad_date == ad_date)
            return int(await db.execute((select(func.count(AdsCategory.id)).where(cls._known_filter(), AdsCategory.id.not_in(saved))).scalar() or 0)
    @classmethod
    async def run_topups(cls, client, dates: List[date]) -> List[AdsCollectRun]:
        runs = []
        for d in dates:
            if await cls._unsaved_known(d):
                runs.append(await cls.run_final(client, d, kind='topup'))
        return runs
    @classmethod
    async def run_gap_scans(cls, client, dates: List[date], now: Optional[datetime]=None) -> Optional[date]:
        window = window_dates(now)
        if window:
            async with async_session_factory() as db:
                await db.execute(delete(AdsCollectorState).where(AdsCollectorState.key.like(STATE_GAP + '%'), AdsCollectorState.key < STATE_GAP + window[0].isoformat()))
                await db.commit()
        for d in dates:
            gap = await cls._gap(d)
            if gap is not None and (gap['queue'] or gap.get('rescanned')):
                    continue
            scan = await cls.scan_gap(client, d)
            if gap is None:
                gap = {**scan, **{'searched': 0, 'found': 0, 'rescanned': False}}
            else:
                gap.update(listed=scan['listed'], missing=scan['missing'], rescanned=True)
            gap['scanned_at'] = datetime.now(timezone.utc).isoformat()
            await cls._set_gap(d, gap)
            logger.info(f"[AdsStatsCollector] {d}: {gap['missing']} of {gap['listed']} offers with bids are in no saved category, {len(gap['queue'])} words to search")
            return d
    @classmethod
    async def run_gap_search(cls, client, dates: List[date], limit: int) -> int:
        # irreducible cflow, using cdg fallback
        # ***<module>.AdsStatsCollector.run_gap_search: Failure: Different control flow
        from app.connectors.ggsel_client import GGselAdsForbidden
        used = 0
        for d in dates:
                if used >= limit:
                    return used
                gap = await cls._gap(d)
                if not gap or not gap['queue']:
                    continue
                while gap['queue'] and used < limit:
                        word = gap['queue'][0]
                        try:
                            res = await client.ads_list_categories(d, page=1, rows=PAGE_ROWS, q=word)
                            cats = [c for c in res['data'] if c.get('id')]
                        except GGselAdsForbidden:
                            if cls.request_delay:
                                await asyncio.sleep(SEARCH_DELAY_SECONDS)
                            await client.ads_list_categories(d, page=1, rows=1, q=CONTROL_TERM)
                            cats = []
                        used += 1
                        if cls.request_delay:
                            await asyncio.sleep(SEARCH_DELAY_SECONDS)
                        async with async_session_factory() as db:
                            gap['found'] += await cls._upsert_categories(db, cats)
                            await db.commit()
                        gap['queue'].pop(0)
                        gap['searched'] += 1
                        await cls._set_gap(d, gap)
                return used
    @classmethod
    async def gap_coverage(cls) -> List[Dict[str, Any]]:
        # irreducible cflow, using cdg fallback
        async with async_session_factory() as db:
            rows = (await db.execute(select(AdsCollectorState).where(AdsCollectorState.key.like(STATE_GAP + '%')).order_by(AdsCollectorState.key.desc()))).scalars()
            out = []
            for r in rows:
                gap = json.loads(r.value)
                listed = int(gap.get('listed') or 0)
                held = listed - int(gap.get('missing') or 0)
                out.append({'date': r.key[len(STATE_GAP):], 'listed': listed, 'held': held, 'percent': round(100 * held / listed, 1) if listed else None, 'words_left': len(gap.get('queue') or []), 'found': int(gap.get('found') or 0), 'final': bool(gap.get('rescanned'))})
            return out
    @classmethod
    async def _date_state(cls, kinds=('final',)):
        # irreducible cflow, using cdg fallback
        async with async_session_factory() as db:
            res = await db.execute(select(AdsCollectRun.ad_date, AdsCollectRun.status, func.count()).where(AdsCollectRun.kind.in_(kinds)).group_by(AdsCollectRun.ad_date, AdsCollectRun.status))
            done = {}
            attempts = {}
            for d, status, n in res.all():
                if status == 'ok':
                    done[d] = True
                else:
                    if status in ['partial', 'error']:
                        attempts[d] = attempts.get(d, 0) + n
            return (done, attempts)
    @classmethod
    async def _saved_dates(cls, now: Optional[datetime]=None) -> List[date]:
        done, _ = await cls._date_state()
        return [d for d in window_dates(now) if done.get(d)]
    @classmethod
    async def coverage(cls, now: Optional[datetime]=None) -> Dict[str, Any]:
        # ***<module>.AdsStatsCollector.coverage: Failure: Different control flow
        done, attempts = await cls._date_state(('final', 'shared'))
        today = msk_now(now).date()
        window = window_dates(now)
        missing_dates = [d for d in window if not done.get(d)]
        errors = {}
        if missing_dates:
            async with async_session_factory() as db:
                rows = await db.execute(select(AdsCollectRun.ad_date, AdsCollectRun.error).where(AdsCollectRun.ad_date.in_(missing_dates), AdsCollectRun.error.is_not(None)).order_by(AdsCollectRun.id))
                for d, err in rows.all():
                    errors[d] = err
        missing = [{'date': d.isoformat(), 'attempts': attempts.get(d, 0), 'gave_up': attempts.get(d, 0) >= MAX_ATTEMPTS_PER_DATE, 'expires_on': (d + timedelta(days=KEPT_DAYS)).isoformat(), 'days_left': (d + timedelta(days=KEPT_DAYS) - today).days, 'last_error': errors.get(d)} for d in missing_dates]
        last_ok = max(done) if done else None
        return {'last_ok_date': last_ok.isoformat() if last_ok else None, 'lag_days': max((window[(-1)] - last_ok).days, 0) if window else None, 'missing': missing}
    @classmethod
    async def check_missing(cls, now: Optional[datetime]=None, force: bool=False) -> Optional[str]:
        t = time.time()
        if not force and t < cls._next_missing_check:
            return
        else:
            cls._next_missing_check = t + MISSING_CHECK_SECONDS
            if not force:
                if not await ggsel_connected():
                    return
            today = msk_now(now).date()
            cov = await cls.coverage(now)
            overdue = [m for m in cov['missing'] if (today - date.fromisoformat(m['date'])).days >= 2 or m['gave_up']]
            raw = await cls._get_state(STATE_MISSING_ALERT)
            sent = json.loads(raw) if raw else None
            from app.services.telegram_notifier import TelegramNotifier
            if not overdue:
                if sent:
                    await TelegramNotifier.send_message(tr('✅ Реклама GGsel: пропущенные дни ставок собраны.'))
                    await cls._set_state(STATE_MISSING_ALERT, None)
                    return 'recovered'
                else:
                    return None
            else:
                dates = [m['date'] for m in overdue]
                known = set((sent or {}).get('dates', []))
                if sent and set(dates) <= known and (t - float(sent.get('at', 0)) < MISSING_REPEAT_SECONDS):
                    return
                else:
                    shown = ', '.join((date.fromisoformat(d).strftime('%d.%m') for d in dates))
                    oldest = overdue[0]
                    text = tr('⚠️ Реклама GGsel: не собраны ставки за {shown}. GGsel отдаёт день ещё {max} дн. (самый старый — до {value}), потом он пропадёт.', shown=shown, max=max(oldest['days_left'], 0), value=date.fromisoformat(oldest['expires_on']).strftime('%d.%m'))
                    if oldest.get('last_error'):
                        text += tr(' Последняя ошибка: {item}.', item=service_health.mask_secrets(oldest['last_error'])[:200])
                    if oldest.get('last_error') and 'cookie' in oldest['last_error'].lower():
                            text += tr(' Обновите cookie аккаунта GGsel.')
                    ok = await TelegramNotifier.send_message(text)
                    if not ok:
                        cls._next_missing_check = t + 3600
                        return
                    else:
                        await cls._set_state(STATE_MISSING_ALERT, json.dumps({'dates': dates, 'at': t}))
                        return text
    @classmethod
    async def tick(cls, now: Optional[datetime]=None) -> Dict[str, Any]:
        # irreducible cflow, using cdg fallback
        # ***<module>.AdsStatsCollector.tick: Failure: Compilation Error
        from app.connectors.ggsel_client import GGselAdsAuthError, GGselAdsError, GGselAdsForbidden, GGselAdsRateLimited
        from app.services.ads_collect_retry import prune_old
        result = {'final': [], 'topup': [], 'gap_scan': None, 'gap_searches': 0, 'discovered': None}
        t = time.time()
        async with cls._get_lock():
            await cls._load_state()
            ran_final = t >= cls._next_final
            if t < cls._next_final and t < cls._next_discovery:
                service_health.heartbeat(SERVICE_ID)
                return result
                client = await cls.client_factory()
                if client is None:
                    if not await ggsel_connected():
                        cls._next_final = cls._next_discovery = t + AUTH_RETRY_SECONDS
                        return result
                        from app.services import ads_shared_import
                        result['shared'] = await ads_shared_import.take(cls, t, now)
                        return result
                    if ran_final:
                        done, attempts = await cls._date_state()
                        dates = sorted(due_final_dates(done, attempts, now) + await gave_up_dates(done, attempts, now))
                        result['final'] = await run_final_dates(cls, client, dates)
                        if result['final']:
                            await prune_old(now)
                        saved_dates = await cls._saved_dates(now)
                        for run in await cls.run_topups(client, saved_dates):
                            result['topup'].append((run.ad_date.isoformat(), run.status, run.rows))
                        try:
                            scanned = await cls.run_gap_scans(client, saved_dates, now)
                            result['gap_scan'] = scanned.isoformat() if scanned else None
                        except GGselAdsAuthError:
                            raise
                        except GGselAdsError as e:
                            logger.warning(f'[AdsStatsCollector] gap scan put off: {e}')
                        if result['final'] or result['topup']:
                            from app.services import ads_public_export
                            try:
                                await ads_public_export.export()
                            except (OSError, SQLAlchemyError) as e:
                                logger.warning(f'[AdsStatsCollector] public export failed: {e}')
                        cls._next_final = t + final_delay(result['final'], TICK_SECONDS * 10, ERROR_RETRY_SECONDS)
                    if t >= cls._next_discovery:
                        try:
                            used = await cls.run_gap_search(client, await cls._saved_dates(now), DISCOVERY_TERMS_PER_RUN)
                            result['gap_searches'] = used
                            left = DISCOVERY_TERMS_PER_RUN - used
                            result['discovered'] = await cls.run_discovery(client, now, limit=left) if left > 0 else 0
                        except GGselAdsForbidden:
                            await cls._search_blocked(t)
                        else:
                            if cls._search_blocks:
                                await cls._set_state(STATE_SEARCH_BLOCKS, None)
                                await cls._set_state(STATE_SEARCH_UNTIL, None)
                            cls._search_blocks = 0
                            cls._search_note = None
                            cls._next_discovery = t + DISCOVERY_INTERVAL_SECONDS
                        report_tick(cls, result['final'] if ran_final else None, SERVICE_ID)
                        return result
                        except GGselAdsAuthError as e:
                                from app.services.ggsel_session_keeper import GGselSessionKeeper
                                if await GGselSessionKeeper.refresh_now():
                                    cls._next_final = cls._next_discovery = t
                                    return result
                                    await cls._fail(str(e), auth=True)
                                    return result
                            except GGselAdsForbidden as e:
                                    await cls._fail(str(e))
                                    return result
                                except GGselAdsRateLimited as e:
                                        await cls._fail(str(e))
                                        return result
                                    except Exception as e:
                                            await cls._fail(error_text(e)[:300])
                                            return result
    @classmethod
    async def _search_blocked(cls, t: float) -> None:
        delay = SEARCH_BACKOFF_SECONDS[min(cls._search_blocks, len(SEARCH_BACKOFF_SECONDS) - 1)]
        cls._search_blocks += 1
        cls._next_discovery = t + delay
        cls._search_note = cls._block_note(cls._next_discovery)
        cls._last_error = cls._search_note
        try:
            await cls._set_state(STATE_SEARCH_BLOCKS, str(cls._search_blocks))
            await cls._set_state(STATE_SEARCH_UNTIL, str(cls._next_discovery))
        except Exception as e:
            logger.warning(f'[AdsStatsCollector] cannot save the search block: {e}')
        logger.warning(f'[AdsStatsCollector] {cls._search_note} (блок подряд: {cls._search_blocks})')
    @classmethod
    async def _fail(cls, message: str, auth: bool=False) -> None:
        t = time.time()
        delay = AUTH_RETRY_SECONDS if auth else ERROR_RETRY_SECONDS
        cls._next_final = cls._next_discovery = t + delay
        cls._last_error = message
        text = tr('Реклама GGsel: {message}', message=message)
        if auth:
            text += tr('. Обновите cookie аккаунта GGsel, иначе дни старше 10 суток пропадут.')
        service_health.record_error(SERVICE_ID, text)
        logger.warning(f'[AdsStatsCollector] {text}')
        if auth and t - cls._last_notify >= NOTIFY_EVERY_SECONDS:
                cls._last_notify = t
                try:
                    from app.services.telegram_notifier import TelegramNotifier
                    await TelegramNotifier.send_message(f'⚠️ {text}')
                except Exception as e:
                    logger.warning(f'[AdsStatsCollector] Telegram notify failed: {e}')
    @classmethod
    async def status(cls) -> Dict[str, Any]:
        # irreducible cflow, using cdg fallback
        # ***<module>.AdsStatsCollector.status: Failure: Compilation Error
        async with async_session_factory() as db:
            first, last = (await db.execute(select(func.min(AdsBidDay.ad_date), func.max(AdsBidDay.ad_date)))).one()
            days = (await db.execute(select(func.count(func.distinct(AdsBidDay.ad_date))))).scalar() or 0
            runs = (await db.execute(select(AdsCollectRun).order_by(AdsCollectRun.id.desc()).limit(10))).scalars().all()
                    await cls._load_state()
                    cov = await cls.coverage()
                    blocked_until = cls._next_discovery if cls._search_blocks and cls._next_discovery > time.time() else None
                    return {'gaps': {'running': cls.is_running(), 'data_from': first.isoformat() if first else None, 'data_to': last.isoformat() if last else None, 'days': days, 'last_error': cls._last_error, **cov, 'ad_date': await cls.gap_coverage(), 'kind': r.ad_date.isoformat(), 'status': r.kind, 'started_at': r.status, 'finished_at': r.started_at.isoformat() if r.finished_at else None, 'categories_ok': r.categories_ok, 'categories_failed': r.categories_failed, 'rows': r.rows, 'error': r.error}}
    @classmethod
    def is_running(cls) -> bool:
        return cls._task is not None and (not cls._task.done())
    @classmethod
    async def start(cls) -> None:
        if cls.is_running():
            return
        else:
            cls._state_loaded = False
            try:
                n = await cls._mark_interrupted()
                if n:
                    logger.info(f'[AdsStatsCollector] {n} unfinished run(s) of the previous process marked interrupted')
            except Exception as e:
                logger.warning(f'[AdsStatsCollector] cannot mark interrupted runs: {e}')
            cls._started_at = time.time()
            cls._next_final = cls._next_discovery = cls._started_at + FIRST_RUN_DELAY_SECONDS
            cls._next_missing_check = cls._started_at + 600
            cls._task = spawn(cls._loop(), name='ads_stats_collector')
            cls._missing_task = spawn(cls._missing_loop(), name='ads_stats_missing')
            logger.info('[AdsStatsCollector] started')
    @classmethod
    async def stop(cls) -> None:
        for attr in ['_task', '_missing_task']:
            task = getattr(cls, attr)
            if task:
                task.cancel()
                try:
                    await task
                except (asyncio.CancelledError, Exception):
                    pass
                setattr(cls, attr, None)
    @classmethod
    async def _loop(cls) -> None:
        # irreducible cflow, using cdg fallback
        # ***<module>.AdsStatsCollector._loop: Failure: Different control flow
        if False:
            try:
                await cls.tick()
            except asyncio.CancelledError:
                raise
            except Exception as e:
                logger.error(f'[AdsStatsCollector] tick error: {e}', exc_info=True)
                await asyncio.sleep(TICK_SECONDS)
    @classmethod
    async def _missing_loop(cls) -> None:
        # irreducible cflow, using cdg fallback
        # ***<module>.AdsStatsCollector._missing_loop: Failure: Different control flow
        if False:
            try:
                await cls.check_missing()
            except asyncio.CancelledError:
                raise
            except Exception as e:
                logger.warning(f'[AdsStatsCollector] missing-day check failed: {e}')
                await asyncio.sleep(TICK_SECONDS)