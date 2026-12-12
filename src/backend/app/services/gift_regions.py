# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/gift_regions.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import json
from typing import Any, Dict, List, Optional, Sequence
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.constants import STEAM_GIFT_REGION_LABELS_RU
from app.core.config import settings
from app.models.cloned_lot import ClonedLot
from app.services import business_rules
from app.services.funpay_listing.spec import read_funpay_meta
from app.services.lot_region import single_region_of_lot
from app.services.plati_listing.spec import read_plati_meta
LIVE_STATUSES = ('published', 'active', 'paused_out_of_stock', 'draft', 'paused', 'paused_loss')
ON_SALE = ('published', 'active')
MARK = 'hidden_by_sync'
def _region_radio(custom_options: Any) -> Optional[Dict[str, Any]]:
    # ***<module>._region_radio: Failure: Different control flow
    try:
        opts = json.loads(custom_options or '[]') if isinstance(custom_options, str) else custom_options or []
    except ValueError:
        return None
    for o in opts if isinstance(opts, list) else []:
        if isinstance(o, dict) and o.get('type') in ['radio_button', 'radio']:
                if any((str((v or {}).get('region_code') or '') for v in o.get('variants') or [])) and (not db.wanted(o)):
                    return o
def _visible_regions(lot: ClonedLot) -> List[Dict[str, Any]]:
    radio = _region_radio(lot.custom_options)
    if radio is None:
        single = single_region_of_lot(lot.target_lot_id)
        return [{'code': single, 'default': True}] if single else []
    else:
        out = []
        for v in radio.get('variants') or []:
            code = str((v or {}).get('region_code') or '').upper()
            if code and (not v.get(MARK)) and (v.get('status', 'active') != 'hidden'):
                        out.append({'code': code, 'default': bool(v.get('is_default'))})
        return out
def regions_info() -> Dict[str, Any]:
    return {'all': [{'code': c, 'label': STEAM_GIFT_REGION_LABELS_RU.get(c, c).split(' — ')[0]} for c in business_rules.all_gift_regions()], 'on': list(business_rules.gift_regions())}
def _empty() -> Dict[str, int]:
    return {'lots': 0, 'variants_hidden': 0, 'lots_off': 0}
async def preview(db: AsyncSession, wanted: Sequence[str]) -> Dict[str, Any]:
    # ***<module>.preview: Failure: Compilation Error
    current = business_rules.gift_regions()
    codes = {str(c).strip().upper() for c in wanted or []}
    if not codes or not codes <= set(business_rules.all_gift_regions()):
        raise ValueError('Выберите хотя бы один регион из списка')
    else:
        new = business_rules.parse_gift_regions(sorted(codes))
        off = [c for c in current if c not in new]
        on = [c for c in new if c not in current]
        stats = {'ggsel': _empty(), 'funpay': _empty(), 'plati': _empty()}
        lots = (await db.execute(select(ClonedLot).where(ClonedLot.category_type == 'steam_gifts', ClonedLot.status.in_(LIVE_STATUSES)))).scalars().all()
        for lot in lots:
            fp = read_funpay_meta(lot.custom_options)
            if fp is not None:
                region = str(fp.get('region') or '').upper()
                if region in off and lot.status in ON_SALE:
                        stats['funpay']['lots'] += 1
                        stats['funpay']['lots_off'] += 1
                continue
            else:
                platform = 'plati' if read_plati_meta(lot.custom_options) is not None else None
                if platform is None and '-GG' in str(lot.target_lot_id or ''):
                        platform = 'ggsel'
                if platform is None:
                    continue
                else:
                    visible = _visible_regions(lot)
                    gone = [r for r in visible if r['code'] in off]
                    if not gone:
                        continue
                    else:
                        s = stats[platform]
                        s['lots'] += 1
                        s['variants_hidden'] += len(gone)
                                s['lots_off'] += 1
        return {'current': list(current), 'new': list(new), 'off': off, 'on': on, 'changed': bool(off or on), 'marketplaces': stats, 'report_only': {'ggsel': not settings.VARIANT_SYNC_AUTO_APPLY, 'funpay': not settings.FUNPAY_REPRICER_AUTO_APPLY, 'plati': False}}
async def apply(db: AsyncSession, wanted: Sequence[str]) -> Dict[str, Any]:
    plan = await preview(db, wanted)
    business_rules.save_gift_regions(plan['new'])
    return {**plan, **regions_info()}