# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/ads_competitor_cards.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import asyncio
import logging
import time
from typing import Any, Dict, Iterable, List, Optional, Tuple
import httpx
from app.core.client_pool import pooled_client
logger = logging.getLogger(__name__)
URL = 'https://api.ggsel.com/goods/{}'
FIXED, FROM_PRICE, VARIES = (0, 1, 2)
TTL = 86400.0
FAILED_TTL = 3600.0
CARDS_PER_CALL = 60
PARALLEL = 3
DEADLINE = 15.0
KEEP = 5000
_cache: Dict[int, Tuple[float, Optional[int]]] = {}
def price_options(card: Dict[str, Any]) -> Optional[int]:
    options, unit = (card.get('options'), card.get('prices_unit'))
    if not isinstance(options, list) and (not isinstance(unit, dict)):
        return
    else:
        if isinstance(unit, dict) and (not unit.get('unit_fixed')):
            return FROM_PRICE
        else:
            deltas = []
            for option in options or []:
                for variant in option.get('variants') or [] if isinstance(option, dict) else []:
                    try:
                        deltas.append(float(variant.get('modify_value')))
                    except (AttributeError, TypeError, ValueError):
                        deltas.append(None)
            known = [d for d in deltas if d is not None]
            if len(known) < len(deltas) or any((d < 0 for d in known)):
                return VARIES
            else:
                if any((d > 0 for d in known)):
                    return FROM_PRICE
                else:
                    return FIXED
def _remember(lot_id: int, value: Optional[int], now: float) -> None:
    _cache[lot_id] = (now + (TTL if value is not None else FAILED_TTL), value)
def _trim(now: float) -> None:
    if len(_cache) <= KEEP:
        return
    else:
        for lot_id in [k for k, v in _cache.items() if v[0] <= now] or list(_cache)[:KEEP // 4]:
            _cache.pop(lot_id, None)
async def options(lot_ids: Iterable[int]) -> Dict[int, Optional[int]]:
    # irreducible cflow, using cdg fallback
    # ***<module>.options: Failure: Different control flow
    now = time.monotonic()
    out = {}
    todo = []
    for lot_id in dict.fromkeys(lot_ids):
        hit = _cache.get(lot_id)
        if hit and hit[0] > now:
            out[lot_id] = hit[1]
        else:
            todo.append(lot_id)
    gate = asyncio.Semaphore(PARALLEL)
    limited = False
    async def one(client: httpx.AsyncClient, lot_id: int) -> None:
        # irreducible cflow, using cdg fallback
        nonlocal limited
        # ***<module>.options.one: Failure: Different control flow
        async with gate:
            out[lot_id] = None
            if limited:
                return
                value = None
                try:
                    res = await client.get(URL.format(lot_id), params={'lang': 'ru'})
                    if res.status_code == 429 or res.status_code >= 500:
                        limited = True
                    res.raise_for_status()
                    data = res.json()
                    inner = data.get('data') if isinstance(data, dict) else None
                    value = price_options(inner if isinstance(inner, dict) else {})
                except httpx.TimeoutException as e:
                    limited = True
                    logger.debug('[AdsPayback] GGSel card %s timed out: %s', lot_id, e)
                except (httpx.HTTPError, ValueError) as e:
                    logger.debug('[AdsPayback] GGSel card %s not read: %s', lot_id, e)
                out[lot_id] = value
                _remember(lot_id, value, time.monotonic())
    if todo:
        async with pooled_client('ggsel-public-cards', lambda: {'timeout': 10.0}) as client:
            tasks = [asyncio.create_task(one(client, lot_id)) for lot_id in todo[:CARDS_PER_CALL]]
            _, late = await asyncio.wait(tasks, timeout=DEADLINE)
            for task in late:
                task.cancel()
            if late:
                await asyncio.gather(*late, return_exceptions=True)
        for lot_id in todo:
            out.setdefault(lot_id, None)
        _trim(time.monotonic())
        return out