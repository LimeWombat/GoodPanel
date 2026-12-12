# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/catalog_demand_view.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import re
from datetime import datetime
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession
from app.constants import calculate_ggsel_selling_price
from app.core.i18n import tr, tr_key
from app.models.catalog_demand import CatalogDemand
from app.models.cloned_lot import ClonedLot
CATEGORIES = ('giftcards', 'mobile', 'gamekeys', 'steam_gifts')
REASONS_RU = {'twin': tr_key('близнец уже выложенного'), 'no_stock': tr_key('нет в наличии у Nova'), 'region_rules': tr_key('не проходит правила регионов'), 'cold_region': tr_key('регион не выбран в настройках'), 'no_packages': tr_key('нет пакетов Nova'), 'not_in_top': tr_key('не был в топе'), 'paused': tr_key('есть у нас, снят с продажи вручную'), 'held': tr_key('категория снята с этой площадки'), 'no_verdict': tr_key('нет вердикта РФ/РБ: проверьте конкурентов на GGSel'), 'no_platform': tr_key('ключ LootBar: платформа неизвестна, уточните у LootBar')}
def clean_name(name: str) -> str:
    return re.sub('\\[.*?\\]|\\(.*?\\)', '', name or '').strip() or name or ''
def norm(text: str) -> str:
    text = (text or '').lower().replace('ё', 'е')
    return re.sub('[^\\w]+', ' ', text).strip()
def region_of(nova_id: str) -> str:
    nid = (nova_id or '').lower()
    return nid.rsplit('_', 1)[(-1)].upper() if '_' in nid else ''.upper()
def twin_key(category: str, name: str, nova_id: str) -> Optional[tuple]:
    reg = region_of(nova_id)
    reg = 'GLOBAL' if reg in ['ROW', 'WW', 'WORLDWIDE', ''] else reg
    if category == 'gamekeys':
        return ('gamekeys', norm(clean_name(name)), reg)
    else:
        if category == 'steam_gifts':
            return ('steam_gifts', norm(clean_name(name)))
        else:
            if category == 'mobile':
                return ('mobile', norm(clean_name(name)), reg if reg != 'LOGIN' else 'GLOBAL', '_login' in nova_id.lower())
def reason_for(row: Any, twins: set) -> str:
    if twin_key(row.category, row.name, row.nova_id) in twins:
        return 'twin'
    else:
        if getattr(row, 'blocked', ''):
            return str(row.blocked)
        else:
            if not row.in_stock:
                return 'no_stock'
            else:
                if not row.region_ok:
                    return 'cold_region' if row.category == 'giftcards' else 'region_rules'
                else:
                    if row.category == 'gamekeys' and (not row.wholesale_rub):
                        return 'no_packages'
                    else:
                        return 'not_in_top'
def _cat_of_lot(lot: ClonedLot) -> str:
    return str(lot.category_type or '')
