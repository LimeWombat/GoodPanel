# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/ads_my_offers.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import asyncio
import json
import logging
import os
import time
from datetime import date, datetime, timedelta, timezone
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from typing import Any, Dict, List, Optional
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from app.core import service_health
from app.core.background import spawn
from app.core.config import settings
from app.core.i18n import tr
from app.models.ads import AdsCategory, AdsPurchase
from app.services import ads_analytics, money_journal
from app.services.ads_stats_collector import default_client_factory, msk_now
logger = logging.getLogger(__name__)
CACHE_SECONDS = 300
COLD_WAIT_SECONDS = 20.0
CACHE_FILE_NAME = 'ads_my_offers.json'
CACHE_FILE_VERSION = 1
OFFER_STATUSES = ('active', 'paused,on_review,moderation_failed,black_listed', 'draft')
PAGE_ROWS = 100
MAX_PAGES = 30
MIN_BID = Decimal('0.40')
MAX_DAILY = Decimal('10000')
MAX_ITEMS = 50
DAYS_AHEAD = 9
class AdsPurchaseError(Exception):
    pass
def _money(v: Any) -> Decimal:
    return Decimal(str(v)).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
def _ggsel_id(offer: Dict[str, Any]) -> Optional[int]:
    if offer.get('ggsel_id'):
        return int(offer['ggsel_id'])
    else:
        url = str(offer.get('ggsel_product_url') or '')
        tail = url.rstrip('/').rsplit('/', 1)[(-1)]
        return int(tail) if tail.isdigit() else None
def in_stock(offer: Dict[str, Any]) -> bool:
    if offer.get('unlimited_quantity'):
        return True
    else:
        q = offer.get('quantity')
        if isinstance(q, str):
            return q.strip() == '∞' or (q.strip().isdigit() and int(q) > 0)
        else:
            return bool(q and q > 0)
def bid_window(today: Optional[date]=None) -> tuple[date, date]:
    today = today or msk_now().date()
    return (today + timedelta(days=1), today + timedelta(days=DAYS_AHEAD))
