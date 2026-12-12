# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/core/region_utils.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from __future__ import annotations
import re
DEFAULT_REGION = 'RU'
_REGION_RULES: list[tuple[str, str]] = [('\\b(cis|снг)\\b', 'CIS'), ('казах|\\bkz\\b', 'KZ'), ('украин|\\bua\\b', 'UA'), ('турц|\\btr\\b', 'TR'), ('аргентин|\\bar\\b', 'AR'), ('беларус|\\(by\\)|\\[by\\b|by\\s*/', 'BY'), ('росси|\\(ru\\)|\\[ru\\b|ru\\s*/', 'RU'), ('\\bglobal\\b|весь\\s+мир', 'GLOBAL')]
def infer_region_from_text(text: str) -> str:
    if not text or not str(text).strip():
        return DEFAULT_REGION
    else:
        lowered = str(text).lower()
        for pattern, code in _REGION_RULES:
            if re.search(pattern, lowered, re.IGNORECASE):
                return code
        return DEFAULT_REGION