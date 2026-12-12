# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/ad_packs.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import json
import re
from datetime import date, datetime, timedelta, timezone
from typing import Any, Dict, Iterable, List, Optional, Sequence
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.i18n import tr, tr_key
from app.models.ads import AdsPackTemplate
from app.models.market import MarketCategory
from app.services.ads_analytics import MIN_BID, period_bounds, r2
from app.services.ads_my_offers import MAX_ITEMS, bid_window
from app.services.ads_opportunities import GroupMatcher, demand_groups
from app.services.catalog_demand_view import latest_rows
from app.services.market_link import build_index
from app.services.market_picks import MIN_CATEGORY_DAYS, _market_demand
from app.services.market_tracker import window_sales
TARGET_PLACE = 3
CHEAP_MARGIN = 0.05
FRESH_DAYS = 14
DEMAND_DAYS = 7
CATEGORY_TOP = 5
DEFAULT_ROWS = 10
TEMPLATE_NAME_MAX = 120
MAX_TEMPLATES = 200
KINDS = {'gifts': tr_key('Гифты'), 'keys': tr_key('Ключи'), 'cards': tr_key('Карты'), 'donat': tr_key('Игровой донат')}
_KIND_BY_LOT_TYPE = {'steam_gifts': 'gifts', 'steam_gift': 'gifts', 'gift': 'gifts', 'gamekeys': 'keys', 'key': 'keys', 'giftcards': 'cards', 'steam_topup': 'cards', 'steam_wallet': 'cards', 'topup_steam': 'cards', 'mobile': 'donat', 'topup': 'donat', 'topups': 'donat', 'donate': 'donat'}
_CARDS = re.compile('(?i)подарочные карты|gift cards?|карты (?:пополнения|оплаты)|steam wallet|предоплаченные карты')
_DONAT = re.compile('(?i)донат|валюта|алмазы|valorant points|монеты|кредиты|боевой пропуск|кристаллы|гемы|\\buc\\b|\\brp\\b|fc points|покупка на ваш аккаунт|purchasing .* to your account|по id|облигации')
_KEYS = re.compile('(?i)^игры >.*> ключи$|> ключи(?: >|$)|> keys(?: >|$)')
_GG_ID = re.compile('GG(\\d+)$')
def offer_kind(lot_type: Optional[str], category_title: str) -> Optional[str]:
    if lot_type and lot_type in _KIND_BY_LOT_TYPE:
        return _KIND_BY_LOT_TYPE[lot_type]
    else:
        if _CARDS.search(category_title or ''):
            return 'cards'
        else:
            if (category_title or '').startswith('Игры >') and _DONAT.search(category_title):
                return 'donat'
            else:
                if _KEYS.search(category_title or ''):
                    return 'keys'
                else:
                    return None
def _lots_by_offer(lots: Iterable[Any]) -> Dict[int, Any]:
    out = {}
    for lot in lots:
        m = _GG_ID.search(str(getattr(lot, 'target_lot_id', '') or ''))
        if m:
            out[int(m.group(1))] = lot
    return out
def _aware(dt: Optional[datetime]) -> Optional[datetime]:
    if dt is None:
        return
    else:
        if dt.tzinfo:
            return dt
        else:
            return dt.replace(tzinfo=timezone.utc)
def price_row(c: Dict[str, Any], place: int) -> Dict[str, Any]:
    place = min(max(int(place), 1), 10)
    daily = float(c['bids'][str(place)])
    sold = c.get('demand')
    margin = c.get('margin_rub')
    return {**c, 'place': place, 'daily_sum': daily, 'sold_per_usd': r2(sold / daily) if sold is not None else None, 'margin_per_usd': round(sold * margin / daily, 1) if sold is not None and margin else None}
