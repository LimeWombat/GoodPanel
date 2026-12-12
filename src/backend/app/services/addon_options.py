# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/addon_options.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from __future__ import annotations
import json
import re
from typing import Any, Dict, Iterable, List, Optional
from app.core.i18n import tr
PACKAGE_TITLE = 'Выберите пакет доната / валюты:'
ADDON_TITLE = '➕ Добавить к заказу (на тот же аккаунт):'
ADDON_COMMENT = 'Отметьте всё, что хотите докупить: зачислим на тот же аккаунт вместе с основным пакетом'
ADDON_FIELD = 'addon_offer_id'
NO_ADDON_RU = 'Ничего не добавлять'
NO_ADDON_EN = 'Nothing to add'
def _norm(text: Any) -> str:
    cleaned = str(text or '').replace('&amp;', '&').replace('&', '+')
    return ' '.join(cleaned.split()).lower()
def load_options(custom_options: Any) -> List[Dict[str, Any]]:
    if isinstance(custom_options, str):
        try:
            custom_options = json.loads(custom_options or '[]')
        except (TypeError, ValueError):
            return []
    if isinstance(custom_options, list):
        return [o for o in custom_options or [] if isinstance(o, dict)]
    else:
        return []
def is_addon_option(opt: Dict[str, Any]) -> bool:
    if opt.get('type') not in ['check_box', 'checkbox']:
        return False
    else:
        return any((isinstance(v, dict) and v.get(ADDON_FIELD) for v in opt.get('variants') or []))
def addon_option(custom_options: Any) -> Optional[Dict[str, Any]]:
    return next((o for o in load_options(custom_options) if is_addon_option(o)), None)
def package_option(custom_options: Any) -> Optional[Dict[str, Any]]:
    for opt in load_options(custom_options):
        if opt.get('type') in ['radio_button', 'radio']:
            if any((isinstance(v, dict) and v.get('offer_id') for v in opt.get('variants') or [])):
                return opt
    return
def lot_package_id(custom_options: Any, fallback: Optional[str]=None) -> Optional[str]:
    opt = package_option(custom_options)
    if opt:
        variants = [v for v in opt.get('variants') or [] if isinstance(v, dict) and v.get('offer_id')]
        default = next((v for v in variants if v.get('is_default')), variants[0] if variants else None)
        if default:
            return str(default['offer_id'])
    return str(fallback) if fallback else None
_SPLIT_RE = re.compile('\\s*(?:,|;|\\n)\\s*')
def _values_of(order_options: Any, addon_title: str) -> Optional[List[str]]:
    if isinstance(order_options, str):
        return
    else:
        out = []
        named = False
        for item in order_options or []:
            if not isinstance(item, dict):
                continue
            else:
                name = item.get('name') or item.get('title')
                if name:
                    named = True
                if _norm(name).rstrip(':') != _norm(addon_title).rstrip(':'):
                    continue
                else:
                    val = str(item.get('user_data') or item.get('variant') or item.get('value') or '').strip()
                    if val:
                        out.append(val)
        return out if named else None
def resolve_addons(custom_options: Any, order_options: Any) -> List[Dict[str, Any]]:
    # ***<module>.resolve_addons: Failure: Different control flow
    opt = addon_option(custom_options)
    if not opt:
        return []
    else:
        variants = [v for v in opt.get('variants') or [] if isinstance(v, dict) and v.get(ADDON_FIELD)]
        by_title = {}
        for v in variants:
            for t in [v.get('title_ru'), v.get('title_en'), v.get('title')]:
                if t:
                    by_title[_norm(t)] = v
        picked = {}
        values = _values_of(order_options, str(opt.get('title_ru') or ADDON_TITLE))
        if values is None:
            raw = order_options if isinstance(order_options, str) else ''
            for part in raw.split('|'):
                for piece in [part, *_SPLIT_RE.split(part)]:
                    v = by_title.get(_norm(piece))
                    if v:
                        picked[str(v[ADDON_FIELD])] = v
        else:
            for val in values:
                if _norm(val) in (_norm(NO_ADDON_RU), _norm(NO_ADDON_EN)):
                    continue
                else:
                    v = by_title.get(_norm(val))
                    if v:
                        picked[str(v[ADDON_FIELD])] = v
                    else:
                        pieces = [p for p in _SPLIT_RE.split(val) if p.strip() and _norm(p) not in (_norm(NO_ADDON_RU), _norm(NO_ADDON_EN))]
                        matched = [by_title.get(_norm(p)) for p in pieces]
                        if len(pieces) > 1 and all(matched):
                            for m in matched:
                                picked[str(m[ADDON_FIELD])] = m
                        else:
                            raise ValueError(tr('Не удалось сопоставить отмеченный доп «{val}» с вариантами лота. Автовыдача заблокирована, требуется ручная выдача.', val=val))
        ordered = [v for v in variants if str(v[ADDON_FIELD]) in picked]
        return [{'offer_id': str(v[ADDON_FIELD]), 'label': str(v.get('title_ru') or v[ADDON_FIELD])} for v in ordered]
def topup_items(main_offer_id: str, main_label: str, addons: Iterable[Dict[str, Any]]) -> List[Dict[str, str]]:
    items = [{'offer_id': str(main_offer_id), 'label': str(main_label or main_offer_id)}]
    seen = {str(main_offer_id)}
    for a in addons:
        oid = str(a.get('offer_id') or '')
        if oid and oid not in seen:
                seen.add(oid)
                items.append({'offer_id': oid, 'label': str(a.get('label') or oid)})
    return items
def is_package_choice_title(option_name: str) -> bool:
    n = _norm(option_name).rstrip(':')
    return n.startswith(_norm(PACKAGE_TITLE).rstrip(':')[:24]) or n == _norm(ADDON_TITLE).rstrip(':')