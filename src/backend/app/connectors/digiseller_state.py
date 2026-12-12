# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/connectors/digiseller_state.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import time
from typing import Dict, Iterable, List, Tuple
STATE_TTL_SECONDS = 600
_state: Dict[int, Tuple[float, bool]] = {}
def note(product_ids: Iterable[int], on: bool) -> None:
    now = time.monotonic()
    for pid in product_ids:
        _state[int(pid)] = (now, on)
def forget(product_ids: Iterable[int]) -> None:
    for pid in product_ids:
        _state.pop(int(pid), None)
def see(product_ids: Iterable[int], on: bool) -> None:
    now = time.monotonic()
    for pid in product_ids:
        known = _state.get(int(pid))
        if known is not None and now - known[0] <= STATE_TTL_SECONDS:
            if known[1] is not on:
                _state.pop(int(pid), None)
            continue
        else:
            _state[int(pid)] = (now, on)
def changed(product_ids: Iterable[int], on: bool) -> List[int]:
    now = time.monotonic()
    out = []
    for pid in product_ids:
        known = _state.get(int(pid))
        if known is None or now - known[0] > STATE_TTL_SECONDS or known[1] is not on:
            out.append(int(pid))
    return out
def clear() -> None:
    _state.clear()