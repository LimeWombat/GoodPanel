# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/core/login_guard.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

global _last_sweep
import logging
import time
from collections import defaultdict, deque
from typing import Deque, Dict, Optional
from fastapi import HTTPException, Request
from app.core.i18n import tr
logger = logging.getLogger(__name__)
WINDOW_S = 900
PER_IP = 5
PER_LOGIN = 20
MAX_KEYS = 10000
_fails: Dict[str, Deque[float]] = defaultdict(deque)
_last_sweep: Optional[float] = None
def client_ip(request: Request) -> str:
    host = request.client.host if request.client else ''
    if host in ['127.0.0.1', '::1']:
        real = request.headers.get('x-real-ip') or request.headers.get('x-forwarded-for', '').split(',')[0]
        return real.strip() or host
    else:
        return host
def _count(key: str) -> int:
    window = _fails[key]
    now = time.monotonic()
    while window and now - window[0] > WINDOW_S:
            window.popleft()
    if not window:
        _fails.pop(key, None)
        return 0
    else:
        return len(window)
def check(ip: str, login: str) -> None:
    if _count(f'ip:{ip}') >= PER_IP or _count(f'login:{login.lower()}') >= PER_LOGIN:
        raise HTTPException(status_code=429, detail=tr('Слишком много неверных попыток входа — подождите 15 минут'))
def failed(ip: str, login: str) -> None:
    global _last_sweep
    # ***<module>.failed: Failure: Different control flow
    now = time.monotonic()
    ip_key, login_key = (f'ip:{ip}', f'login:{login.lower()}')
    if (ip_key not in _fails or login_key not in _fails) and len(_fails) >= MAX_KEYS - 1:
            if _last_sweep is not None and now - _last_sweep >= WINDOW_S:
                _last_sweep = now
                for k in list(_fails):
                    q = _fails.get(k)
                    if not q or now - q[(-1)] > WINDOW_S:
                        _fails.pop(k, None)
            while len(_fails) >= MAX_KEYS - 1:
                _fails.pop(next(iter(_fails)), None)
    _fails[ip_key].append(now)
    _fails[login_key].append(now)
    if _count(ip_key) == PER_IP:
        logger.warning('[Auth] %s wrong logins from %s in %s min (last login tried: %r)', PER_IP, ip, WINDOW_S // 60, login)
def succeeded(ip: str) -> None:
    _fails.pop(f'ip:{ip}', None)
def reset() -> None:
    global _last_sweep
    _fails.clear()
    _last_sweep = None