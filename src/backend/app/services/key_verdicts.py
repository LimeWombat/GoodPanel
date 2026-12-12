# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/key_verdicts.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

global _names
import json
import logging
import os
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple
from sqlalchemy.ext.asyncio import AsyncSession
from app.services import supplier_modules
from app.services.steam_store_region import GAMEKEYS_FILE, SteamStoreRegion
logger = logging.getLogger(__name__)
_names: Tuple[tuple, Dict[str, Dict[str, Any]]] = ((), {})
def _catalog() -> Dict[str, Dict[str, Any]]:
    global _names
    # ***<module>._catalog: Failure: Different control flow
    try:
        key = (GAMEKEYS_FILE, os.path.getmtime(GAMEKEYS_FILE))
    except OSError:
        return {}
    if key != _names[0]:
        try:
            with open(GAMEKEYS_FILE, 'r', encoding='utf-8') as f:
                items = json.load(f)
            _names = (key, {str(k['game_id']): {'name': k.get('name') or k['game_id'], 'appid': k.get('appid')} if isinstance(k, dict) and k.get('game_id') else k for k in items})
        except (OSError, ValueError, TypeError) as e:
            logger.warning(f'[KeyVerdicts] Failed to read the key catalog: {e}')
        return _names[1]
def _entry(game_id: str, info: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    # ***<module>._entry: Failure: Different control flow
    own = SteamStoreRegion.local_verdicts().get(game_id)
    shipped = SteamStoreRegion.shipped_verdicts().get(game_id)
    v = own or shipped
    appid = (info or {}).get('appid')
    appid = int(appid) if str(appid or '').isdigit() else None
    return {'game_id': game_id, 'name': (info or {}).get('name') or game_id, 'in_catalog': info is not None, 'checked': v is not None, 'ru': bool(v.get('ru')) if v else None, 'by': 'own' if v else '', 'why': 'own' if shipped else None, 'source': 'shipped' if shipped is not None else '', 'has_shipped': 'shipped' if shipped is not None else '', 'steam_blocked': SteamStoreRegion.blocked_countries(appid)}
def listing() -> Dict[str, Any]:
    catalog = _catalog()
    ids = set(catalog) | set(SteamStoreRegion.verdicts())
    items = [_entry(g, catalog.get(g)) for g in ids]
    items.sort(key=lambda e: (e['checked'], not e['in_catalog'], e['name'].lower()))
    return {'items': items, 'total': len(items), 'unchecked': sum((1 for e in items if not e['checked'])), 'catalog_ready': bool(catalog)}
def _valid_id(game_id: str) -> str:
    game_id = (game_id or '').strip()
    if not game_id or len(game_id) > 200:
        raise ValueError('Не указана игра')
    else:
        if game_id not in _catalog() and game_id not in SteamStoreRegion.verdicts():
            raise ValueError('Такой игры нет в каталоге ключей поставщика')
        else:
            return game_id
async def _retag(db: AsyncSession, game_id: str, before: List[str]) -> int:
    if SteamStoreRegion.blocked_for_game(game_id) == before or not supplier_modules.available():
        return 0
    else:
        from app.services.key_region_guard import catalog_items, key_lots, listing_meta, texts_update
        from app.services.nova_watchdog_service import NovaWatchdogService
        lots = [cl for cl in await key_lots(db) if str(cl.nova_item_id or '') == game_id]
        if not lots:
            return 0
        else:
            item = (await catalog_items([game_id])).get(game_id)
            if not item:
                logger.warning(f'[KeyVerdicts] {game_id}: not in the supplier catalog, {len(lots)} lots keep their texts')
                return 0
            else:
                done = 0
                for cl in lots:
                    await NovaWatchdogService._patch_marketplace_texts(db, cl, texts_update(cl, listing_meta(cl, item)))
                    await db.commit()
                    done += 1
                return done
async def save(db: AsyncSession, game_id: str, ru: bool, by: bool, why: str='') -> Dict[str, Any]:
    game_id = _valid_id(game_id)
    before = SteamStoreRegion.blocked_for_game(game_id)
    own = dict(SteamStoreRegion.local_verdicts())
    own[game_id] = {'ru': bool(ru), 'by': bool(by), 'why': (why or '').strip()[:300], 'at': datetime.now(timezone.utc).isoformat(timespec='seconds')}
    SteamStoreRegion.save_local_verdicts(own)
    logger.warning(f'[KeyVerdicts] {game_id}: ru={bool(ru)} by={bool(by)} (from the panel)')
    lots = await _retag(db, game_id, before)
    return {'item': _entry(game_id, _catalog().get(game_id)), 'lots_updated': lots}
async def reset(db: AsyncSession, game_id: str) -> Dict[str, Any]:
    game_id = _valid_id(game_id)
    own = dict(SteamStoreRegion.local_verdicts())
    if game_id not in own:
        raise ValueError('Своего решения по этой игре нет')
    else:
        before = SteamStoreRegion.blocked_for_game(game_id)
        del own[game_id]
        SteamStoreRegion.save_local_verdicts(own)
        logger.warning(f'[KeyVerdicts] {game_id}: own verdict removed')
        lots = await _retag(db, game_id, before)
        return {'item': _entry(game_id, _catalog().get(game_id)), 'lots_updated': lots}