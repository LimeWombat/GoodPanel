# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/core/ggsel_pace.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import hashlib
import os
import time
from typing import Dict, List, Optional, Sequence, Tuple
from app.core.shared_transport import RequestGate
MIN_INTERVAL = float(os.environ.get('GGSEL_MIN_REQUEST_INTERVAL', '0.5'))
OFFICE_MIN_INTERVAL = float(os.environ.get('GGSEL_OFFICE_MIN_REQUEST_INTERVAL', '1.2'))
RATE_LIMIT_FALLBACK_SECONDS = 5.0
BACKOFF_STEPS: Tuple[float, ...] = (300.0, 600.0, 1800.0)
_gates: Dict[str, RequestGate] = {}
class GGselRateLimited(RuntimeError):
    pass
def cabinet_key(api_key: str, cookies: str) -> str:
    secret = (api_key or '').strip() or (cookies or '').strip()
    return hashlib.sha256(secret.encode()).hexdigest()[:16] if secret else 'anonymous'
def gate_for(api_key: str, cookies: str) -> RequestGate:
    key = cabinet_key(api_key, cookies)
    gate = _gates.get(key)
    if gate is None:
        gate = _gates[key] = RequestGate(min_interval=MIN_INTERVAL)
    return gate
def office_gate_for(api_key: str, cookies: str) -> RequestGate:
    key = 'office:' + cabinet_key(api_key, cookies)
    gate = _gates.get(key)
    if gate is None:
        gate = _gates[key] = RequestGate(min_interval=OFFICE_MIN_INTERVAL)
    return gate
def reset() -> None:
    _gates.clear()
class PollSchedule:
    def __init__(self, interval: float, steps: Sequence[float]=BACKOFF_STEPS):
        self.interval = interval
        self.steps = tuple(steps)
        self._next = {}
        self._level = {}
        self._last = {}
    def wait_left(self, key: int, now: Optional[float]=None) -> float:
        now = time.monotonic() if now is None else now
        return max(0.0, self._next.get(key, 0.0) - now)
    def due(self, key: int, now: Optional[float]=None) -> bool:
        return self.wait_left(key, now) <= 0
    def polled(self, key: int, now: Optional[float]=None, interval: Optional[float]=None) -> None:
        now = time.monotonic() if now is None else now
        self._level.pop(key, None)
        self._last[key] = now
        self._next[key] = now + (self.interval if interval is None else interval)
    def failed(self, key: int, now: Optional[float]=None, interval: Optional[float]=None) -> None:
        now = time.monotonic() if now is None else now
        self._last[key] = now
        self._next[key] = now + (self.interval if interval is None else interval)
    def hurry(self, key: int, min_gap: float, now: Optional[float]=None) -> bool:
        now = time.monotonic() if now is None else now
        if self.backing_off(key):
            return False
        else:
            due_at = max(now, self._last.get(key, float('-inf')) + min_gap)
            if due_at >= self._next.get(key, 0.0):
                return False
            else:
                self._next[key] = due_at
                return True
    def rate_limited(self, key: int, now: Optional[float]=None) -> float:
        now = time.monotonic() if now is None else now
        level = self._level.get(key, 0)
        pause = self.steps[min(level, len(self.steps) - 1)]
        self._level[key] = level + 1
        self._last[key] = now
        self._next[key] = now + pause
        return pause
    def backing_off(self, key: int) -> bool:
        return self._level.get(key, 0) > 0
    def keys(self) -> List[int]:
        return list(self._next)
    def reset(self) -> None:
        self._next.clear()
        self._level.clear()
        self._last.clear()