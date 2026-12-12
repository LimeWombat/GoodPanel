# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/connectors/nova_topup_fallback.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import logging
import time
from typing import Any, Callable, Dict, Optional
logger = logging.getLogger(__name__)
GONE_TTL = 21600.0
_MARK = 'unknown or unavailable category'
_gone: Dict[str, float] = {}
def is_gone_reply(status_code: int, text: str) -> bool:
    return status_code == 404 and _MARK in (text or '').lower()
def gone_answer(category_id: str) -> Dict[str, Any]:
    return {'ok': True, 'gone': True, 'category_id': category_id, 'name': category_id, 'offers': [], 'fields': None, '_cached_at': time.time()}
def mark_gone(category_id: str, text: str) -> Dict[str, Any]:
    _gone[category_id] = time.monotonic()
    logger.warning('[NovaGifts] top-up category %s is gone at Nova (404), its lots are treated as out of stock; next check in %d h: %s', category_id, GONE_TTL // 3600, (text or '')[:200])
    return gone_answer(category_id)
def cached_gone(category_id: str) -> Optional[Dict[str, Any]]:
    at = _gone.get(category_id)
    if at is None:
        return
    else:
        if time.monotonic() - at >= GONE_TTL:
            _gone.pop(category_id, None)
            return
        else:
            return gone_answer(category_id)
def forget(category_id: str) -> None:
    _gone.pop(category_id, None)
def stale_answer(read_disk: Callable[..., Any], category_id: str) -> Optional[Dict[str, Any]]:
    stale_disk = read_disk('mobile_topup_offers.json', ignore_expiry=True)
    disk_fields = read_disk('mobile_topup_fields.json', ignore_expiry=True) or {}
    if not (stale_disk and isinstance(stale_disk, dict) and (category_id in stale_disk)):
        return None
    else:
        f_meta = disk_fields.get(category_id, {}) if isinstance(disk_fields, dict) else {}
        return {'ok': True, 'category_id': category_id, 'name': f_meta.get('name') or category_id, 'offers': stale_disk[category_id], 'fields': f_meta.get('fields'), 'note': f_meta.get('note'), 'imageurl': f_meta.get('imageurl'), 'cached': True}