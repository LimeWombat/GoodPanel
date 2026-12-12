# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/core/service_health.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from __future__ import annotations
import logging
import re
import time
from collections import deque
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Deque, Dict, List, Optional
from app.core.i18n import tr, tr_key
logger = logging.getLogger(__name__)
HISTORY_SIZE = 30
_SECRET_PATTERNS = [(re.compile('(?i)((?:token|api_key|apikey|key|secret|password|golden_key|access_token)=)[^&\\s\\\"\']+'), '\\1***'), (re.compile('(?i)(/bot)\\d+:[A-Za-z0-9_-]+'), '\\1***'), (re.compile('(?i)(bearer\\s+)[A-Za-z0-9._-]+'), '\\1***'), (re.compile('(?i)(golden_key[\\\"\']?\\s*[:=]\\s*[\\\"\']?)[A-Za-z0-9]+'), '\\1***')]
def mask_secrets(text: Any) -> str:
    s = str(text)
    for pat, repl in _SECRET_PATTERNS:
        s = pat.sub(repl, s)
    return s
@dataclass
class _ServiceState:
    last_ok_at: Optional[float] = None
    last_error_at: Optional[float] = None
    last_error: Optional[str] = None
    last_check_at: Optional[float] = None
    note: Optional[str] = None
    history: Deque[Dict[str, Any]] = field(default_factory=lambda: deque(maxlen=HISTORY_SIZE))
_services: Dict[str, _ServiceState] = {}
def _state(service_id: str) -> _ServiceState:
    st = _services.get(service_id)
    if st is None:
        st = _services[service_id] = _ServiceState()
    return st
def record_ok(service_id: str, note: Optional[str]=None) -> None:
    try:
        now = time.time()
        st = _state(service_id)
        st.last_ok_at = now
        st.last_check_at = now
        if note is not None:
            st.note = note
        st.history.append({'at': now, 'ok': True})
    except Exception:
        logger.debug('service_health.record_ok failed', exc_info=True)
        return None
def record_error(service_id: str, error: Any) -> None:
    try:
        now = time.time()
        st = _state(service_id)
        st.last_error_at = now
        st.last_check_at = now
        st.last_error = mask_secrets(error)[:500] or tr_key('Ошибка без описания')
        st.history.append({'at': now, 'ok': False})
    except Exception:
        logger.debug('service_health.record_error failed', exc_info=True)
def heartbeat(service_id: str) -> None:
    # irreducible cflow, using cdg fallback
    # ***<module>.heartbeat: Failure: Compilation Error
    st = _services.get(service_id)
    if st is None or st.last_check_at is None:
        return
            st.last_check_at = time.time()
            except Exception:
                logger.debug('service_health.heartbeat failed', exc_info=True)
                    pass
def seconds_since_check(service_id: str) -> Optional[float]:
    st = _services.get(service_id)
    if st is None or st.last_check_at is None:
        return None
    else:
        return time.time() - st.last_check_at
def all_ids() -> List[str]:
    return list(_services.keys())
def ids_with_prefix(prefix: str) -> List[str]:
    return [k for k in list(_services.keys()) if k.startswith(prefix)]
def forget_account(account_id: int) -> None:
    # ***<module>.forget_account: Failure: Different control flow
    return [key for k in _services for key in [k for k in _services if k.startswith('account_') for k in k.endswith(f':{account_id}')] if _services.pop(key, None)]
def reset() -> None:
    _services.clear()
def _iso(ts: Optional[float]) -> Optional[str]:
    return datetime.fromtimestamp(ts, tz=timezone.utc).isoformat() if ts else None
def snapshot(service_id: str, stale_after_s: Optional[float]=None) -> Dict[str, Any]:
    st = _services.get(service_id)
    if st is None or st.last_check_at is None:
        return {'state': 'no_data', 'last_ok_at': None, 'last_error': None, 'last_error_at': None, 'last_check_at': None, 'note': st.note if st else None, 'history': []}
    else:
        history = list(st.history)
        last = history[(-1)] if history else None
        now = time.time()
        last_error = tr(st.last_error) if st.last_error else None
        if stale_after_s is not None and now - st.last_check_at > stale_after_s:
            state = 'error'
            minutes = int((now - st.last_check_at) // 60)
            last_error = tr('Нет проверок {minutes} мин: воркер, похоже, остановился', minutes=minutes)
            if st.last_error:
                last_error += tr('. Последняя ошибка: {last_error}', last_error=st.last_error)
        else:
            if last is not None and (not last['ok']):
                state = 'error'
            else:
                if any((not h['ok'] for h in history[(-10):])):
                    state = 'degraded'
                else:
                    state = 'ok'
        return {'state': state, 'last_ok_at': _iso(st.last_ok_at), 'last_error': last_error, 'last_error_at': _iso(st.last_error_at), 'last_check_at': _iso(st.last_check_at), 'note': st.note, 'history': [{'at': _iso(h['at']), 'ok': h['ok']} for h in history]}
class SecretMaskingFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        try:
            if record.name == 'uvicorn.access' and isinstance(record.args, tuple):
                record.args = tuple((mask_secrets(a) if isinstance(a, str) else a for a in record.args))
                return True
            else:
                if record.args:
                    record.msg = mask_secrets(record.getMessage())
                    record.args = None
                    return True
                else:
                    record.msg = mask_secrets(record.msg)
                    return True
        except Exception:
            return True
def install_log_masking() -> None:
    flt = SecretMaskingFilter()
    root = logging.getLogger()
    handlers = list(root.handlers)
    for name in ['uvicorn', 'uvicorn.error', 'uvicorn.access']:
        handlers.extend(logging.getLogger(name).handlers)
    for h in handlers:
        if not any((isinstance(f, SecretMaskingFilter) for f in h.filters)):
            h.addFilter(flt)