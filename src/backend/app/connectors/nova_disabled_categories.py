# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/connectors/nova_disabled_categories.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import time
from typing import Any, Callable, Dict, Optional
PAUSE = 21600.0
WARN_EVERY = 86400.0
MAX_TRACKED = 200
_paused_until: Dict[str, float] = {}
_last_warned: Dict[str, float] = {}
def reset() -> None:
    _paused_until.clear()
    _last_warned.clear()
def tracked_count() -> int:
    return len(_paused_until)
def mark(category_id: str, now: Optional[float]=None) -> None:
    now = time.time() if now is None else now
    _paused_until[category_id] = now + PAUSE
    while len(_paused_until) > MAX_TRACKED:
        oldest = min(_paused_until, key=_paused_until.__getitem__)
        _paused_until.pop(oldest, None)
        _last_warned.pop(oldest, None)
def blocked(category_id: str, now: Optional[float]=None) -> bool:
    until = _paused_until.get(category_id)
    return until is not None and until > (time.time() if now is None else now)
def note_http_error(log: Any, category_id: str, status: int, text: str, now: Optional[float]=None) -> None:
    message = f'[NovaGifts] get_giftcard_offers({category_id}) HTTP {status}: {text}'
    if status != 404 or 'disabled category' not in (text or '').lower():
        log.warning(message)
        return
    else:
        now = time.time() if now is None else now
        mark(category_id, now)
        last = _last_warned.get(category_id)
        if last is None or now - last >= WARN_EVERY:
            _last_warned[category_id] = now
            log.warning(message + f' (not asked again for {int(PAUSE // 3600)} h)')
def stale(read_disk: Callable[..., Any], category_id: str) -> Optional[Dict[str, Any]]:
    disk = read_disk('giftcard_offers.json', ignore_expiry=True)
    if disk and isinstance(disk, dict) and (category_id in disk):
        return {'ok': True, 'offers': disk[category_id], 'cached': True, 'disabled': blocked(category_id)}
    else:
        return None
def paused_answer(read_disk: Callable[..., Any], category_id: str) -> Dict[str, Any]:
    return stale(read_disk, category_id) or {'ok': False, 'error': 'category switched off by Nova (404), not asked', 'status_code': 404, 'disabled': True, 'offers': []}