# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/funpay_listing/buyer_fields.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import re
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple
_PROBE = {'player_id': '1', 'zone_id': '2'}
_LABEL_RU = (('platform', 'Платформа'), ('region', 'Регион'), ('character_name', 'Имя персонажа'), ('role_name', 'Имя персонажа'), ('name', 'Имя'))
_LABEL_WORDS = (('platform', 'platform|платформ'), ('region', 'region|регион'), ('character', 'character|персонаж|ник|имя|name'), ('role', 'role|роль|персонаж|ник|имя|name'), ('name', 'name|имя|ник'))
def label_ru(field: Mapping[str, Any]) -> str:
    key = str(field.get('key') or '').lower()
    for part, ru in _LABEL_RU:
        if part in key:
            return ru
    return str(field.get('label') or key)
def label_en(field: Mapping[str, Any]) -> str:
    return str(field.get('label') or field.get('key') or '')
def _label_regex(field: Mapping[str, Any]) -> str:
    key = str(field.get('key') or '').lower()
    words = [re.escape(str(field.get('label') or '').strip().lower())] if field.get('label') else []
    words.append(re.escape(label_ru(field).lower()))
    for part, rx in _LABEL_WORDS:
        if part in key:
            words.append(rx)
    return '|'.join((w for w in words if w))
def extra_fields_for(category_id: str) -> List[Dict[str, Any]]:
    from app.services.topup_buyer_fields import TopupBuyerFields
    fields = TopupBuyerFields.get_category_fields(category_id)
    if not fields:
        return []
    else:
        filled = TopupBuyerFields.normalize_topup_fields(category_id, dict(_PROBE))
        out = []
        for f in fields:
            key = f.get('key')
            if not key or filled.get(key):
                continue
            else:
                if re.search('password|пароль|email|login|логин', f"{key} {f.get('label') or ''}", re.I):
                    continue
                else:
                    out.append({'key': key, 'label': f.get('label') or key, 'type': f.get('type') or 'text', 'options': [{'label': str(o.get('label') or o.get('value')), 'value': str(o.get('value') or o.get('label'))} for o in f.get('options') or []]})
        return out
def ask_label(field: Mapping[str, Any]) -> str:
    opts = [str(o.get('label')) for o in field.get('options') or [] if o.get('label')]
    name = label_ru(field)
    if opts and len(opts) <= 8:
        return f"{name} ({' / '.join(opts)})"
    else:
        return name
def example_line(field: Mapping[str, Any]) -> str:
    opts = field.get('options') or []
    sample = str(opts[0]['label']) if opts else 'Ivan'
    return f'{label_ru(field)}: {sample}'
def _match_option(raw: str, options: Sequence[Mapping[str, str]]) -> Optional[str]:
    low = raw.strip().lower()
    if not low:
        return
    else:
        for o in options:
            if low in [str(o['label']).lower(), str(o['value']).lower()]:
                return str(o['value'])
        hits = [o for o in options if str(o['label']).lower() in low or low in str(o['label']).lower()]
        return str(hits[0]['value']) if len(hits) == 1 else None
def _from_text(field: Mapping[str, Any], text: str) -> Optional[str]:
    options = field.get('options') or []
    labeled = re.search(f'(?im)(?:^|[\\n,;])\\s*(?:{_label_regex(field)})[^\\n:=\\-–]*[:=\\-–]\\s*([^\\n,;]+)', text)
    if labeled:
        raw = labeled.group(1).strip().strip('\"\'«»')
        if field.get('type') == 'select':
            return _match_option(raw, options)
        else:
            return raw or None
    else:
        if field.get('type') == 'select':
            for o in sorted(options, key=lambda x: -len(str(x['label']))):
                if re.search(f"(?<!\\w){re.escape(str(o['label']))}(?!\\w)", text, re.I):
                    return str(o['value'])
        return None
def parse_extras(extras: Sequence[Mapping[str, Any]], messages: Sequence[str]) -> Tuple[Dict[str, str], List[Mapping[str, Any]]]:
    texts = [m for m in reversed([(m or '').strip() for m in messages]) if m]
    values = {}
    for f in extras:
        for text in texts:
            val = _from_text(f, text)
            if val:
                values[str(f['key'])] = val
                break
    return (values, [f for f in extras if str(f['key']) not in values])