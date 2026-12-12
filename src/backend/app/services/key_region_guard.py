# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/key_region_guard.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import json
import logging
import re
from typing import Any, Dict, List, Optional
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.models.cloned_lot import ClonedLot
from app.services.steam_store_region import SteamStoreRegion
logger = logging.getLogger(__name__)
KEY_LOT_STATUSES = ('published', 'draft', 'paused_out_of_stock')
async def key_lots(db: AsyncSession, lot_id: Optional[int]=None) -> List[ClonedLot]:
    stmt = select(ClonedLot).where(ClonedLot.category_type == 'gamekeys', ClonedLot.target_lot_id.like('%-GG%'), ClonedLot.status.in_(KEY_LOT_STATUSES))
    if lot_id:
        stmt = stmt.where(ClonedLot.id == lot_id)
    return list((await db.execute(stmt)).scalars().all())
async def catalog_items(game_ids: List[str], force_refresh: bool=False) -> Dict[str, Dict[str, Any]]:
    from app.services.bulk_catalog_service import BulkCatalogService
    res = await BulkCatalogService.get_catalog_items('gamekeys', target_marketplace='ggsel', target_item_ids=game_ids, limit=len(game_ids) + 10, force_refresh=force_refresh)
    return {str(it.get('nova_item_id')): it for it in res.get('items', [])}
def listing_meta(lot: ClonedLot, item: Dict[str, Any]) -> Dict[str, Any]:
    from app.services.cloner.publisher import ClonerPublisherPipeline
    from app.services.lot_cloner_service import LotClonerService
    data = dict(item, game_name=lot.game_name)
    platform, is_dlc_only, is_dlc = ClonerPublisherPipeline._resolve_dlc_and_platform(data, str(lot.nova_item_id), lot.game_name)
    try:
        opts = json.loads(lot.custom_options or '[]')
    except ValueError:
        opts = []
    return LotClonerService.generate_listing_metadata(game_name=lot.game_name, title_ru=lot.source_lot_title, region=item.get('region'), edition=item.get('edition'), category_type='gamekeys', marketplace='ggsel', platform=platform, is_dlc_only=is_dlc_only, is_dlc=is_dlc, region_restrictions=item.get('region_restrictions'), custom_options=opts, available_regions=item.get('available_regions'), nova_item_id=lot.nova_item_id)
_TAG = re.compile('\\s*\\[[^\\]]*\\]\\s*$')
def retag_title(current: str, generated: str, max_len: int=100) -> str:
    m = _TAG.search(generated or '')
    if not current or not m:
        return current
    else:
        tag = m.group(0).strip()
        head = _TAG.sub('', current).rstrip()
        for drop in [' | АВТОВЫДАЧА', ' | AUTO DELIVERY']:
            if len(f'{head} {tag}') > max_len and head.endswith(drop):
                    head = head[:-len(drop)]
        if len(f'{head} {tag}') > max_len:
            head = head[:max_len - len(tag) - 1]
            head = head[:head.rfind(' ')] if ' ' in head else head
            head = head.rstrip(' |,:-')
        return f'{head} {tag}'
def texts_update(lot: ClonedLot, meta: Dict[str, Any], titles: bool=True) -> Dict[str, Any]:
    out = {k: meta[k] for k in ['description_ru', 'description_en'] if meta.get(k)}
    if titles and meta.get('title_ru') and lot.source_lot_title:
                out['title_ru'] = retag_title(lot.source_lot_title, meta['title_ru'])
    return out
async def sync_store_blocks(db: AsyncSession, max_checks: int=40) -> int:
    from app.services.nova_watchdog_service import NovaWatchdogService
    from app.services.telegram_notifier import TelegramNotifier
    lots = [cl for cl in await key_lots(db) if cl.nova_item_id and SteamStoreRegion.verdict(str(cl.nova_item_id)) is None]
    appid_of = {str(cl.nova_item_id): SteamStoreRegion.appid_for(str(cl.nova_item_id)) for cl in lots}
    changed = await SteamStoreRegion.refresh([a for a in appid_of.values() if a], max_checks=max_checks)
    if not changed:
        return 0
    else:
        hit = [cl for cl in lots if appid_of.get(str(cl.nova_item_id)) in changed]
        items = await catalog_items(sorted({str(cl.nova_item_id) for cl in hit}))
        fixed = 0
        for cl in hit:
            item = items.get(str(cl.nova_item_id))
            if not item:
                continue
            else:
                blocked = changed[appid_of[str(cl.nova_item_id)]]
                meta = texts_update(cl, listing_meta(cl, item))
                await NovaWatchdogService._patch_marketplace_texts(db, cl, meta)
                await db.commit()
                fixed += 1
                reason = f"Steam не продаёт игру в: {', '.join(blocked)} — лот помечен «БЕЗ РФ/РБ». Проверьте конкурентов на GGSel и внесите решение: Настройки → Правила → «Ключи: активация в РФ и РБ»" if blocked else 'Steam снова продаёт игру в РФ/РБ — пометка «БЕЗ РФ/РБ» снята'
                logger.warning(f'[KeyRegionGuard] #{cl.id} {cl.game_name}: {reason}')
                await TelegramNotifier.notify_lot_status(cl.game_name, 'GGsel', status='updated', reason=reason)
        return fixed