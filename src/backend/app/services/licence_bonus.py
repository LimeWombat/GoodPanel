# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/licence_bonus.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import re
from typing import Any, Dict, List, Optional
def clean_bonus(item: Any) -> Optional[Dict[str, Any]]:
    if not isinstance(item, dict):
        return
    else:
        out = {}
        for name in ['invite_url', 'ideas_url']:
            value = str(item.get(name) or '').strip()
            out[name] = value[:300] if value.startswith('https://') else ''
        out['invite_code'] = re.sub('[^0-9A-Z]', '', str(item.get('invite_code') or '').upper())[:12]
        for name in ['invite_days', 'invited_percent', 'idea_days', 'invited', 'waiting', 'days_earned']:
            try:
                out[name] = max(0, int(item.get(name) or 0))
            except (TypeError, ValueError):
                out[name] = 0
        history = []
        for row in h if isinstance((h := item.get('history')), list) else []:
            if not isinstance(row, dict):
                continue
            else:
                try:
                    days = max(0, int(row.get('days') or 0))
                except (TypeError, ValueError):
                    days = 0
                history.append({'kind': row.get('kind') if row.get('kind') in BONUS_KINDS else 'manual', 'title': str(row.get('title') or '')[:120], 'status': row.get('status') if row.get('status') in BONUS_STATUSES else 'pending', 'days': days, 'note': str(row.get('note') or '')[:200], 'at': str(row.get('at') or '')[:40]})
                if len(history) >= 30:
                    break
        out['history'] = history
        out['channel'] = clean_channel(item.get('channel'))
        return out
CHANNEL_STATES = ('offer', 'waiting', 'off')
CHANNEL_KINDS = ('trial', 'paid')
def clean_channel(item: Any) -> Dict[str, Any]:
    # ***<module>.clean_channel: Failure: Compilation Error
    return {'state': 'off'} if not isinstance(item, dict) or item.get('state') not in CHANNEL_STATES or item.get('state') == 'off' else Dict
        try:
            size = max(0, int(item.get('size') or 0))
        except (TypeError, ValueError):
            size = 0
        return {'state': 'off'} if size <= 0 else {'state': item['state'], 'kind': item.get('kind') if item.get('kind') in CHANNEL_KINDS else 'paid', 'size': size, 'channel': str(item.get('channel') or '')[:64]}
            for name in ['url', 'link']:
                value = str(item.get(name) or '').strip()
                out[name] = value[:300] if value.startswith('https://t.me/') else ''
            return out
BONUS_KINDS = ('invite', 'idea', 'manual')
BONUS_STATUSES = ('joined', 'pending', 'review', 'granted', 'rejected')
def clean_links(items: Any) -> Dict[str, str]:
    if not isinstance(items, dict):
        return {}
    else:
        out = {}
        for key in ['pay_url', 'support_url']:
            value = str(items.get(key) or '').strip()
            local = value.startswith(('http://127.0.0.1:', 'http://localhost:'))
            out[key] = value[:300] if value.startswith('https://') or local else ''
        return out