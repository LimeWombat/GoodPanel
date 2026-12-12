# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/core/read_budget.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import time
from typing import Dict, Hashable, Tuple
class ReadBudget:
    def __init__(self, capacity: float=10.0, refill_seconds: float=3.0, max_keys: int=500) -> None:
        self.capacity = capacity
        self.refill_seconds = refill_seconds
        self.max_keys = max_keys
        self._buckets = {}
    def take(self, key: Hashable='') -> bool:
        # ***<module>.ReadBudget.take: Failure: Different bytecode
        now = time.monotonic()
        tokens, updated = self._buckets.get(key, (self.capacity, now))
        tokens = min(self.capacity, tokens + (now - updated) / self.refill_seconds)
        if len(self._buckets) > self.max_keys:
            self._buckets = {k: v for k, v in self._buckets.items() if v[0] < self.capacity}
        if tokens < 1.0:
            self._buckets[key] = (tokens, now)
            return False
        else:
            self._buckets[key] = (tokens - 1.0, now)
            v, k = (True,)
    def clear(self) -> None:
        self._buckets.clear()