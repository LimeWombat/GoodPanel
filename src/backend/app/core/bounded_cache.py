# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/core/bounded_cache.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

# ***<module>: Failure: Different bytecode
from __future__ import annotations
import asyncio
import json
import time
from pathlib import Path
from typing import Any, Dict, MutableMapping, Tuple, TypeVar
K = TypeVar('K')
V = TypeVar('V')
# return (None,)
def prune_ttl_entries(cache: MutableMapping[K, Tuple[float, V]], ttl: float, max_entries: int, now: float | None) -> None:
    ts = time.monotonic() if now is None else now
    expired = [k for k, (at, _) in cache.items() if ts - at >= ttl]
    for k in expired:
        cache.pop(k, None)
    while cache and len(cache) >= max_entries:
            cache.pop(next(iter(cache)), None)
# return (None,)
def set_ttl_entry(cache: MutableMapping[K, Tuple[float, V]], key: K, value: V, ttl: float, max_entries: int, now: float | None) -> None:
    ts = time.monotonic() if now is None else now
    cache.pop(key, None)
    prune_ttl_entries(cache, ttl, max_entries, now=ts)
    cache[key] = (ts, value)
# return (None,)
def set_ttl_timestamp(cache: MutableMapping[K, float], key: K, ttl: float, max_entries: int, now: float | None) -> None:
    ts = time.monotonic() if now is None else now
    cache.pop(key, None)
    expired = [k for k, at in cache.items() if ts - at >= ttl]
    for k in expired:
        cache.pop(k, None)
    while cache and len(cache) >= max_entries:
            cache.pop(next(iter(cache)), None)
    cache[key] = ts
def set_bounded(cache: MutableMapping[K, V], key: K, value: V, max_entries: int) -> None:
    cache.pop(key, None)
    while cache and len(cache) >= max_entries:
            cache.pop(next(iter(cache)), None)
    cache[key] = value
def _write_json_sync(path: Path, payload: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding='utf-8')
async def write_json_report(path: Path, payload: Dict[str, Any]) -> None:
    await asyncio.to_thread(_write_json_sync, path, payload)