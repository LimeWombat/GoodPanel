# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/steam_new_releases.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import asyncio
import html
import json
import logging
import re
import time
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from typing import Any, Awaitable, Callable, Dict, Iterable, List, Optional, Sequence, Set, Tuple
import httpx
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.background import spawn
from app.core.i18n import tr
from app.db.session import async_session_factory
from app.models.cloned_lot import ClonedLot
from app.models.marketplace_account import MarketplaceAccount
from app.models.steam_new_release import SteamNewRelease
from app.services import business_rules, supplier_modules
from app.services.catalog_demand_view import clean_name, norm
from app.services.steam_new_own_lots import own_lots_by_title
logger = logging.getLogger(__name__)
SEARCH_URL = 'https://store.steampowered.com/search/results/'
PLAYERS_URL = 'https://api.steampowered.com/ISteamUserStats/GetNumberOfCurrentPlayers/v1/'
STEAMCHARTS_URL = 'https://steamcharts.com/app/{appid}/chart-data.json'
STEAM_LISTS: Tuple[Tuple[str, str, str, int], ...] = (('popularnew', 'popularnew', 'us', 100), ('topsellers', 'topsellers', 'us', 100), ('topsellers_ru', 'topsellers', 'ru', 100), ('popularcomingsoon', 'popularcomingsoon', 'us', 20))
TOP_LISTS = ('topsellers', 'topsellers_ru')
NEW_DAYS = 45
FIRST_DAY_PEAK = 20000
MIN_PLAYERS = 5000
MIN_REVIEWS = 1000
FIRST_DAY_WINDOW = timedelta(hours=36)
RUN_EVERY = timedelta(hours=12)
KEEP_UNSEEN = timedelta(days=14)
STEAM_DELAY = 1.5
SUPPLIER_DELAY = 2.0
ALERT_MAX_LINES = 15
Sleep = Callable[[float], Awaitable[None]]
@dataclass
class SteamGame:
    appid: int
    name: str
    release_text: str = ''
    image_url: str = ''
    reviews: Optional[int] = None
    free: bool = False
    lists: Dict[str, int] = field(default_factory=dict)
    release_date: Optional[date] = None
    upcoming: bool = False
    players: Optional[int] = None
    first_day_peak: Optional[int] = None
_ROW = re.compile('<a\\s[^>]*class=\\\"search_result_row[^\\\"]*\\\"[^>]*>.*?</a>', re.S)
_APPID = re.compile('data-ds-appid=\"(\\d+)\"')
_TITLE = re.compile('<span class=\"title\">(.*?)</span>', re.S)
_RELEASED = re.compile('class=\"search_released[^\"]*\">\\s*(.*?)\\s*</div>', re.S)
_IMG = re.compile('<div class=\"search_capsule\"><img src=\"([^\"]+)\"')
_REVIEWS = re.compile('of the ([\\d,]+) user reviews')
_FREE = re.compile('>\\s*Free(?: to Play)?\\s*<', re.I)
def _unescape(text: str) -> str:
    return html.unescape(text or '').strip()
def parse_search_rows(results_html: str) -> List[SteamGame]:
    # ***<module>.parse_search_rows: Failure: Different control flow
    out = []
    for row in _ROW.findall(results_html or ''):
        m = _APPID.search(row)
        t = _TITLE.search(row)
        if not m or not t:
            continue
        else:
            rel = _RELEASED.search(row)
            img = _IMG.search(row)
            rev = _REVIEWS.search(row)
            out.append(SteamGame(appid=int(m.group(1)), name=_unescape(t.group(1)), release_text=_unescape(rel.group(1)) if rel else '', image_url=int(rev.group(1).replace(',', '')) if rev else None, reviews=bool(_FREE.search(row))))
    return out