class AdsMyOffers:
    client_factory = staticmethod(default_client_factory)
    request_delay: float = 0.3
    _cache: Optional[tuple[float, Dict[str, Any]]] = None
    _lock: Optional[asyncio.Lock] = None
    _warm_task: Optional[asyncio.Task] = None
    _last_error: Optional[Exception] = None
    _restored = False
    @staticmethod
    def cache_path() -> Path:
        return Path(settings.DATA_DIR) / CACHE_FILE_NAME
    @classmethod
    def _save(cls, data: Dict[str, Any]) -> None:
        path = cls.cache_path()
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp = path.with_suffix('.tmp')
            tmp.write_text(json.dumps({'version': CACHE_FILE_VERSION, 'data': data}, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
            os.replace(tmp, path)
        except Exception as e:
            logger.warning('Ads my offers: disk copy not saved: %s', e)
            return
    @classmethod
    def _restore(cls) -> None:
        # irreducible cflow, using cdg fallback
        # ***<module>.AdsMyOffers._restore: Failure: Compilation Error
        if cls._restored or cls._cache is not None:
            return None
        else:
            cls._restored = True
            path = cls.cache_path()
        raw = json.loads(path.read_text(encoding='utf-8'))
        data = raw['data']
        if raw.get('version') != CACHE_FILE_VERSION or not isinstance(data.get('items'), list):
            return
                loaded_at = float(data['loaded_at'])
                    first, last = bid_window()
                    data['bid_window'] = {'from': first.isoformat(), 'to': last.isoformat()}
                    cls._cache = (loaded_at, data)
                    except FileNotFoundError:
                            return
                        except Exception as e:
                                logger.warning('Ads my offers: disk copy unreadable, loading from GGsel: %s', e)
                                    return
                                    pass
                            pass
    @classmethod
    def invalidate(cls) -> None:
        cls._cache = None
        cls._last_error = None
        cls._restored = False
        try:
            cls.cache_path().unlink(missing_ok=True)
        except OSError as e:
            logger.warning('Ads my offers: disk copy not removed: %s', e)
    @classmethod
    def mark_stale(cls) -> None:
        if cls._cache:
            cls._cache = (0.0, cls._cache[1])
    @classmethod
    def cached(cls) -> Optional[Dict[str, Any]]:
        cls._restore()
        return cls._cache[1] if cls._cache else None
    @classmethod
    def _fresh(cls, days: int) -> bool:
        cls._restore()
        hit = cls._cache
        return bool(hit and time.time() - hit[0] < CACHE_SECONDS and (hit[1]['period_days'] == days))
    @classmethod
    def refreshing(cls) -> bool:
        task = cls._warm_task
        if task is None or task.done():
            return False
        else:
            try:
                return task.get_loop() is asyncio.get_running_loop()
            except RuntimeError:
                return False
    @classmethod
    def warm(cls, days: int=30, force: bool=False) -> Optional[asyncio.Task]:
        if cls.refreshing():
            return cls._warm_task
        else:
            if not force and cls._fresh(days):
                return
            else:
                async def _load() -> None:
                    from app.db.session import async_session_factory
                    try:
                        async with async_session_factory() as db:
                            await cls.load(db, days=days, refresh=force)
                        cls._last_error = None
                    except Exception as e:
                        cls._last_error = e
                        logger.info('Ads my offers: background load failed: %s', e)
                cls._warm_task = spawn(_load(), name='ads_my_offers_warm')
                return cls._warm_task
    @classmethod
    async def serve(cls, days: int=30, force: bool=False) -> tuple[Optional[Dict[str, Any]], bool]:
        cls._restore()
        hit = cls._cache
        if hit and hit[1]['period_days'] != days and (not force):
            cls.warm(days=hit[1]['period_days'])
            return (await cls._for_days(hit[1], days), cls.refreshing())
        else:
            task = cls.warm(days=days, force=force)
            hit = cls._cache
            if hit and hit[1]['period_days'] == days:
                return (hit[1], cls.refreshing())
            else:
                if task is not None:
                    await asyncio.wait({task}, timeout=COLD_WAIT_SECONDS)
                hit = cls._cache
                if hit and hit[1]['period_days'] == days:
                    return (hit[1], cls.refreshing())
                else:
                    if not cls.refreshing() and cls._last_error is not None:
                        raise cls._last_error
                    else:
                        return (None, True)
    @classmethod
    async def _for_days(cls, data: Dict[str, Any], days: int) -> Dict[str, Any]:
        from app.db.session import async_session_factory
        cids = {it['category']['id'] for it in data['items'] if it.get('category', {}).get('id')}
        async with async_session_factory() as db:
            tables = await ads_analytics.place_tables(db, cids, days=days)
        items = [{**it, 'places': tables.get(it['category']['id']) if it.get('category', {}).get('id') else None} for it in data['items']]
        return {**data, 'period_days': days, 'items': items}
    @classmethod
    def _get_lock(cls) -> asyncio.Lock:
        if cls._lock is None:
            cls._lock = asyncio.Lock()
        return cls._lock
    @classmethod
    async def _pages(cls, fetch) -> List[Dict[str, Any]]:
        # ***<module>.AdsMyOffers._pages: Failure: Different bytecode
        out = []
        for page in range(1, MAX_PAGES + 1):
            res = await fetch(page)
            data = res.get('data') or []
            out.extend(data)
            if len(data) < PAGE_ROWS:
                return out
            else:
                if cls.request_delay:
                    await asyncio.sleep(cls.request_delay)
        return out
    @classmethod
    async def _v2_trees(cls, client) -> Dict[int, str]:
        # ***<module>.AdsMyOffers._v2_trees: Failure: Different bytecode
        trees = {}
        for page in range(1, MAX_PAGES + 1):
            res = await client.get_offers_page(page=page, limit=PAGE_ROWS)
            for o in res.get('offers') or []:
                tree = ((o.get('category') or {}).get('tree') or '').strip()
                if o.get('id') and tree:
                        trees[int(o['id'])] = tree
            if not (res.get('pagination') or {}).get('has_next_page'):
                return trees
        return trees
    @classmethod
    async def load(cls, db, days: int=30, refresh: bool=False) -> Dict[str, Any]:
        # irreducible cflow, using cdg fallback
        # ***<module>.AdsMyOffers.load: Failure: Different control flow
        async with cls._get_lock():
            cls._restore()
            hit = cls._cache
            if hit and (not refresh) and (time.time() - hit[0] < CACHE_SECONDS) and (hit[1]['period_days'] == days):
                return hit[1]
                client = await cls.client_factory()
                if client is None:
                    raise AdsPurchaseError(tr('Для рекламы GGSel нужен cookie кабинета продавца: Аккаунты → GGSel → настройки аккаунта'))
                else:
                    offers = []
                    for st in OFFER_STATUSES:
                        offers += await cls._pages(lambda p, st=st: client.ads_offers(st, page=p, rows=PAGE_ROWS))
                    trees = await cls._v2_trees(client)
                    own = await cls._pages(lambda p: client.ads_own_bids(page=p, rows=PAGE_ROWS))
                    profile = None
                    try:
                        profile = await client.fetch_user_profile()
                    except Exception:
                        pass
                    cat_title = {}
                    for o in offers:
                        cid, gid = (o.get('category_id'), _ggsel_id(o))
                        if cid and gid in trees:
                                cat_title.setdefault(int(cid), trees[gid])
                    now = datetime.now(timezone.utc)
                    for cid in {int(o['category_id']) for o in offers if o.get('category_id')}:
                        cat = await db.get(AdsCategory, cid)
                        if cat is None:
                            db.add(AdsCategory(id=cid, full_title=cat_title.get(cid, ''), watched=True, first_seen_at=now, last_seen_at=now))
                        else:
                            cat.watched = True
                            if not cat.full_title and cat_title.get(cid):
                                    cat.full_title = cat_title[cid]
                    await db.commit()
                    cats = {c.id: c for c in (await db.execute(select(AdsCategory).where(AdsCategory.id.in_({int(o['category_id']) for o in offers})))).scalars().all()}
                    tables = await ads_analytics.place_tables(db, cats.keys(), days=days)
                    own_by_offer = {int(b['id']): [x for x in b.get('summpays') or [] if float(x.get('sum') or 0) > 0] for b in own}
                    items = []
                    for o in offers:
                        cid = int(o['category_id']) if o.get('category_id') else None
                        cat = cats.get(cid) if cid else None
                        items.append({'offer_id': int(o['id']), 'ggsel_id': _ggsel_id(o), 'title': o.get('title') or '', 'status': o.get('status'), 'in_stock': in_stock(o), 'price': o.get('price'), 'currency': o.get('currency'), 'sales_count': o.get('sales_count'), 'category': {'date': cid, 'sum': float(x['sum'])} if cid else None, 'places': {'date': cid, 'sum': float(x['sum'])} if cid else None, 'own_bids': {'date': cid, 'sum': float(x['sum'])} if cid else None})
                    first, last = bid_window()
                    balance = profile.get('balance') if profile else None
                    data = {'period_days': days, 'bid_window': {'from': first.isoformat(), 'to': last.isoformat()}, 'balance': float(balance) if balance is not None else None, 'items': items, 'loaded_at': time.time()}
                    cls._cache = (time.time(), data)
                    await asyncio.to_thread(cls._save, data)
                    return data
WIRE_COLUMNS = ('offer_id', 'ggsel_id', 'title', 'status', 'in_stock', 'category_id', 'own_bids')
def wire(data: Dict[str, Any]) -> Dict[str, Any]:
    # ***<module>.wire: Failure: Different control flow
    from app.services.ads_analytics import TOP_PLACES
    cats = {}
    rows = []
    for o in data['items']:
        cid = o['category'].get('id')
        if cid is not None and str(cid) not in cats:
                p = o.get('places')
                cats[str(cid)] = {'full_title': o['category'].get('full_title') or '', 'places': [p['days_with_data'], [p['median'].get(str(n)) for n in TOP_PLACES]] if p else None}
        rows.append([o['offer_id'], o['ggsel_id'], o['title'], o['status'], o['in_stock'], cid, [[b['date'], b['sum']] for b in o['own_bids']]])
    return {'period_days': data['period_days'], 'bid_window': data['bid_window'], 'balance': data['balance'], 'loaded_at': data['loaded_at'], 'place_numbers': list(TOP_PLACES), 'categories': cats, 'columns': list(WIRE_COLUMNS), 'rows': rows}
class AdsPurchaseService:
    client_factory = staticmethod(default_client_factory)
    @staticmethod
    def validate(items: List[Dict[str, Any]], date_from: date, date_to: date, today: Optional[date]=None) -> Decimal:
        first, last = bid_window(today)
        if not items:
            raise AdsPurchaseError(tr('Не выбрано ни одного товара'))
        else:
            if len(items) > MAX_ITEMS:
                raise AdsPurchaseError(tr('За раз можно купить рекламу не больше чем для {MAX_ITEMS} товаров', MAX_ITEMS=MAX_ITEMS))
            else:
                if date_from > date_to:
                    raise AdsPurchaseError(tr('Дата начала позже даты окончания'))
                else:
                    if date_from < first or date_to > last:
                        raise AdsPurchaseError(tr('GGsel принимает ставки с {first:%d.%m} по {last:%d.%m}', first=first, last=last))
                    else:
                        seen = set()
                        days = (date_to - date_from).days + 1
                        total = Decimal('0')
                        for it in items:
                            oid = int(it['offer_id'])
                            if oid in seen:
                                raise AdsPurchaseError(tr('Товар {oid} выбран дважды', oid=oid))
                            else:
                                seen.add(oid)
                                daily = Decimal(str(it['daily_sum']))
                                if daily != daily.quantize(Decimal('0.01')):
                                    raise AdsPurchaseError(tr('Ставка — не больше двух знаков после запятой'))
                                else:
                                    if daily < MIN_BID:
                                        raise AdsPurchaseError(tr('Минимальная ставка GGsel — $0.40 в сутки'))
                                    else:
                                        if daily > MAX_DAILY:
                                            raise AdsPurchaseError(tr('Ставка больше ${MAX_DAILY} в сутки — проверьте сумму', MAX_DAILY=MAX_DAILY))
                                        else:
                                            total += daily * days
                        return _money(total)
    @classmethod
    async def preview(cls, db, items: List[Dict[str, Any]], date_from: date, date_to: date) -> Dict[str, Any]:
        total = cls.validate(items, date_from, date_to)
        client = await cls.client_factory()
        if client is None:
            raise AdsPurchaseError(tr('Для рекламы GGSel нужен cookie кабинета продавца: Аккаунты → GGSel → настройки аккаунта'))
        else:
            days = (date_to - date_from).days + 1
            lines = []
            for it in items:
                ours = _money(Decimal(str(it['daily_sum'])) * days)
                ggsel_total = None
                try:
                    calc = await client.ads_bid_cost(int(it['offer_id']), date_from, date_to, float(it['daily_sum']))
                    ggsel_total = float(calc['period_total']) if calc.get('period_total') is not None else None
                except Exception as e:
                    logger.info(f"[AdsPurchase] cost calculation failed for {it['offer_id']}: {service_health.mask_secrets(e)[:200]}")
                lines.append({'offer_id': int(it['offer_id']), 'daily_sum': float(it['daily_sum']), 'days': days, 'total': float(ours), 'ggsel_total': ggsel_total})
            profile = None
            try:
                profile = await client.fetch_user_profile()
            except Exception:
                pass
            balance = profile.get('balance') if profile else None
            return {'days': days, 'total': float(total), 'balance': float(balance) if balance is not None else None, 'lines': lines}
    @classmethod
    async def purchase(cls, db, items: List[Dict[str, Any]], date_from: date, date_to: date, expected_total: float, idempotency_key: str) -> Dict[str, Any]:
        # ***<module>.AdsPurchaseService.purchase: Failure: Compilation Error
        total = cls.validate(items, date_from, date_to)
        if abs(total - _money(expected_total)) > Decimal('0.005'):
            raise AdsPurchaseError(tr('Сумма изменилась: сейчас {total}$, подтверждено {expected_total}$. Проверьте и подтвердите снова', total=total, expected_total=expected_total))
        else:
            key = (idempotency_key or '').strip()
            if not 8 <= len(key) <= 80:
                    client = await cls.client_factory()
                    if client is None:
                        raise AdsPurchaseError(tr('Для рекламы GGSel нужен cookie кабинета продавца: Аккаунты → GGSel → настройки аккаунта'))
                    else:
                        my = await AdsMyOffers.load(db)
                        mine = {o['offer_id']: o for o in my['items']}
                        for it in items:
                            o = mine.get(int(it['offer_id']))
                            if o is None:
                                raise AdsPurchaseError(tr('Товар {offer_id} не найден среди ваших товаров GGsel', offer_id=it['offer_id']))
                            else:
                                if o['status'] != 'active':
                                    raise AdsPurchaseError(tr('Товар «{item}» не активен — реклама не будет показываться', item=o['title'][:60]))
                        pending_items = []
                        for it in items:
                            k = f"{key}:{int(it['offer_id'])}"
                            if (await db.execute(select(AdsPurchase).where(AdsPurchase.idempotency_key == k))).scalars().first() is None:
                                pending_items.append(it)
                        days = (date_to - date_from).days + 1
                        need = _money(sum((Decimal(str(it['daily_sum'])) * days for it in pending_items))) if pending_items else Decimal('0')
                        if need > 0:
                            profile = await client.fetch_user_profile()
                            if not profile or profile.get('balance') is None:
                                raise AdsPurchaseError(tr('Не удалось узнать баланс GGsel — покупка не выполнена'))
                            else:
                                if _money(profile['balance']) < need:
                                    raise AdsPurchaseError(tr('На балансе GGsel {_money}$, нужно {need}$', _money=_money(profile['balance']), need=need))
                        results = []
                        for it in items:
                            oid = int(it['offer_id'])
                            o = mine[oid]
                            daily = _money(it['daily_sum'])
                            row = AdsPurchase(idempotency_key=f'{key}:{oid}', offer_id=oid, ggsel_id=o.get('ggsel_id'), offer_title=o['title'][:500], category_id=o['category']['id'], date_from=date_from, date_to=date_to, daily_sum=daily, total=_money(daily * days), status='pending')
                            db.add(row)
                            try:
                                await db.commit()
                            except IntegrityError:
                                await db.rollback()
                                prev = (await db.execute(select(AdsPurchase).where(AdsPurchase.idempotency_key == f'{key}:{oid}'))).scalars().first()
                                results.append({'offer_id': oid, 'status': prev.status if prev else 'pending', 'repeat': True, 'error': prev.error if prev else None, 'total': float(prev.total) if prev else None})
                            else:
                                try:
                                    await client.ads_buy_bid(oid, date_from, date_to, float(daily))
                                    row.status = 'ok'
                                except Exception as e:
                                    row.status = 'error'
                                    row.error = service_health.mask_secrets(e)[:500]
                                    logger.warning(f'[AdsPurchase] offer {oid}: {row.error}')
                                row.finished_at = datetime.now(timezone.utc)
                                await db.commit()
                                logger.info(f'[AdsPurchase] offer {oid} {date_from}..{date_to} {daily}$/day: {row.status}')
                                results.append({'offer_id': oid, 'status': row.status, 'repeat': False, 'error': row.error, 'total': float(row.total)})
                        AdsMyOffers.mark_stale()
                        paid = sum((r['total'] or 0 for r in results if r['status'] == 'ok' and (not r['repeat'])))
                        fresh = [r for r in results if not r['repeat']]
                        if fresh:
                            names = {int(it['offer_id']): mine[int(it['offer_id'])]['title'] for it in items}
                            await money_journal.record(db, 'ads', tr('Реклама GGSel: {count} товар(ов), {date_from:%d.%m}–{date_to:%d.%m}', count=len(fresh), date_from=date_from, date_to=date_to), amount=round(paid, 2), currency='USD', by=f"{r['status'] == 'ok' for r in fresh], marketplace=f"{r['total']}g{r[' $']}", ref=f"{r[' — не куплено ({value})']}error{r['ошибка']}ошибка{r['value']}ошибка{r['amount']}ошибка{r['currency']}ошибка{r['by']}ошибка{r['marketplace']}ошибка{r['ref']}ошибка{r['lines']}ошибка{r['tr']}ошибка{r['AdsCategory']}ошибка{r['AdsPurchase']}ошибка{r['ads_analytics']}ошибка{r['money_journal']}ошибка{r['default_client_factory']}ошибка{r['msk_now']}ошибка{
                        return {'results': results, 'paid': round(paid, 2)}
            raise AdsPurchaseError(tr('Нет ключа подтверждения покупки — обновите страницу'))
    @staticmethod
    async def history(db, limit: int=100) -> List[Dict[str, Any]]:
        rows = (await db.execute(select(AdsPurchase).order_by(AdsPurchase.id.desc()).limit(limit))).scalars().all()
        return [{'id': r.id, 'offer_id': r.offer_id, 'ggsel_id': r.ggsel_id, 'offer_title': r.offer_title, 'category_id': r.category_id, 'date_from': r.date_from.isoformat(), 'date_to': r.date_to.isoformat(), 'daily_sum': float(r.daily_sum), 'total': float(r.total), 'status': r.status, 'error': r.error, 'created_at': (r.created_at if r.created_at.tzinfo else r.created_at.replace(tzinfo=timezone.utc)).isoformat()} for r in rows]