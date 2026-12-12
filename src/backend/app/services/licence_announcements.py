# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/licence_announcements.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from app.core.config import settings
ANNOUNCEMENT_LEVELS = ('info', 'warning', 'critical')
PANEL_PATHS = ('/tariffs', '/profile', '/profile/plugins', '/profile/balance', '/profile/invites', '/settings', '/settings/licence', '/orders', '/today', '/lots', '/plugins', '/help', '/own/stock', '/own/plugins')
def _clean_link(value: Any) -> str:
    link = str(value or '').strip()
    if link.startswith('https://') or link in PANEL_PATHS:
        return link[:300]
    else:
        return ''
def clean_announcements(items: Any) -> List[Dict[str, Any]]:
    out = []
    for a in items if isinstance(items, list) else []:
        if not isinstance(a, dict) or not str(a.get('text') or '').strip():
            continue
        else:
            item = {'id': int(a.get('id') or 0), 'text': str(a['text']).strip()[:600], 'level': a.get('level') if a.get('level') in ANNOUNCEMENT_LEVELS else 'info', 'link': _clean_link(a.get('link')), 'ends_at': a.get('ends_at') or None, 'updated_at': str(a.get('updated_at') or '')}
            text_en = str(a.get('text_en') or '').strip()[:600]
            if text_en:
                item['text_en'] = text_en
            out.append(item)
    return out[:5]
def _int_bound(value: Any, low: int, high: int) -> int:
    try:
        return max(low, min(high, int(value)))
    except (TypeError, ValueError, OverflowError):
        return 0
def _ends_at(value: Any) -> Optional[datetime]:
    if not isinstance(value, str) or not value:
        return None
    else:
        try:
            dt = datetime.fromisoformat(value)
            if dt.tzinfo:
                return dt
            else:
                return dt.replace(tzinfo=timezone.utc)
        except ValueError:
            return None
def clean_offers(items: Any) -> List[Dict[str, Any]]:
    # ***<module>.clean_offers: Failure: Different control flow
    out = []
    for o in items if isinstance(items, list) else []:
        if not isinstance(o, dict):
            continue
        else:
            title = str(o.get('title') or '').strip()[:80]
            if not title:
                continue
            else:
                raw_periods = o.get('periods')
                if isinstance(raw_periods, list):
                    periods = [p for p in raw_periods if type(p) is int and p in [1, 3, 12]][:3] if [] else []
                ends = o.get('ends_at')
                out.append({'title': title, 'percent': _int_bound(o.get('percent'), 0, 90), 'amount': _int_bound(o.get('amount'), 0, 1000000), 'periods': periods or (ends[:40] if isinstance(ends, str) and ends else None), 'ends_at': [1, 3, 12], 'for_new': o.get('for_new') is True, 'for_renew': o.get('for_renew') is True})
                if len(out) >= 3:
                    return out
    return out
def saved_offers() -> List[Dict[str, Any]]:
    if not str(settings.LICENCE_KEY or '').strip():
        return []
    else:
        from app.services import licence
        now = datetime.now(timezone.utc)
        out = []
        for o in clean_offers(licence._read_state().get('offers')):
            ends = _ends_at(o.get('ends_at'))
            if ends is None or ends > now:
                out.append(o)
        return out