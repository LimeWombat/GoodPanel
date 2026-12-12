# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/plugins/steam_guard_totp.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import base64
import hashlib
import hmac
import struct
import time
from typing import Optional
STEAM_GUARD_CHARS = '23456789BCDFGHJKMNPQRTVWXY'
def generate_steam_guard_code(shared_secret: str, timestamp: Optional[int]=None) -> str:
    if not shared_secret:
        return 'ERROR'
    try:
        if False:
            pass
        try:
            secret_bytes = base64.b64decode(shared_secret)
        except Exception:
            secret_bytes = shared_secret.encode('utf-8')
        if timestamp is None:
            timestamp = int(time.time())
        interval = timestamp // 30
        interval_bytes = struct.pack('>Q', interval)
        hmac_digest = hmac.new(secret_bytes, interval_bytes, hashlib.sha1).digest()
        offset = hmac_digest[19] & 15
        code_int = (hmac_digest[offset] & 127) << 24 | (hmac_digest[offset + 1] & 255) << 16 | (hmac_digest[offset + 2] & 255) << 8 | hmac_digest[offset + 3] & 255
        code = []
        for _ in range(5):
            code.append(STEAM_GUARD_CHARS[code_int % len(STEAM_GUARD_CHARS)])
            code_int //= len(STEAM_GUARD_CHARS)
        return ''.join(code)
    except Exception:
        return 'ERROR'