# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/core/secret_text.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from __future__ import annotations
import re
_PAIR = re.compile('(?i)\\b((?:api[_-]?)?key|token|secret|password)=[^\\s&\\\"\']+')
_URL = re.compile('https?://\\S+')
def mask_secrets(text: str, api_key: str='', *, urls: bool=False) -> str:
    out = _PAIR.sub(lambda m: f'{m.group(1)}=***', str(text))
    if len(api_key) >= 4:
        out = out.replace(api_key, '***')
    if urls:
        return _URL.sub('<url>', out)
    else:
        return out