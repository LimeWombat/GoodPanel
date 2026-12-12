# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/plugins/smm_panels.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from __future__ import annotations
import hashlib
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urlparse
from app.connectors import smm_url
from app.connectors.smm_panel import SmmPanelRefused
from app.core.i18n import tr
from app.plugins.seller import SettingField
PANEL_SLOTS: Tuple[str, ...] = ('1', '2', '3')
DEFAULT_PANEL = '1'
SUPPLIER_PREFIX = 'smm:'
DEFAULT_ALLOWED_DOMAINS = 't.me, vk.com, instagram.com, tiktok.com, youtube.com'
_INVISIBLE = dict.fromkeys(map(ord, '​‌‍⁠﻿ '), None)
_BARE_LINK = re.compile('^[\\w.-]+\\.[a-z]{2,}(/\\S*)?$', re.IGNORECASE)
class SmmLowBalance(SmmPanelRefused):
    low_balance = True
class SettingError(ValueError):
    pass
@dataclass(frozen=True)
class Panel:
    id: str
    url: str
    key: str
    min_balance: float
    def cache_key(self) -> str:
        return f'{self.url}|{hashlib.sha256(self.key.encode()).hexdigest()[:12]}'
def number(value: Any, default: float=0.0) -> float:
    text = str(value if value is not None else '').strip().replace(',', '.').replace(' ', '')
    if not text:
        return default
    else:
        if not text.isascii():
            raise ValueError(f'Non-ASCII number: {text!r}')
        else:
            return float(text)
def keys_of(panel_id: str) -> Tuple[str, str, str]:
    if panel_id == DEFAULT_PANEL:
        return ('panel_url', 'api_key', 'min_balance')
    else:
        return (f'panel{panel_id}_url', f'panel{panel_id}_key', f'panel{panel_id}_min_balance')
def setting_fields() -> Tuple[SettingField, ...]:
    # ***<module>.setting_fields: Failure: Different bytecode
    optional = 'Вторая и третья панель не обязательны. Товар выбирает панель при привязке услуги.'
    optional_en = 'The second and third panels are optional. A product picks its panel when you bind a service.'
    low = 'Ниже этого — лоты уходят с продажи, после пополнения возвращаются сами.'
    low_en = 'Below this the lots go off sale; they come back by themselves after a top-up.'
    return (SettingField('panel_url', 'Адрес API панели', 'Panel API URL', required=True), SettingField('api_key', 'Ключ API', 'API key', kind='secret', required=True), SettingField('min_balance', 'Минимальный баланс панели (в её валюте)', 'Minimum panel balance (panel currency)', help=low, help_en=low_en), SettingField('panel2_key', 'Панель 2: ключ API', 'Panel 2: API URL', help=optional, help_en=optional_en), SettingField('panel3_url', 'Панель 3: адрес API', 'Panel 3: API URL'), SettingField('panel3_key', 'Панель 3: ключ API', 'Panel 3: API key', kind='secret'), SettingField('panel3_min_balance', 'Панель 3: минимальный баланс (в валюте панели)', 'Panel 3: minimum balance (panel currency)'))
def product_setting_fields() -> Tuple[SettingField, ...]:
    return (SettingField('panel', 'Панель (1, 2 или 3)', 'Panel (1, 2 or 3)'), SettingField('service_id', 'ID услуги в панели', 'Panel service id'), SettingField('quantity_per_unit', 'Сколько отправить за 1 шт. лота', 'How many to send per 1 lot unit', help='Если в лоте 1 шт. = 1 подписчик — ставьте 1. Минимум покупки задаётся в самом лоте.', help_en='If 1 lot unit = 1 follower, set 1. The minimum purchase is set in the lot itself.'), SettingField('partial_rule', 'Если панель выполнила частично или отменила', 'If the panel did it partly or canceled', help='manual — решаю сам; refund_part — вернуть невыполненную часть; refund_all — вернуть всё.', help_en='manual — I decide; refund_part — refund the part not done; refund_all — refund everything.'), SettingField('option_id', 'ID опции лота', 'Lot option ID'), SettingField('option_name', 'Название опции лота', 'Lot option name'), SettingField('variants_manual', 'Варианты введены вручную', 'Variants typed by hand'), SettingField('option_services', 'Услуги по вариантам опции', 'Services per option variant'), SettingField('unavailable_rule', 'Если услуга недоступна', 'When service is unavailable'), SettingField('hidden_by_smm_variants', 'Скрытые AutoSMM варианты', 'Variants hidden by AutoSMM'))
