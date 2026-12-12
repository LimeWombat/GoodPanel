# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/core/mem_trace.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import asyncio
import gc
import logging
import os
import time
import tracemalloc
from collections import Counter
from app.core.background import spawn
logger = logging.getLogger(__name__)
_FRAMES = 4
_TOP = 12
_Baseline = dict[tuple[tuple[str, int], ...], tuple[int, int]]
def enabled() -> bool:
    return os.environ.get('SELLERIST_TRACEMALLOC', '').strip() == '1'
def _env_float(name: str, default: float) -> float:
    try:
        return float(os.environ.get(name, '') or default)
    except ValueError:
        return default
def _type_counts() -> Counter[str]:
    return Counter((type(o).__qualname__ for o in gc.get_objects()))
def _by_traceback() -> _Baseline:
    snap = tracemalloc.take_snapshot().filter_traces((tracemalloc.Filter(False, tracemalloc.__file__), tracemalloc.Filter(False, '<frozen importlib._bootstrap>')))
    out = {}
    for stat in snap.statistics('traceback'):
        key = tuple(((f.filename.replace('\\', '/').rsplit('/', 2)[(-1)], f.lineno) for f in stat.traceback))
        size, count = out.get(key, (0, 0))
        out[key] = (size + stat.size, count + stat.count)
    del snap
    return out
def _baseline() -> tuple[_Baseline, Counter[str]]:
    return (_by_traceback(), _type_counts())
def _report(base: _Baseline, base_types: Counter[str]) -> list[str]:
    now = _by_traceback()
    grown = sorted(((size - base.get(key, (0, 0))[0], count - base.get(key, (0, 0))[1], key) for key, (size, count) in now.items()), reverse=True)[:_TOP]
    del now
    current, peak = tracemalloc.get_traced_memory()
    lines = [f'Memory trace: traced {current >> 20} MB (peak {peak >> 20} MB), top growth since the baseline:']
    for size_diff, count_diff, key in grown:
        if size_diff <= 0:
            break
        else:
            frames = ' < '.join((f'{name}:{line}' for name, line in key))
            lines.append(f'  +{size_diff >> 10} KB in {count_diff:+d} blocks: {frames}')
    types = (_type_counts() - base_types).most_common(_TOP)
    lines.append('  object types grown: ' + (', '.join((f'{name} +{n}' for name, n in types)) or '-'))
    return lines
async def _loop(every_s: float, max_hours: float, max_mb: float) -> None:
    started = time.monotonic()
    try:
        await asyncio.sleep(every_s)
        base, base_types = await asyncio.to_thread(_baseline)
        while time.monotonic() - started < max_hours * 3600:
            await asyncio.sleep(every_s)
            if tracemalloc.get_traced_memory()[0] > max_mb * 1048576:
                logger.info('Memory trace: traced memory over %.0f MB, stopping', max_mb)
                break
            try:
                for line in await asyncio.to_thread(_report, base, base_types):
                    logger.info(line)
            except Exception:
                logger.warning('Memory trace report failed', exc_info=True)
            else:
                pass
    finally:
        tracemalloc.stop()
        logger.info('Memory trace off')
def start() -> bool:
    if not enabled() or tracemalloc.is_tracing():
        return False
    else:
        every_min = max(1.0, _env_float('SELLERIST_TRACEMALLOC_EVERY_MIN', 30))
        hours = _env_float('SELLERIST_TRACEMALLOC_HOURS', 6)
        max_mb = _env_float('SELLERIST_TRACEMALLOC_MAX_MB', 800)
        tracemalloc.start(_FRAMES)
        spawn(_loop(every_min * 60, hours, max_mb), name='mem-trace')
        logger.info('Memory trace on: tracemalloc %d frames, report every %.0f min, stops after %.0f h or %.0f MB traced', _FRAMES, every_min, hours, max_mb)
        return True