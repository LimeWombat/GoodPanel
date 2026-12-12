# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/core/totp.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import base64
import hashlib
import hmac
import json
import secrets
import struct
import time
from typing import Dict, Optional
from urllib.parse import quote
STEP_S = 30
DIGITS = 6
DRIFT_STEPS = 1
_used: Dict[int, int] = {}
def new_secret() -> str:
    return base64.b32encode(secrets.token_bytes(20)).decode().rstrip('=')
def _code(secret: str, counter: int) -> str:
    key = base64.b32decode(secret + '=' * (-len(secret) % 8), casefold=True)
    digest = hmac.new(key, struct.pack('>Q', counter), hashlib.sha1).digest()
    offset = digest[(-1)] & 15
    number = struct.unpack('>I', digest[offset:offset + 4])[0] & 2147483647
    return str(number % 10 ** DIGITS).zfill(DIGITS)
def matching_step(secret: str, code: str, now: Optional[float]=None) -> Optional[int]:
    code = ''.join((ch for ch in str(code or '') if ch.isdigit()))
    if len(code) != DIGITS:
        return
    else:
        step = int((time.time() if now is None else now) // STEP_S)
        for counter in range(step - DRIFT_STEPS, step + DRIFT_STEPS + 1):
            if hmac.compare_digest(_code(secret, counter), code):
                return counter
        return
def verify_once(user_id: int, secret: str, code: str, now: Optional[float]=None) -> bool:
    counter = matching_step(secret, code, now)
    if counter is None or counter <= _used.get(user_id, (-1)):
        return False
    else:
        _used[user_id] = counter
        return True
def uri(secret: str, account: str, issuer: str='Sellerist') -> str:
    label = f'{quote(issuer)}:{quote(account)}'
    return f'otpauth://totp/{label}?secret={secret}&issuer={quote(issuer)}&digits={DIGITS}&period={STEP_S}'
BACKUP_COUNT = 8
_BACKUP_ALPHABET = 'ABCDEFGHJKLMNPQRSTUVWXYZ23456789'
BACKUP_LEN = 10
def _norm_backup(code: str) -> str:
    return ''.join((ch for ch in str(code or '').upper() if ch.isalnum()))
def _hash_backup(code: str) -> str:
    return hashlib.sha256(_norm_backup(code).encode()).hexdigest()
def new_backup_codes() -> list[str]:
    codes = []
    for _ in range(BACKUP_COUNT):
        raw = ''.join((secrets.choice(_BACKUP_ALPHABET) for _ in range(BACKUP_LEN)))
        codes.append(f'{raw[:5]}-{raw[5:]}')
    return codes
def hash_backup_codes(codes: list[str]) -> str:
    return json.dumps([_hash_backup(c) for c in codes])
def looks_like_backup(code: str) -> bool:
    return len(_norm_backup(code)) == BACKUP_LEN
def use_backup_code(stored: str | None, code: str) -> str | None:
    if not stored or not looks_like_backup(code):
        return None
    else:
        try:
            hashes = list(json.loads(stored))
        except ValueError:
            return None
        given = _hash_backup(code)
        left = [h for h in hashes if not hmac.compare_digest(h, given)]
        if len(left) == len(hashes):
            return
        else:
            return json.dumps(left)
def backup_left(stored: str | None) -> int:
    try:
        return len(json.loads(stored)) if stored else 0
    except ValueError:
        return 0