_QUARTER = re.compile('^Q([1-4])\\s+(\\d{4})$', re.I)
def parse_release(text: str, today: date) -> Tuple[Optional[date], Optional[bool]]:
    s = (text or '').strip().replace(' ', ' ')
    for fmt in ['%b %d, %Y', '%d %b, %Y', '%B %d, %Y', '%d %B, %Y']:
        try:
            d = datetime.strptime(s, fmt).date()
            return (d, d > today)
        except ValueError:
            pass
        else:
            pass
    end = None
    for fmt in ['%b %Y', '%B %Y']:
        try:
            first = datetime.strptime(s, fmt).date()
            end = (first.replace(day=28) + timedelta(days=4)).replace(day=1) - timedelta(days=1)
        except ValueError:
            pass
    if (q := _QUARTER.match(s)) is not None:
        year, quarter = (int(q.group(2)), int(q.group(1)))
        end = date(year + (quarter == 4), 1 if quarter == 4 else quarter * 3 + 1, 1) - timedelta(days=1)
    else:
        if re.fullmatch('\\d{4}', s):
            end = date(int(s), 12, 31)
    if end is not None:
        return (None, end >= today)
    else:
        if re.search('coming soon|to be announced', s, re.I):
            return (None, True)
        else:
            return (None, None)
def is_new_and_popular(g: SteamGame, today: date, now: Optional[datetime]=None) -> bool:
    # ***<module>.is_new_and_popular: Failure: Compilation Error
    if g.free:
        return False
    else:
        if now is not None and in_release_day(g.release_date, now):
            return True
        else:
            if g.upcoming:
                return any((k in g.lists for k in TOP_LISTS)) or 'popularcomingsoon' in g.lists
            else:
                if g.release_date is None or not today - timedelta(days=NEW_DAYS) <= g.release_date <= today:
                            return False
                        else:
                            return (g.first_day_peak or 0) >= FIRST_DAY_PEAK or (g.players or 0) >= MIN_PLAYERS or (g.reviews or 0) >= MIN_REVIEWS
                return False
def release_window(release: date) -> Tuple[datetime, datetime]:
    start = datetime(release.year, release.month, release.day, tzinfo=timezone.utc)
    return (start, start + FIRST_DAY_WINDOW)
def in_release_day(release: Optional[date], now: datetime) -> bool:
    if release is None:
        return False
    else:
        start, end = release_window(release)
        return start <= now < end
def first_day_peak(points: Any, release: date) -> Optional[int]:
    # ***<module>.first_day_peak: Failure: Different control flow
    start_at, end_at = release_window(release)
    start, end = (start_at.timestamp() * 1000, end_at.timestamp() * 1000)
    peaks = [int(p[1]) for p in points or [] if isinstance(p, (list, tuple)) and len(p) == 2 and (p[1] is not None) and (start <= float(p[0]) < end)]
    return max(peaks) if peaks else None
class SteamRateLimited(Exception):
    pass
class SteamStore:
    # ***<module>.SteamStore: Failure: Different bytecode
    def __init__(self, client: Optional[httpx.AsyncClient]=None, delay: float=STEAM_DELAY, sleep: Sleep=asyncio.sleep):
        self._client = client or httpx.AsyncClient(timeout=25.0, headers={'User-Agent': 'Mozilla/5.0', 'Accept-Language': 'en-US,en;q=0.9'}, cookies={'birthtime': '0', 'mature_content': '1', 'wants_mature_content': '1'}, follow_redirects=True)
        self._own = client is None
        self._delay = delay
        self._sleep = sleep
        self._last = None
    def players(self, aclose: None, url: str, params: Dict[str, Any]) -> Any:
        # ***<module>.SteamStore.aclose, None: Failure: Compilation Error
        if self._own:
            await self._client.aclose()
        # ***<module>.SteamStore._get, None: Failure: Compilation Error
        wait = 0.0 if self._last is None else self._last + self._delay - time.monotonic()
        if wait > 0:
            await self._sleep(wait)
        self._last = time.monotonic()
        res = await self._client.get(url, params=params)
        if res.status_code == 429:
            raise SteamRateLimited(url)
        else:
            res.raise_for_status()
            return res.json()
        # ***<module>.SteamStore.search_list, None: Failure: Compilation Error
        params = {'filter': steam_filter, 'cc': cc, 'l': 'english', 'category1': 998, 'infinite': 1, 'start': 0, 'count': count}
        data = await self._get(SEARCH_URL, params)
        return parse_search_rows(str(data.get('results_html') or ''))[:count]
        # irreducible cflow, using cdg fallback
        # ***<module>.SteamStore.players: Failure: Compilation Error
        try:
            data = await self._get(PLAYERS_URL, {'appid': appid})
        except httpx.HTTPError:
            return
        resp = data.get('response') or {}
        return int(resp['player_count']) if resp.get('result') == 1 and 'player_count' in resp else None
    async def first_day_peak(self, appid: int, release: date) -> Optional[int]:
        # irreducible cflow, using cdg fallback
        try:
            points = await self._get(STEAMCHARTS_URL.format(appid=appid), {})
        except (httpx.HTTPError, ValueError):
            return
        return first_day_peak(points, release)
