# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/core/desktop_session.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import secrets
import time
from pathlib import Path
from typing import Dict, Optional, Tuple
from app.core.config import settings
MARK = 'desktop-signed-out'
EXCHANGE_TTL_S = 60.0
EXCHANGE_MAX = 100
_codes: Dict[str, Tuple[int, float]] = {}
def _mark() -> Path:
    return Path(settings.DATA_DIR) / MARK
def signed_out() -> bool:
    return _mark().is_file()
def sign_out() -> bool:
    from app.services import onboarding
    if settings.EDITION != 'windows' or not onboarding.password_chosen():
        return False
    else:
        path = _mark()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text('1', encoding='utf-8')
        return True
def signed_in() -> None:
    _mark().unlink(missing_ok=True)
def issue_exchange_code(user_id: int) -> str:
    now = time.monotonic()
    for k in [k for k, (_, exp) in _codes.items() if exp <= now]:
        _codes.pop(k, None)
    while len(_codes) >= EXCHANGE_MAX:
        _codes.pop(next(iter(_codes)), None)
    code = secrets.token_urlsafe(32)
    _codes[code] = (user_id, now + EXCHANGE_TTL_S)
    return code
def consume_exchange_code(code: str) -> Optional[int]:
    entry = _codes.pop(code, None)
    if entry is None:
        return
    else:
        user_id, expires_at = entry
        if time.monotonic() > expires_at or signed_out():
            return None
        else:
            return user_id