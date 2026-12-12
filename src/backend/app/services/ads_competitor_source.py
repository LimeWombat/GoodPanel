# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/ads_competitor_source.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import asyncio
import logging
from typing import Any, Dict, List
import httpx
from app.core.client_pool import pooled_client
from app.core.config import settings
from app.core.i18n import tr
from app.services.market_stats import TIMEOUT, MarketStatsError, _headers
logger = logging.getLogger(__name__)
BATCH = 60
async def observations(offers: List[Dict[str, Any]], days: int) -> Dict[str, Any]:
    gate = asyncio.Semaphore(3)
    async def one(client: httpx.AsyncClient, chunk: List[Dict[str, Any]]) -> Dict[str, Any]:
        # irreducible cflow, using cdg fallback
        async with gate:
            try:
                res = await client.post(f"{settings.MARKET_STATS_URL.rstrip('/')}/ad-sales", json={'offers': chunk, 'days': days}, headers=_headers())
                res.raise_for_status()
                data = res.json()
                if not isinstance(data, dict) or not isinstance(data.get('items'), dict) or 'period' not in data:
                    raise ValueError('Invalid market observations')
                else:
                    return data
            except (httpx.HTTPError, ValueError) as e:
                logger.warning('[AdsPayback] Market observations unavailable', exc_info=True)
                raise MarketStatsError(502, tr('Не удалось загрузить продажи конкурентов')) from e
    async with pooled_client('ads-competitor-sales', lambda: {'timeout': TIMEOUT}) as client:
        parts = await asyncio.gather(*(one(client, offers[i:i + BATCH]) for i in range(0, len(offers), BATCH)))
    out = {'items': {}, 'stalled_days': []}
    for part in parts:
        out.update({k: part[k] for k in ['period', 'access', 'stalled_days']})
        out['items'].update(part['items'])
    return out