def candidates(offers: Sequence[Dict[str, Any]], lots: Iterable[Any], demand_for: Any, now: Optional[datetime]=None) -> List[Dict[str, Any]]:
    # ***<module>.candidates: Failure: Different control flow
    now = now or datetime.now(timezone.utc)
    by_offer = _lots_by_offer(lots)
    best = {}
    for o in offers:
        cat = o.get('category') or {}
        places = o.get('places')
        if o.get('status') != 'active' or not o.get('in_stock') or (not cat.get('id')) or (not places):
            continue
        else:
            lot = by_offer.get(int(o.get('ggsel_id') or 0))
            title = cat.get('full_title') or ''
            rec = places.get('recommended') or {}
            bids = {str(n): max(float(rec.get(str(n)) or MIN_BID), MIN_BID) for n in range(1, 11)}
            for n in range(2, 11):
                bids[str(n)] = min(bids[str(n)], bids[str(n - 1)])
            demand = demand_for(title)
            created = _aware(getattr(lot, 'created_at', None)) if lot is not None else None
            margin = float(lot.projected_margin_rub) if lot is not None and (lot.projected_margin_rub or 0) > 0 else None
            c = {'offer_id': int(o['offer_id']), 'ggsel_id': o.get('ggsel_id'), 'title': o.get('title') or '', 'kind': offer_kind(getattr(lot, 'category_type', None), title), 'category': o.get('sales_count') or 0, 'market_sold_per_day': demand.get('market_sold_per_day') or 0, 'market_covered_days': demand.get('market_covered_days'), 'game': demand.get('game'), 'game_sold': demand.get('game_sold')}
            prev = best.get(c['category']['id'])
            if prev is None or (c['sales_count'], c['offer_id']) > (prev['sales_count'], prev['offer_id']):
                best[c['category']['id']] = c
    out = list(best.values())
    per_day = any((c['market_sold_per_day'] is not None for c in out))
    for c in out:
        c['demand_mode'] = 'per_day' if per_day else 'total'
        c['demand'] = c['market_sold_per_day'] if per_day else c['game_sold']
        c['low_data'] = c['days_with_data'] < MIN_CATEGORY_DAYS or c['demand'] is None
    return out
