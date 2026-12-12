# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/plugins/smm_variant_text.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from __future__ import annotations
import re
from decimal import Decimal
from typing import Any, Optional, Tuple
_PRICE_SUFFIX_RE = re.compile('\\s*\\(\\s*[+\\-]?\\s*\\d+(?:[.,]\\d+)?\\s*(?:₽|rub|usd|eur|\\$|€)\\s*\\)', re.IGNORECASE)
def norm_text(text: Any) -> str:
    if text is None:
        return ''
    else:
        cleaned = str(text).replace('&amp;', '&').replace('&', '+')
        return re.sub('\\s+', ' ', cleaned.strip().lower())
_CURRENCY = {'₽': 'rub', 'rub': 'rub', 'usd': 'usd', '$': 'usd', 'eur': 'eur', '€': 'eur'}
_VALUE_KEYS: Tuple[str, ...] = ('user_data', 'variant', 'variant_title', 'value')
def suffix_amount(text: Any) -> Optional[Tuple[Decimal, str]]:
    m = _PRICE_SUFFIX_RE.search(str(text or ''))
    if m is None:
        return
    else:
        parts = re.search('([+\\-]?)\\s*(\\d+(?:[.,]\\d+)?)\\s*(\\S+?)\\s*\\)', m.group(0))
        if parts is None:
            return
        else:
            value = Decimal(parts.group(2).replace(',', '.'))
            return (-value if parts.group(1) == '-' else value, _CURRENCY.get(parts.group(3).lower(), parts.group(3).lower()))
def clean_variant_text(text: Any) -> str:
    raw = str(text or '')
    stripped = _PRICE_SUFFIX_RE.sub('', raw).strip()
    return norm_text(stripped)