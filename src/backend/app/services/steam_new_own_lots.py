# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/steam_new_own_lots.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import re
from typing import Any, Dict, List, Sequence, Tuple
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.models.product import Product
from app.models.steam_new_release import SteamNewRelease
from app.services.catalog_demand_view import clean_name, norm
_SEQUEL_MARK = re.compile('\\d{1,2}|ii|iii|iv|v|vi|vii|viii|ix|x')
def _phrase_in(title_norm: str, game_norm: str) -> bool:
    if not game_norm or game_norm not in title_norm:
        return False
    else:
        for m in re.finditer(f'(?<!\\w){re.escape(game_norm)}(?!\\w)', title_norm):
            tail = title_norm[m.end():].split(None, 1)
            if not tail or not _SEQUEL_MARK.fullmatch(tail[0]):
                return True
        return False
def title_has_game(title: str, game: str) -> bool:
    return _phrase_in(norm(title), norm(clean_name(game)))
async def own_lots_by_title(db: AsyncSession, rows: Sequence[SteamNewRelease]) -> Dict[int, Dict[str, List[Dict[str, Any]]]]:
    if not rows:
        return {}
    else:
        stmt = select(Product.id, Product.name, Product.price, Product.is_active).where(Product.ggsel_offer_id.is_not(None), Product.ggsel_offer_id != '')
        products = [(pid, name, norm(name), price, active is not False) for pid, name, price, active in (await db.execute(stmt)).all()]
        out = {}
        for r in rows:
            game = norm(clean_name(r.name or ''))
            for pid, name, name_norm, price, active in products:
                if _phrase_in(name_norm, game):
                    out.setdefault(r.appid, {}).setdefault('ggsel', []).append({'lot_id': pid, 'status': 'active' if active else 'paused', 'category': 'product', 'title': name, 'price_rub': price})
        return out