def _one_per_game(rows: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    seen, out = (set(), [])
    for r in rows:
        key = r.get('game') or f"offer:{r['offer_id']}"
        if key in seen:
            continue
        else:
            seen.add(key)
            out.append(r)
    return out
def _fill(rows: Sequence[Dict[str, Any]], days: int, amount: Optional[float], max_rows: int) -> List[Dict[str, Any]]:
    # ***<module>._fill: Failure: Different bytecode
    out = []
    total = 0.0
    for r in rows:
        cost = r['daily_sum'] * days
        if amount is not None and total + cost > amount + 1e-09:
                continue
        out.append(r)
        total += cost
        if len(out) >= max_rows:
            return out
            break
    else:
        return out
def _by_score(rows: Sequence[Dict[str, Any]], field: str) -> List[Dict[str, Any]]:
    return sorted(rows, key=lambda r: (r['low_data'], -(r[field] if r[field] is not None else (-1.0)), r['daily_sum'], r['offer_id']))
def summarize(rows: Sequence[Dict[str, Any]], days: int) -> Dict[str, Any]:
    # ***<module>.summarize: Failure: Different control flow
    daily = sum((r['daily_sum'] for r in rows))
    sure = [r for r in rows if not r['low_data']]
    per_day = bool(sure) and all((r.get('demand_mode') == 'per_day' for r in sure))
    sold = sum((r.get('demand') or 0.0 for r in sure))
    margin = sum(((r.get('demand') or 0.0) * (r['margin_rub'] or 0.0) for r in sure))
    sure_daily = sum((r['daily_sum'] for r in sure))
    return {'row_count': len(rows), 'reliable_rows': len(sure), 'total': round(daily * days, 2), 'daily_total': round(daily, 2), 'demand_mode': 'per_day' if per_day or not sure else 'total', 'demand': r2(sold) if sure else None, 'sold_per_usd': round(margin) if sure else None, 'margin_rub_per_day': round(sure) if per_day else None, 'low_data': len(sure) * 2 < len(rows)}
def _pack(key: str, title: str, text: str, rows: List[Dict[str, Any]], days: int, **extra: Any) -> Dict[str, Any]:
    return {'key': key, 'title': title, 'description': text, 'days': days, 'rows': rows, **extra, **summarize(rows, days)}
def assemble(cands: Sequence[Dict[str, Any]], days: int, amount: Optional[float]) -> List[Dict[str, Any]]:
    at = [price_row(c, TARGET_PLACE) for c in cands]
    packs = []
    cheap = [r for r in at if r['daily_sum'] <= MIN_BID + CHEAP_MARGIN + 1e-09 and r['demand'] is not None]
    packs.append(_pack('cheap_top', tr('Дешёвый топ'), tr('Места 1–3 почти по минимальной ставке; сверху игры, которые покупают чаще. Одна категория на игру.'), _fill(_one_per_game(_by_score(cheap, 'demand')), days, amount, 20), days))
    sellers = [r for r in at if not r['low_data'] and r['sold_per_usd'] is not None]
    packs.append(_pack('max_sales', tr('Максимум продаж на сумму'), tr('Больше всего продаж категории на каждый доллар ставки; набирается, пока влезает в вашу сумму.'), _fill(_one_per_game(_by_score(sellers, 'sold_per_usd')), days, amount, MAX_ITEMS if amount is not None else DEFAULT_ROWS), days))
    fresh = [r for r in at if r['is_new'] and (not r['has_bids'])]
    packs.append(_pack('fresh', tr('Наши свежие лоты'), tr('Лоты, выложенные за последние {FRESH_DAYS} дней и ещё без ставок.', FRESH_DAYS=FRESH_DAYS), _fill(_by_score(fresh, 'sold_per_usd'), days, amount, 20), days))
    packs.append(_pack('boost_best', tr('Поднять лучшие'), tr('Наши самые продаваемые товары — в топ-3 их категорий.'), _fill(sorted(at, key=lambda r: (-r['sales_count'], r['daily_sum'], r['offer_id'])), days, amount, 10), days))
    for kind, label in KINDS.items():
        pool = [r for r in at if r['kind'] == kind and (r['margin_per_usd'] is not None or r['sold_per_usd'] is not None)]
        pool.sort(key=lambda r: (r['low_data'], -(r['margin_per_usd'] if r['margin_per_usd'] is not None else (-1.0)), -(r['sold_per_usd'] or 0.0), r['daily_sum'], r['offer_id']))
        packs.append(_pack(f'kind_{kind}', tr('{label}: топ-5', label=tr(label)), tr('Пять товаров этого вида с лучшим отношением потенциальной маржи к ставке.'), _fill(_one_per_game(pool), days, amount, CATEGORY_TOP), days, kind=kind))
    return packs
async def _demand_resolver(db: AsyncSession, days: int, today: Optional[date]):
    _, d_to = period_bounds(days, today)
    tracker_cats = (await db.execute(select(MarketCategory.slug, MarketCategory.root, MarketCategory.title).where(MarketCategory.gone_at.is_(None)))).all()
    link = build_index([(a, b, c) for a, b, c in tracker_cats])
    win = await window_sales(db, days, d_to)
    _, demand_rows, _ = await latest_rows(db)
    match_group = GroupMatcher(demand_groups(demand_rows))
    def demand_for(title: str) -> Dict[str, Any]:
        out = _market_demand(link.resolve(title), win, days)
        group = match_group(title)
        out['game'] = group[0] if group else None
        out['game_sold'] = group[1] if group else None
        return out
    return demand_for
def clamp_days(days: int, today: Optional[date]=None) -> int:
    first, last = bid_window(today)
    return max(1, min(int(days), (last - first).days + 1))
async def build_packs(db: AsyncSession, offers: Sequence[Dict[str, Any]], lots: Iterable[Any], days: int=7, amount: Optional[float]=None, today: Optional[date]=None) -> Dict[str, Any]:
    days = clamp_days(days, today)
    cands = candidates(offers, lots, await _demand_resolver(db, DEMAND_DAYS, today))
    first, _ = bid_window(today)
    return {'date_from': first.isoformat(), 'date_to': (first + timedelta(days=days - 1)).isoformat(), 'days': days, 'amount': amount, 'candidates': len(cands), 'packs': assemble(cands, days, amount)}
class PackTemplateError(Exception):
    pass
def _clean_rows(rows: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    # ***<module>._clean_rows: Failure: Different control flow
    out, seen = ([], set())
    for r in rows:
        try:
            oid = int(r['offer_id'])
            daily = round(float(r['daily_sum']), 2)
        except (KeyError, TypeError, ValueError):
            raise PackTemplateError(tr('В строке пака нет товара или ставки'))
        if oid in seen:
            raise PackTemplateError(tr('Товар {oid} выбран дважды', oid=oid))
        else:
            if daily < float(MIN_BID):
                raise PackTemplateError(tr('Минимальная ставка GGsel — $0.40 в сутки'))
            else:
                seen.add(oid)
                out.append({'offer_id': oid, 'daily_sum': daily, 'place': int(r['place']) if r.get('place') else None, 'title': str(r.get('title') or '')[:300], 'category_title': str(r.get('category') or {})[:300]})
    if not out:
        raise PackTemplateError(tr('В шаблоне нет ни одной строки'))
    else:
        if len(out) > MAX_ITEMS:
            raise PackTemplateError(tr('В шаблоне не больше {MAX_ITEMS} строк', MAX_ITEMS=MAX_ITEMS))
        else:
            return out
def _name(name: str) -> str:
    name = (name or '').strip()
    if not name:
        raise PackTemplateError(tr('Дайте шаблону название'))
    else:
        return name[:TEMPLATE_NAME_MAX]
def _brief(t: AdsPackTemplate) -> Dict[str, Any]:
    rows = json.loads(t.rows or '[]')
    return {'id': t.id, 'name': t.name, 'rows': len(rows), 'daily_total': round(sum((r['daily_sum'] for r in rows)), 2), 'created_at': t.created_at.isoformat() if t.created_at else None, 'updated_at': t.updated_at.isoformat() if t.updated_at else None}
async def list_templates(db: AsyncSession) -> List[Dict[str, Any]]:
    rows = (await db.execute(select(AdsPackTemplate).order_by(AdsPackTemplate.id.desc()))).scalars().all()
    return [_brief(t) for t in rows]
async def save_template(db: AsyncSession, name: str, rows: Sequence[Dict[str, Any]], template_id: Optional[int]=None) -> Dict[str, Any]:
    clean, nm = (_clean_rows(rows), _name(name))
    if template_id is None:
        count = len((await db.execute(select(AdsPackTemplate.id))).all())
        if count >= MAX_TEMPLATES:
            raise PackTemplateError(tr('Слишком много шаблонов — удалите ненужные'))
        else:
            t = AdsPackTemplate(name=nm, rows=json.dumps(clean, ensure_ascii=False))
            db.add(t)
    else:
        t = await db.get(AdsPackTemplate, template_id)
        if t is None:
            raise PackTemplateError(tr('Шаблон не найден'))
        else:
            t.name, t.rows = (nm, json.dumps(clean, ensure_ascii=False))
            t.updated_at = datetime.now(timezone.utc)
    await db.commit()
    await db.refresh(t)
    return _brief(t)
async def delete_template(db: AsyncSession, template_id: int) -> None:
    t = await db.get(AdsPackTemplate, template_id)
    if t is None:
        raise PackTemplateError(tr('Шаблон не найден'))
    else:
        await db.delete(t)
        await db.commit()
def hydrate(saved: Sequence[Dict[str, Any]], cands: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    by_offer = {c['offer_id']: c for c in cands}
    out = []
    for s in saved:
        c = by_offer.get(int(s['offer_id']))
        if c is None:
            out.append({'offer_id': int(s['offer_id']), 'title': s.get('title', ''), 'category': {'id': None, 'full_title': s.get('category_title', '')}, 'daily_sum': float(s['daily_sum']), 'place': s.get('place'), 'unavailable': True, 'low_data': True, 'bids': {}})
        else:
            row = price_row(c, s.get('place') or TARGET_PLACE)
            daily = float(s['daily_sum'])
            row['daily_sum'] = daily
            row['sold_per_usd'] = r2(row['demand'] / daily) if row['demand'] is not None else None
            row['margin_per_usd'] = round(row['demand'] * row['margin_rub'] / daily, 1) if row['demand'] is not None and row['margin_rub'] else None
            out.append(row)
    return out
async def open_template(db: AsyncSession, template_id: int, offers: Sequence[Dict[str, Any]], lots: Iterable[Any], today: Optional[date]=None) -> Dict[str, Any]:
    t = await db.get(AdsPackTemplate, template_id)
    if t is None:
        raise PackTemplateError(tr('Шаблон не найден'))
    else:
        cands = candidates(offers, lots, await _demand_resolver(db, DEMAND_DAYS, today))
        rows = hydrate(json.loads(t.rows or '[]'), cands)
        first, _ = bid_window(today)
        days = clamp_days(7, today)
        live = [r for r in rows if not r.get('unavailable')]
        return {'template': _brief(t), 'date_from': first.isoformat(), 'date_to': (first + timedelta(days=days - 1)).isoformat(), 'days': days, 'rows': rows, 'unavailable': len(rows) - len(live), **summarize(live, days)}