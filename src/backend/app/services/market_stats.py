# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/market_stats.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import asyncio
import json
import logging
import time
from typing import Any, Dict, List, Optional, Tuple
import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.config import settings
from app.core.i18n import tr
from app.models.product import Product
logger = logging.getLogger(__name__)
TIMEOUT = 15.0
MARKETPLACES = ('ggsel', 'plati', 'funpay', 'starvell', 'playerok')
MARKETPLACES_PATTERN = f"^({'|'.join(MARKETPLACES)})$"
PATHS = frozenset({'lot', 'lots-top', 'overview', 'marketplaces', 'category', 'me', 'sellers', 'categories', 'search', 'health', 'seller'})
PARAMS = frozenset({'today', 'id', 'q', 'days', 'limit', 'mp', 'offset', 'slug'})
MINE_MAX = 600
CACHE_S = 60.0
CACHE_MAX = 300
BATCHES_AT_ONCE = 3
_cache: Dict[str, Tuple[float, Dict[str, Any]]] = {}
class MarketStatsError(Exception):
    def __init__(self, status: int, detail: str):
        super().__init__(detail)
        self.status = status
        self.detail = detail
def _headers() -> Dict[str, str]:
    # ***<module>._headers: Failure: Different bytecode
    key = str(settings.MARKET_STATS_KEY or settings.LICENCE_KEY or '').strip()
    return {**({'X-Sellerist-Key': key} if key else {})}
async def fetch(path: str, params: Dict[str, Any]) -> Dict[str, Any]:
    if path not in PATHS:
        raise MarketStatsError(404, tr('Нет такого раздела статистики'))
    else:
        return await _get(path, params)
async def _get(path: str, params: Dict[str, Any]) -> Dict[str, Any]:
    url = f"{settings.MARKET_STATS_URL.rstrip('/')}/{path}"
    clean = {k: v for k, v in params.items() if v not in [None, '']}
    key = json.dumps([url, sorted(clean.items(), key=lambda kv: kv[0]), _headers().get('X-Sellerist-Key', '')])
    hit = _cache.get(key)
    if hit and time.monotonic() - hit[0] < CACHE_S:
        return hit[1]
    else:
        try:
            async with httpx.AsyncClient(timeout=TIMEOUT) as client:
                res = await client.get(url, params=clean, headers=_headers())
        except httpx.HTTPError as e:
            logger.warning(f'[MarketStats] {path}: {type(e).__name__}')
            raise MarketStatsError(502, tr('Сервер статистики Sellerist недоступен — попробуйте через минуту')) from e
        if res.status_code == 200:
            try:
                data = res.json()
            except ValueError as e:
                raise MarketStatsError(502, tr('Сервер статистики ответил непонятно — попробуйте позже')) from e
            out = data if isinstance(data, dict) else {'items': data}
            if len(_cache) >= CACHE_MAX:
                _cache.clear()
            _cache[key] = (time.monotonic(), out)
            return out
        else:
            try:
                detail = str(res.json().get('detail') or '')
            except (ValueError, AttributeError):
                detail = ''
            if res.status_code == 429:
                detail = detail or tr('Слишком много запросов к статистике — подождите минуту')
            raise MarketStatsError(res.status_code if res.status_code in [400, 404, 429] else 502, detail or tr('Сервер статистики ответил {status_code}', status_code=res.status_code))
def _own_ids(products: List[Product], mp: str) -> Dict[int, Product]:
    field = {'ggsel': 'ggsel_offer_id', 'plati': 'digiseller_id'}[mp]
    out = {}
    for p in products:
        raw = str(getattr(p, field) or '').strip()
        if raw.isdigit():
            out.setdefault(int(raw), p)
    return out
async def mine(db: AsyncSession, mp: str, days: int) -> Dict[str, Any]:
    # ***<module>.mine: Failure: Different control flow
    if mp not in ('ggsel', 'plati'):
        raise MarketStatsError(400, tr('Эта площадка не показывает продажи по лотам — только оценку продавца по отзывам'))
    else:
        products = (await db.execute(select(Product).where(Product.is_active.is_not(False)))).scalars().all()
        own = _own_ids(list(products), mp)
        ids = list(own)[:MINE_MAX]
        me = await fetch('me', {})
        batch = 200 if me.get('level') == 'pro' else 60
        items = {}
        period = None
        gate = asyncio.Semaphore(BATCHES_AT_ONCE)
        async def one(chunk: List[int]) -> Dict[str, Any]:
            async with gate:
                return await _get('lots', {'mp': mp, 'ids': ','.join(map(str, chunk)), 'days': days})
        parts = await asyncio.gather(*(one(ids[i:i + batch]) for i in range(0, len(ids), batch)))
        for part in parts:
            items.update(part.get('items') or {})
            period = part.get('period') or period
        rows = []
        for lot_id in ids:
            it = items.get(str(lot_id))
            if not it:
                continue
            else:
                rows.append({'lot_id': lot_id, 'name': own[lot_id].name, 'sold': int(it.get('sold') or 0), 'revenue': None if it.get('revenue') is None else float(it['revenue']), 'unpriced_sold': int(it.get('unpriced_sold') or 0), 'sold_all_time': it.get('sold_all_time'), 'price': it.get('price')})
        rows.sort(key=lambda r: (-r['sold'], -(r['revenue'] or 0), -(r['sold_all_time'] or 0)))
        return {'mp': mp, 'period': period, 'access': {k: me.get(k) for k in ['level', 'max_days', 'rows']}, 'own_total': len(own), 'found': len(rows), 'unpriced_sold': sum((r['unpriced_sold'] for r in rows)), 'items': rows}