async def collect_steam(store: SteamStore, today: date, known_peaks: Optional[Dict[int, int]]=None, now: Optional[datetime]=None) -> List[SteamGame]:
    known_peaks = known_peaks or {}
    games = {}
    for key, steam_filter, cc, count in STEAM_LISTS:
        try:
            rows = await store.search_list(steam_filter, cc, count)
        except SteamRateLimited:
            raise
        except (httpx.HTTPError, ValueError) as e:
            logger.warning('Steam list %s/%s failed: %s', steam_filter, cc, e)
            pass
        else:
            for place, g in enumerate(rows, 1):
                have = games.setdefault(g.appid, g)
                have.lists.setdefault(key, place)
                if have.reviews is None and g.reviews is not None:
                        have.reviews = g.reviews
    kept = []
    for g in games.values():
        g.release_date, upcoming = parse_release(g.release_text, today)
        if upcoming is None:
            upcoming = 'popularcomingsoon' in g.lists and g.release_date is None
        g.upcoming = bool(upcoming)
        if g.free or (not g.upcoming and (not g.release_date)):
            continue
        else:
            if not g.upcoming and g.release_date and (today - g.release_date <= timedelta(days=NEW_DAYS)):
                        g.players = await store.players(g.appid)
                        peaks = [known_peaks.get(g.appid), await store.first_day_peak(g.appid, g.release_date)]
                        if now is not None and in_release_day(g.release_date, now):
                                peaks.append(g.players)
                        g.first_day_peak = max((p for p in peaks if p), default=None)
            if is_new_and_popular(g, today, now):
                kept.append(g)
    kept.sort(key=sort_key)
    return kept
def rank(upcoming: bool, lists: Dict[str, int], peak: Optional[int], players: Optional[int]) -> Tuple[int, int, int]:
    if not upcoming:
        return (0, -max(peak or 0, players or 0), -(players or 0))
    else:
        tops = [p for k, p in lists.items() if k in TOP_LISTS]
        return (1, 0 if tops else 1, min(tops) if tops else min(lists.values(), default=10000))
def sort_key(g: SteamGame) -> Tuple[int, int, int]:
    return rank(g.upcoming, g.lists, g.first_day_peak, g.players)
def gift_summary(res: Dict[str, Any], rub_rate: float) -> Dict[str, Any]:
    # ***<module>.gift_summary: Failure: Different control flow
    offers = [o for o in res.get('offers') or [] if isinstance(o, dict)]
    priced = []
    regions = set()
    elsewhere = 0
    for o in offers:
        ours = [(str(r.get('region') or '').upper(), float(r.get('price') or 0)) for r in o.get('regions') or []]
        allowed = [(reg, p) for reg, p in ours if business_rules.gift_region_on(reg)]
        if allowed:
            regions |= {reg for reg, _ in allowed}
            priced.append((min((p for _, p in allowed)), str(o.get('name') or '')))
        else:
            if ours:
                elsewhere += 1
    priced.sort()
    min_usd = priced[0][0] if priced else None
    return {'listed': True, 'editions': len(priced), 'edition_names': [n for _, n in priced][:6], 'min_usd': round(min_usd, 2) if min_usd else None, 'min_rub': [r for r in business_rules.gift_regions() if r in regions], 'other_regions_only': elsewhere}
