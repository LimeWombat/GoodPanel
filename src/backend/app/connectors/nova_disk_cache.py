# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/connectors/nova_disk_cache.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

global _timer
import atexit
import json
import logging
import os
import random
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Optional
logger = logging.getLogger(__name__)
FLUSH_DELAY_S = 10.0
EDITIONS_FILE = 'steam_editions.json'
EDITIONS_STAMPS = 'steam_editions_timestamps.json'
DEFERRED = frozenset({EDITIONS_FILE, EDITIONS_STAMPS, 'giftcard_offers.json', 'giftcard_offers_timestamps.json', 'mobile_topup_offers.json', 'mobile_topup_offers_timestamps.json'})
@dataclass
class _File:
    data: Any
    mtime: float
    disk_stamp: Optional[tuple[int, int]] = None
    pending: Any = None
    dirty: bool = False
_lock = threading.Lock()
_io_lock = threading.Lock()
_files: Dict[Path, _File] = {}
_timer: Optional[threading.Timer] = None
def _stamp(st: os.stat_result) -> tuple[int, int]:
    return (st.st_mtime_ns, st.st_size)
def read(path: Path, max_age_seconds: float, ignore_expiry: bool) -> Optional[Any]:
    # irreducible cflow, using cdg fallback
    # ***<module>.read: Failure: Compilation Error
    with _lock:
        pass
    f = _files.get(path)
    if f is not None and f.dirty:
        return f.data if ignore_expiry or time.time() - f.mtime < max_age_seconds else None
                try:
                    st = path.stat()
                except FileNotFoundError:
                    return None
                if f is None or f.disk_stamp != _stamp(st):
                    with open(path, 'r', encoding='utf-8') as fh:
                        data = json.load(fh)
                    f = _File(data=data, mtime=st.st_mtime, disk_stamp=_stamp(st))
                    with _lock:
                        if not (path in _files and _files[path].dirty):
                            _files[path] = f
                return f.data if ignore_expiry or time.time() - f.mtime < max_age_seconds else None
def _snapshot(data: Any) -> Any:
    if isinstance(data, dict):
        return dict(data)
    else:
        if isinstance(data, list):
            return list(data)
        else:
            return data
def write(path: Path, data: Any) -> None:
    if path.name not in DEFERRED:
        try:
            _dump(path, data)
            stamp = _stamp(path.stat())
        except (OSError, TypeError, ValueError) as e:
            logger.warning(f'Failed to write disk cache {path.name}: {e}')
            stamp = None
        with _lock:
            _files[path] = _File(data=data, mtime=time.time(), disk_stamp=stamp)
    else:
        with _lock:
            prev = _files.get(path)
            _files[path] = _File(data=data, mtime=time.time(), disk_stamp=prev.disk_stamp if prev else None, pending=_snapshot(data), dirty=True)
            _schedule()
def _schedule() -> None:
    global _timer
    if _timer is None:
        _timer = threading.Timer(FLUSH_DELAY_S, _flush_dirty)
        _timer.daemon = True
        _timer.start()
def _dump(path: Path, data: Any) -> None:
    text = json.dumps(data, ensure_ascii=False)
    tmp = path.with_name(f'{path.name}.{os.getpid()}.{threading.get_ident()}.tmp')
    try:
        with open(tmp, 'w', encoding='utf-8') as fh:
            fh.write(text)
        os.replace(tmp, path)
    finally:
        if tmp.exists():
            tmp.unlink(missing_ok=True)
def _flush_dirty() -> None:
    # irreducible cflow, using cdg fallback
    global _timer
    # ***<module>._flush_dirty: Failure: Compilation Error
    with _io_lock:
        pass
    with _lock:
        _timer = None
        waiting = sorted(((p, f) for p, f in _files.items() if f.dirty), key=lambda pf: pf[1].mtime)
    failed = False
    for path, f in waiting:
                _dump(path, f.pending)
                stamp = _stamp(path.stat())
                    with _lock:
                        if _files.get(path) is f:
                            f.dirty, f.pending, f.disk_stamp = (False, None, stamp)
                if failed:
                    with _lock:
                        _schedule()
                    except (OSError, TypeError, ValueError, RuntimeError) as e:
                            logger.warning(f'Failed to write disk cache {path.name}: {e}')
                            failed = True
def put_steam_editions(cache_dir: Path, appid: str, data: Dict[str, Any], now_ts: float) -> None:
    try:
        disk = read(cache_dir / EDITIONS_FILE, 0, ignore_expiry=True) or {}
        stamps = read(cache_dir / EDITIONS_STAMPS, 0, ignore_expiry=True) or {}
    except (OSError, ValueError) as e:
        logger.warning(f'Failed to read disk cache {EDITIONS_FILE}: {e}')
        disk, stamps = ({}, {})
    for k in disk.keys() - stamps.keys():
        stamps[k] = now_ts - random.uniform(0, 3600)
    disk[appid], stamps[appid] = (data, now_ts)
    for old in [k for k in disk if now_ts - float(stamps.get(k) or 0) > 86400]:
        disk.pop(old, None)
        stamps.pop(old, None)
    write(cache_dir / EDITIONS_FILE, disk)
    write(cache_dir / EDITIONS_STAMPS, stamps)
def flush_all() -> None:
    global _timer
    with _lock:
        if _timer is not None:
            _timer.cancel()
    _flush_dirty()
    with _lock:
        if _timer is not None:
            _timer.cancel()
            _timer = None
def forget_all() -> None:
    global _timer
    flush_all()
    with _lock:
        _files.clear()
        _timer = None
atexit.register(flush_all)