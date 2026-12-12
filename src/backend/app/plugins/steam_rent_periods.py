# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/plugins/steam_rent_periods.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from __future__ import annotations
import re
from typing import Any, Optional
CMD_TIME = '!время'
CMD_EXTEND = '!продлить'
CMD_STOCK = '!наличие'
CMD_CODE = '!код'
_UNIT = re.compile('(\\d{1,4})\\s*(час(?:а|ов)?|ч|hours?|h|дн(?:я|ей)|день|сут(?:ки|ок)|days?|d|недел[яиь]|weeks?)(?![а-яёa-z])', re.IGNORECASE)
def parse_hours(text: str) -> Optional[int]:
    m = _UNIT.search(text or '')
    if not m:
        return
    else:
        n, unit = (int(m.group(1)), m.group(2).lower())
        if unit.startswith(('недел', 'week')):
            return n * 168
        else:
            if unit.startswith(('д', 'сут', 'day')) or unit == 'd':
                return n * 24
            else:
                return n
def flag(value: Any, default: bool=False) -> bool:
    if value is None or (isinstance(value, str) and (not value.strip())):
        return default
    else:
        if isinstance(value, bool):
            return value
        else:
            return str(value).strip().lower() in ['1', 'true', 'yes', 'on', 'да']