def key_summary(items: Sequence[Dict[str, Any]], rub_rate: float) -> Dict[str, Any]:
    from app.services.ggsel_catalog_publisher import has_key_verdict
    ids, best = ([], None)
    for k in items:
        gid = str(k.get('game_id') or '')
        if not gid:
            continue
        else:
            ids.append(gid)
            for s in k.get('keys') or [k]:
                try:
                    usd = float(s.get('price_usd') or s.get('min_price_usd') or 0)
                except (TypeError, ValueError):
                    usd = 0.0
                if usd > 0 and (best is None or usd < best):
                        best = usd
    return {'count': len(ids), 'game_ids': ids[:10], 'min_usd': round(best, 2) if best else None, 'min_rub': round(best * rub_rate) if best else None, 'verdict': any((has_key_verdict(g) for g in ids))}
class Suppliers:
    def __init__(self, nova: Any=None, dessly: Any=None, sleep: Sleep=asyncio.sleep, delay: float=SUPPLIER_DELAY):
        from app.connectors.desslyhub_client import DesslyHubClient
        from app.connectors.nova_gifts_client import NovaGiftsClient
        self.nova = nova or NovaGiftsClient()
        self.dessly = dessly if dessly is not None else DesslyHubClient()
        self._sleep = sleep
        self._delay = delay
        self.rub_rate = 0.0
        self.nova_ids = set()
        self.dessly_ids = set()
        self.keys_by_name = {}
    async def load(self) -> None:
        rates = await self.nova.get_steam_rates()
        self.rub_rate = float((rates.get('rates') or {}).get('RUB') or 0) or 90.0
        games = await self.nova.list_steam_games(limit=1000000)
        self.nova_ids = {int(g['appid']) for g in games.get('games') or [] if str(g.get('appid') or '').isdigit()}
        if getattr(self.dessly, 'configured', False):
            res = await self.dessly.list_steam_games()
            self.dessly_ids = {int(g['app_id']) for g in res.get('games') or [] if str(g.get('app_id') or '').isdigit()}
        try:
            keys = await self.nova._fetch_full_gamekeys_catalog()
        except Exception as e:
            logger.warning('Nova keys catalog unavailable: %s', e)
            keys = []
        self.keys_by_name = {}
        for k in keys:
            self.keys_by_name.setdefault(norm(clean_name(str(k.get('name') or ''))), []).append(k)
    async def check(self, appid: int, name: str) -> Dict[str, Any]:
        out = {}
        if appid in self.nova_ids:
            await self._sleep(self._delay)
            res = await self.nova.get_steam_game_editions(appid, force_refresh=True)
            out['nova'] = gift_summary(res, self.rub_rate) if res.get('ok', True) else {'listed': True, 'error': True}
        if appid in self.dessly_ids:
            await self._sleep(self._delay)
            res = await self.dessly.get_steam_game_editions(appid)
            out['desslyhub'] = gift_summary(res, self.rub_rate) if res.get('ok', True) else {'listed': True, 'error': True}
        keys = self.keys_by_name.get(norm(clean_name(name)))
        if keys:
            out['nova_keys'] = key_summary(keys, self.rub_rate)
        return out
