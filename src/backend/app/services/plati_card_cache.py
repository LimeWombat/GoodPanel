# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/plati_card_cache.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import time
from typing import Any, Dict, Optional, Tuple, TypeVar
from app.connectors.digiseller_rate import _limiter
from app.models.cloned_lot import ClonedLot
from app.services import plati_live
CARD_TTL_SECONDS = 21600
T = TypeVar('T')
RESERVE = 600
_cards: Dict[int, Tuple[float, Any, Dict[str, Any]]] = {}
_rates: Dict[int, Tuple[float, Any, Dict[int, float]]] = {}
def low_budget() -> bool:
    return _limiter.remaining('GET', 'products/0/data') <= RESERVE
def _fresh(entry: Optional[Tuple[float, Any, T]], lot: ClonedLot) -> Optional[T]:
    if entry is None or time.monotonic() - entry[0] > CARD_TTL_SECONDS or entry[1] != lot.updated_at:
        return None
    else:
        return entry[2]
async def card(client: Any, lot: ClonedLot) -> Optional[Dict[str, Any]]:
    pid = int(lot.target_lot_id or 0)
    kept = _fresh(_cards.get(pid), lot)
    if kept is not None:
        return kept
    else:
        if low_budget():
            return
        else:
            product = (await client.product_data(pid) or {}).get('product')
            if product:
                _cards[pid] = (time.monotonic(), lot.updated_at, product)
            return product or None
async def rates(client: Any, lot: ClonedLot) -> Dict[int, float]:
    pid = int(lot.target_lot_id or 0)
    kept = _fresh(_rates.get(pid), lot)
    if kept is not None:
        return kept
    else:
        if low_budget():
            return {}
        else:
            got = await plati_live.seller_rates(client, lot)
            if got:
                _rates[pid] = (time.monotonic(), lot.updated_at, got)
            return got
def forget(pid: int) -> None:
    _cards.pop(int(pid), None)
    _rates.pop(int(pid), None)
def clear() -> None:
    _cards.clear()
    _rates.clear()