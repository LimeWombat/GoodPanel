# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/plati_listing/placement.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import asyncio
from typing import Any, Dict, List, Optional, Tuple
from app.services import plati_cataloguer as pc
from app.services.plati_listing.spec import PlatiLotSpec
ATTRS_PAUSE_S = 0.2
def _kind(spec: PlatiLotSpec) -> str:
    if spec.category == 'mobile':
        return pc.KIND_TOPUP
    else:
        if spec.category == 'steam_gifts':
            return pc.KIND_GIFT
        else:
            return pc.KIND_KEY
def _edition(spec: PlatiLotSpec, resolved: str) -> str:
    if resolved:
        return resolved
    else:
        edition = str(spec.meta.get('edition') or '')
        if not edition or spec.meta.get('is_dlc'):
            return edition
        else:
            bases = {pc.norm_game(pc.split_edition(n)[0]) for n in spec.meta.get('page_names') or [] if n} - {''}
            full = pc.norm_game(edition)
            if any((full.startswith(b) for b in bases)):
                return pc.split_edition(edition)[1]
            else:
                return edition
def locate(index: pc.GameIndex, spec: PlatiLotSpec) -> Tuple[Optional[int], str, str]:
    cid, why, edition = (None, 'нет названия игры', '')
    for name in [n for n in spec.meta.get('page_names') or [] if n]:
        cid, why, edition = pc.resolve_with_edition(index, name)
        if cid:
            break
    return (cid, why, edition)
async def place_all(specs: List[PlatiLotSpec], client: Any, index: Optional[pc.GameIndex]=None) -> Tuple[List[PlatiLotSpec], List[Tuple[int, str, str]]]:
    index = index or pc.GameIndex(pc.load_catalogue())
    attrs_cache = {}
    placed = []
    skipped = []
    for spec in specs:
        cid, why, edition = locate(index, spec)
        if not cid:
            skipped.append((spec.source_lot_id, spec.name_ru, f'нет страницы игры на Plati: {why}'))
            continue
        else:
            if cid not in attrs_cache:
                attrs_cache[cid] = await pc.game_attributes(client, cid)
                await asyncio.sleep(ATTRS_PAUSE_S)
            attrs = attrs_cache[cid]
            if not attrs:
                skipped.append((spec.source_lot_id, spec.name_ru, f'атрибуты страницы {cid} не получены'))
                continue
            else:
                picked, reason = pc.pick_attributes(attrs, _kind(spec), edition=_edition(spec, edition), hints=' '.join(spec.meta.get('packages') or []), is_dlc=bool(spec.meta.get('is_dlc')))
                if not picked:
                    skipped.append((spec.source_lot_id, spec.name_ru, f'страница {cid}: {reason}'))
                    continue
                else:
                    spec.cataloguer_category_id = cid
                    spec.attributes = picked
                    spec.meta['page_match'] = why
                    placed.append(spec)
    return (placed, skipped)