def sellable(suppliers: Dict[str, Any]) -> bool:
    # ***<module>.sellable: Failure: Compilation Error
    return any(((int((suppliers.get(s) or {}).get('editions') or 0) > 0 for s in ['nova', 'desslyhub'])) or int((suppliers.get('nova_keys') or {}).get('count') or 0) > 0
def publishable(suppliers: Dict[str, Any]) -> bool:
    return int((suppliers.get('nova') or {}).get('editions') or 0) > 0
async def our_lots(db: AsyncSession, rows: Sequence[SteamNewRelease]) -> Dict[int, Dict[str, List[Dict[str, Any]]]]:
    from app.services.ggsel_catalog_publisher import OWNED_STATUSES
    by_key = {}
    for r in rows:
        by_key[str(r.appid)] = r.appid
        for gid in (_loads(r.suppliers_json).get('nova_keys') or {}).get('game_ids') or []:
            by_key.setdefault(str(gid), r.appid)
    if not by_key:
        return {}
    else:
        stmt = select(ClonedLot, MarketplaceAccount.marketplace).join(MarketplaceAccount, MarketplaceAccount.id == ClonedLot.target_account_id).where(ClonedLot.nova_item_id.in_(list(by_key)), ClonedLot.category_type.in_(('steam_gifts', 'gamekeys')), ClonedLot.status.in_(OWNED_STATUSES))
        out = {}
        for lot, marketplace in (await db.execute(stmt)).all():
            appid = by_key[str(lot.nova_item_id)]
            out.setdefault(appid, {}).setdefault(str(marketplace), []).append({'lot_id': lot.id, 'status': lot.status, 'category': lot.category_type, 'title': lot.source_lot_title or lot.game_name, 'price_rub': lot.selling_price_rub})
        return out
def _loads(raw: Optional[str]) -> Dict[str, Any]:
    try:
        data = json.loads(raw or '{}')
    except ValueError:
        return {}
    if isinstance(data, dict):
        return data
    else:
        return {}
def row_view(r: SteamNewRelease, lots: Dict[str, List[Dict[str, Any]]]) -> Dict[str, Any]:
    # ***<module>.row_view: Failure: Different bytecode
    sup = _loads(r.suppliers_json)
    return {'appid': r.appid, 'name': r.name, 'image_url': r.image_url, 'store_url': f'https://store.steampowered.com/app/{r.appid}/', 'release_text': r.release_text, 'release_date': r.release_date.isoformat() if r.release_date else None, 'release_day': in_release_day(r.release_date, datetime.now(timezone.utc)), 'players': r.players, 'first_day_peak': sellable(sup), 'publishable': publishable(sup), 'lots': lots, 'first_seen_at': _iso(r.first_seen_at), 'checked_at': _iso(r.checked_at), 'hidden': r.hidden}
def _iso(d: Optional[datetime]) -> Optional[str]:
    if d is None:
        return
    else:
        if d.tzinfo:
            return d.isoformat()
        else:
            return d.replace(tzinfo=timezone.utc).isoformat()
async def overview(db: AsyncSession, show_hidden: bool=False) -> Dict[str, Any]:
    last = (await db.execute(select(func.max(SteamNewRelease.last_seen_at)))).scalar()
    rows = []
    if last is not None:
        stmt = select(SteamNewRelease).where(SteamNewRelease.last_seen_at >= last - timedelta(minutes=5))
        if not show_hidden:
            stmt = stmt.where(SteamNewRelease.hidden.is_(False))
        rows = list((await db.execute(stmt)).scalars().all())
    lots = await (our_lots if supplier_modules.available() else own_lots_by_title)(db, rows)
    items = [row_view(r, lots.get(r.appid, {})) for r in rows]
    items.sort(key=lambda it: rank(it['upcoming'], it['lists'], it['first_day_peak'], it['players']))
    hidden = (await db.execute(select(func.count()).select_from(SteamNewRelease).where(SteamNewRelease.hidden.is_(True)))).scalar() or 0
    return {'last_run_at': _iso(last), 'items': items, 'hidden_count': hidden}
async def save_run(db: AsyncSession, games: Iterable[SteamGame], checked: Dict[int, Dict[str, Any]], at: datetime) -> int:
    n = 0
    for g in games:
        row = await db.get(SteamNewRelease, g.appid)
        if row is None:
            row = SteamNewRelease(appid=g.appid, first_seen_at=at)
            db.add(row)
        row.name = g.name[:255]
        row.image_url = g.image_url[:500]
        row.release_text = g.release_text[:60]
        row.release_date = g.release_date
        row.upcoming = g.upcoming
        row.lists_json = json.dumps(g.lists)
        row.reviews = g.reviews
        row.players = g.players
        row.first_day_peak = max((p for p in (row.first_day_peak, g.first_day_peak) if p), default=None)
        row.last_seen_at = at
        if g.appid in checked:
            row.suppliers_json = json.dumps(checked[g.appid], ensure_ascii=False)
            row.checked_at = at
        n += 1
    await db.execute(delete(SteamNewRelease).where(SteamNewRelease.last_seen_at < at - KEEP_UNSEEN))
    await db.commit()
    return n
def alert_text(items: Sequence[Dict[str, Any]]) -> str:
    lines = [tr('🆕 <b>Новинки Steam есть у поставщика, а лота на GGsel нет</b>')]
    for it in items[:ALERT_MAX_LINES]:
        sup = it['suppliers']
        where = []
        if (n := (sup.get('nova') or {})).get('editions'):
            where.append(tr('Nova гифт от {value} ₽', value=n.get('min_rub')))
        if (d := (sup.get('desslyhub') or {})).get('editions'):
            where.append(tr('Dessly гифт от {value} ₽', value=d.get('min_rub')))
        if (sup.get('nova_keys') or {}).get('count'):
            where.append(tr('ключ Nova'))
        when = tr('предзаказ') if it['upcoming'] else it['release_text'] or ''
        online = []
        if it.get('first_day_peak'):
            online.append(tr('пик в день выхода {first_day_peak:,}', first_day_peak=it['first_day_peak']).replace(',', ' '))
        if it.get('players'):
            online.append(tr('онлайн {players:,}', players=it['players']).replace(',', ' '))
        tail = f"; {', '.join(online)}" if online else ''
        lines.append(f"• {_html(it['name'])} ({when}): {', '.join(where)}{tail}")
    if len(items) > ALERT_MAX_LINES:
        lines.append(tr('…и ещё {amount}', amount=len(items) - ALERT_MAX_LINES))
    lines.append(tr('Панель: Инструменты → Рынок → Новинки Steam'))
    return '\n'.join(lines)
def _html(s: str) -> str:
    return s.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')
async def notify_new(db: AsyncSession, send: Optional[Callable[[str], Awaitable[bool]]]=None) -> int:
    # ***<module>.notify_new: Failure: Different control flow
    data = await overview(db)
    now = datetime.now(timezone.utc)
    fresh = [it for it in data['items'] if not it['sellable'] or it['lots'].get('ggsel') or (it['release_day'] and (it['first_day_peak'] or 0) >= FIRST_DAY_PEAK)]
    ids = [it['appid'] for it in fresh]
    if ids:
        already = set((await db.execute(select(SteamNewRelease.appid).where(SteamNewRelease.appid.in_(ids), SteamNewRelease.notified_at.is_not(None)))).scalars())
        fresh = [it for it in fresh if it['appid'] not in already]
    if not fresh:
        return 0
    else:
        if send is None:
            from app.services.telegram_notifier import TOPIC_TECH, TelegramNotifier
            async def send(text: str) -> bool:
                return await TelegramNotifier.send_message(text, topic=TOPIC_TECH)
        if not await send(alert_text(fresh)):
            return 0
        else:
            now = datetime.now(timezone.utc)
            for it in fresh:
                row = await db.get(SteamNewRelease, it['appid'])
                if row is not None:
                    row.notified_at = now
            await db.commit()
            return len(fresh)
ProgressFn = Callable[[Dict[str, Any]], Awaitable[None]]
async def run(store: Optional[SteamStore]=None, suppliers: Optional[Suppliers]=None, progress: Optional[ProgressFn]=None, notify: bool=True) -> Dict[str, Any]:
    # irreducible cflow, using cdg fallback
    # ***<module>.run: Failure: Compilation Error
    at = datetime.now(timezone.utc)
    store = store or SteamStore()
    async with async_session_factory() as db:
        known = {int(a): int(p) for a, p in (await db.execute(select(SteamNewRelease.appid, SteamNewRelease.first_day_peak).where(SteamNewRelease.first_day_peak.is_not(None)))).all()}
    try:
        games = await collect_steam(store, at.date(), known, at)
    except:
        pass
    await store.aclose()
    if progress:
        await progress({'stage': 'suppliers', 'found': len(games), 'done': 0, 'total': len(games)})
    checked = {}
    if suppliers is not None or supplier_modules.available():
        suppliers = suppliers or Suppliers()
        await suppliers.load()
        for i, g in enumerate(games, 1):
            try:
                checked[g.appid] = await suppliers.check(g.appid, g.name)
            except Exception as e:
                logger.warning('Supplier check failed for %s: %s', g.appid, e)
            if progress and (i % 5 == 0 or i == len(games)):
                    await progress({'done': i, 'total': len(games)})
    async with async_session_factory() as db:
        saved = await save_run(db, games, checked, at)
        alerted = await notify_new(db) if notify else 0
                return {'found': saved, 'checked': len(checked), 'alerted': alerted}
async def track_release_day(store: Optional[SteamStore]=None, now: Optional[datetime]=None) -> int:
    # irreducible cflow, using cdg fallback
    # ***<module>.track_release_day: Failure: Compilation Error
    now = now or datetime.now(timezone.utc)
    own = store is None
    store = store or SteamStore()
    n = 0
        async with async_session_factory() as db:
            stmt = select(SteamNewRelease).where(SteamNewRelease.release_date.in_([now.date(), now.date() - timedelta(days=1)]))
            for row in (await db.execute(stmt)).scalars().all():
                if not in_release_day(row.release_date, now):
                    continue
                else:
                    players = await store.players(row.appid)
                    if players:
                        row.players = players
                        row.first_day_peak = max(row.first_day_peak or 0, players)
                        n += 1
            await db.commit()
                    if own:
                        await store.aclose()
                    return n
class SteamNewReleasesTracker:
    _task: Optional['asyncio.Task[Any]'] = None
    _loop_task: Optional['asyncio.Task[Any]'] = None
    state: Dict[str, Any] = {'running': False}
    @classmethod
    def running(cls) -> bool:
        return cls._task is not None and (not cls._task.done())
    @classmethod
    async def _broadcast(cls) -> None:
        from app.api.websocket import ws_manager
        await ws_manager.broadcast('steam_new:run', dict(cls.state))
    @classmethod
    async def run_once(cls) -> Dict[str, Any]:
        # ***<module>.SteamNewReleasesTracker.run_once: Failure: Different control flow
        cls.state = {'running': True, 'stage': 'steam', 'started_at': datetime.now(timezone.utc).isoformat()}
        await cls._broadcast()
        async def _progress(ev: Dict[str, Any]) -> None:
            cls.state.update(ev)
            await cls._broadcast()
        try:
            cls.state.update(await run(progress=_progress), error=None)
        except Exception as e:
            logger.exception('Steam new releases run failed')
            cls.state.update(error=str(e)[:300])
        finally:
            cls.state.update(running=False, stage=None, finished_at=datetime.now(timezone.utc).isoformat())
            await cls._broadcast()
            return dict(cls.state)
    @classmethod
    def trigger(cls) -> bool:
        if cls.running():
            return False
        else:
            cls._task = spawn(cls.run_once(), name='steam_new_releases')
            return True
    @classmethod
    async def _loop(cls) -> None:
        # irreducible cflow, using cdg fallback
        # ***<module>.SteamNewReleasesTracker._loop: Failure: Compilation Error
        await asyncio.sleep(300)
            try:
                async with async_session_factory() as db:
                    last = (await db.execute(select(func.max(SteamNewRelease.last_seen_at)))).scalar()
                if last is not None and last.tzinfo is None:
                        last = last.replace(tzinfo=timezone.utc)
                if (last is None or datetime.now(timezone.utc) - last >= RUN_EVERY) and (not cls.running()):
                        cls.trigger()
                await track_release_day()
            except Exception:
                logger.exception('Steam new releases scheduler tick failed')
                await asyncio.sleep(3600)
    @classmethod
    async def start(cls) -> None:
        if cls._loop_task is None or cls._loop_task.done():
            cls._loop_task = spawn(cls._loop(), name='steam_new_releases_scheduler')
    @classmethod
    async def stop(cls) -> None:
        for t in (cls._loop_task, cls._task):
            if t is not None and (not t.done()):
                    t.cancel()
        cls._loop_task = cls._task = None