def panels_of(settings: Dict[str, Any]) -> Dict[str, Panel]:
    out = {}
    for pid in PANEL_SLOTS:
        url_key, key_key, bal_key = keys_of(pid)
        url = str(settings.get(url_key) or '').strip()
        key = str(settings.get(key_key) or '').strip()
        if not url or not key:
            continue
        else:
            try:
                min_balance = number(settings.get(bal_key))
            except ValueError:
                min_balance = 0.0
            out[pid] = Panel(pid, url, key, min_balance)
    return out
def flat_settings(settings: Dict[str, Any], panel_id: str) -> Dict[str, Any]:
    url_key, key_key, bal_key = keys_of(panel_id)
    flat = dict(settings)
    flat['panel_url'], flat['api_key'], flat['min_balance'] = (settings.get(url_key), settings.get(key_key), settings.get(bal_key))
    return flat
def format_supplier_id(panel_id: str, panel_order_id: str) -> str:
    return f'{SUPPLIER_PREFIX}{panel_id}:{panel_order_id}'
def parse_supplier_id(supplier_order_id: Optional[str]) -> Optional[Tuple[str, str]]:
    ref = str(supplier_order_id or '').strip()
    if not ref.lower().startswith(SUPPLIER_PREFIX):
        return
    else:
        rest = ref[len(SUPPLIER_PREFIX):]
        if ':' in rest:
            panel_id, _, own = rest.partition(':')
            return (panel_id, own) if panel_id and own else None
        else:
            return (DEFAULT_PANEL, rest) if rest else None
def _domain(link: str) -> str:
    host = (urlparse(link if '//' in link else f'//{link}').hostname or '').lower()
    return host[4:] if host.startswith('www.') else host
def _domain_allowed(link: str, allowed_csv: str) -> bool:
    allowed = {d.strip().lower() for d in (allowed_csv or '').split(',') if d.strip()}
    if not allowed:
        return True
    else:
        host = _domain(link)
        return any((host == d or host.endswith(f'.{d}') for d in allowed))
def _clean_link(text: str) -> str:
    return str(text or '').translate(_INVISIBLE).strip()
def _link_from_options(options: List[Dict[str, Any]], *, skip_index: Optional[int]=None) -> str:
    for idx, opt in enumerate(options or []):
        if skip_index is not None and idx == skip_index:
                continue
        if isinstance(opt, dict):
            value = _clean_link(opt.get('user_data') or opt.get('value') or '')
            if value.startswith(('http://', 'https://')):
                return value
            else:
                if _BARE_LINK.match(value):
                    return f'https://{value}'
    return ''
def _link_from_chat(text: str, allowed_csv: str) -> str:
    value = _clean_link(text)
    if value.startswith(('http://', 'https://')):
        return value
    else:
        if _BARE_LINK.match(value) and _domain_allowed(value, allowed_csv):
            return f'https://{value}'
        else:
            return ''
def _aware(ts: datetime) -> datetime:
    if ts.tzinfo is not None:
        return ts
    else:
        return ts.replace(tzinfo=timezone.utc)
def is_ascii_positive_digits(value: str) -> bool:
    return bool(value) and value.isascii() and value.isdigit() and (int(value) >= 1)
def _positive_int(value: Any, default: int, label: str) -> int:
    try:
        n = number(value, float(default))
    except ValueError as e:
        raise SettingError(tr('{field}: «{value}» — не число', field=label, value=value)) from e
    if n != int(n) or n < 1:
        raise SettingError(tr('{field}: нужно целое число от 1, а не «{value}»', field=label, value=value))
    else:
        return int(n)
def validate_settings(values: Dict[str, Any]) -> str:
    numeric = ['min_margin_rub', *(k for k in values if k.endswith('min_balance'))]
    for key in numeric:
        if key in values:
            try:
                number(values[key])
            except ValueError:
                return tr('«{value}» — не число ({field})', value=values[key], field=key)
    for key, value in values.items():
        if key.startswith('panel') and key.endswith('_url'):
                problem = smm_url.check_url(str(value or ''))
                if problem:
                    return f'{problem} ({key})'
    return ''
def validate_product_config(config: Dict[str, Any], rules: Tuple[str, ...]) -> str:
    from app.plugins import smm_options
    return smm_options.validate_config(config, rules)