# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/connectors/boost_supplier_numbers.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from __future__ import annotations
import math
from typing import Any
def _num(value: Any, default: float=0.0) -> float:
    if value in (None, '') or isinstance(value, bool):
        return default
    else:
        try:
            parsed = float(value)
        except (TypeError, ValueError, OverflowError):
            return default
        if math.isfinite(parsed):
            return parsed
        else:
            return default
def _nonneg_int(value: Any, default: int=0) -> int:
    if value in (None, '') or isinstance(value, bool):
        return max(0, default)
    else:
        try:
            parsed = float(value)
        except (TypeError, ValueError, OverflowError):
            return max(0, default)
        if math.isfinite(parsed):
            return max(0, int(parsed))
        else:
            return max(0, default)