def build_coverage(rows: Sequence[Any], lots: Sequence[ClonedLot], prev_sold: Optional[Dict[Tuple[str, str], Optional[int]]]=None, elsewhere: Optional[Dict[Tuple[str, str], List[str]]]=None, can_publish: bool=True, held_categories: Sequence[str]=(), key_verdict: Optional[Callable[[str], bool]]=None) -> Dict[str, Any]:
    # ***<module>.build_coverage: Failure: Different bytecode
    prev_sold = prev_sold or {}
    elsewhere = elsewhere or {}
    published = {}
    paused = {}
    twins = set()
    for lot in lots:
        cat = _cat_of_lot(lot)
        (paused if lot.status == 'paused' else published).setdefault(cat, set()).add(str(lot.nova_item_id or ''))
        tk = twin_key(cat, lot.game_name or '', str(lot.nova_item_id or ''))
        if tk:
            twins.add(tk)
    groups = {}
    missing = []
    for r in rows:
        is_pub = r.nova_id in published.get(r.category, set())
        g = groups.setdefault((r.category, norm(r.group_name)), {'category': r.category, 'group': r.group_name, 'sold': r.sold, 'ids': 0, 'published': 0, 'missing': []})
        g['ids'] += 1
        if is_pub:
            g['published'] += 1
            continue
        else:
            if r.nova_id in paused.get(r.category, set()):
                reason = 'paused'
            else:
                if r.category in held_categories:
                    reason = 'held'
                else:
                    reason = reason_for(r, twins)
                    if reason == 'not_in_top' and r.category == 'gamekeys' and key_verdict and (not key_verdict(r.nova_id)):
                                    reason = 'no_verdict'
            reason_ru = tr(REASONS_RU[reason]) if can_publish or reason != 'not_in_top' else tr('не выложен')
            our_price = calculate_ggsel_selling_price(r.wholesale_rub) if r.wholesale_rub else None
            item = {'category': r.category, 'supplier': getattr(r, 'supplier', None) or 'nova', 'nova_id': r.nova_id, 'name': r.name, 'group': r.group_name, 'region': r.region, 'in_stock': r.in_stock, 'region_ok': r.region_ok, 'wholesale_rub': r.wholesale_rub, 'our_price_rub': our_price, 'margin_rub': round(our_price - r.wholesale_rub, 2) if our_price and r.wholesale_rub else None, 'reason_ru': reason_ru, 'publishable': can_publish and (reason == 'not_in_top'), 'elsewhere': elsewhere.get((r.category, r.nova_id), [])}
            missing.append(item)
            if reason not in ['twin', 'paused']:
                g['missing'].append({'nova_id': r.nova_id, 'region': r.region, 'reason_ru': reason_ru})
    summary = []
    for cat in CATEGORIES:
        cg = [g for g in groups.values() if g['category'] == cat]
        total_sold = sum((g['sold'] or 0 for g in cg))
        covered_sold = sum((g['sold'] or 0 for g in cg if g['published']))
        summary.append({'category': cat, 'items': len(cg), 'published': sum((1 for g in cg if g['published'])), 'sold_total': total_sold, 'sold_covered': covered_sold, 'share': round(covered_sold / total_sold, 4) if total_sold else None})
    partial = sorted(({'category': g['category'], 'group': g['group'], 'published': g['published'], 'total': g['published'] + len(g['missing']), 'sold': g['sold'], 'missing': g['missing']} for g in groups.values()), key=lambda g: -(g['sold'] or 0))
    missing.sort(key=lambda m: -(m['sold'] or 0))
    return {'summary': summary, 'missing': missing, 'partial': partial}
def published_elsewhere(lots_by_platform: Dict[str, Sequence[ClonedLot]]) -> Dict[Tuple[str, str], List[str]]:
    out = {}
    for platform, lots in sorted(lots_by_platform.items()):
        for lot in lots:
            key = (_cat_of_lot(lot), str(lot.nova_item_id or ''))
            if platform not in out.setdefault(key, []):
                out[key].append(platform)
    return out
async def latest_rows(db: AsyncSession, supplier: Optional[str]=None) -> Tuple[Optional[datetime], List[CatalogDemand], Dict[Tuple[str, str], Any]]:
    # ***<module>.latest_rows: Failure: Compilation Error
    snaps = (await db.execute(select(CatalogDemand.snapshot_at).distinct().order_by(desc(CatalogDemand.snapshot_at)))).scalars().all()
    return (None, [], {}) if not snaps else select(CatalogDemand).where(CatalogDemand.snapshot_at == snaps[0])
        if supplier:
            stmt = stmt.where(CatalogDemand.supplier == supplier)
        rows = list((await db.execute(stmt)).scalars().all())
        prev = {}
        if len(snaps) > 1:
            res = await db.execute(select(CatalogDemand.category, CatalogDemand.nova_id, CatalogDemand.sold).where(CatalogDemand.snapshot_at == snaps[1]))
            prev = {(c, n): s for c, n, s in res.all()}
        return (snaps[0], rows, prev)