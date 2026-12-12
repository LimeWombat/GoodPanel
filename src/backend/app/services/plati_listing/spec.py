# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/plati_listing/spec.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import json
from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional
from app.services.addon_options import NO_ADDON_EN, NO_ADDON_RU
PLATI_META_TYPE = 'plati_meta'
REGION_OPTION_RU = 'Регион аккаунта Steam'
REGION_OPTION_EN = 'Steam account region'
LINK_OPTION_RU = 'Ссылка для быстрого добавления в друзья Steam (s.team/p/...)'
LINK_OPTION_EN = 'Steam quick friend invite link (s.team/p/...)'
LINK_COMMENT_RU = 'Steam → Друзья → Добавить друга → «Ссылка для быстрого приглашения»'
LINK_COMMENT_EN = 'Steam → Friends → Add a Friend → quick invite link'
PACKAGE_OPTION_RU = 'Выберите пакет доната / валюты:'
PACKAGE_OPTION_EN = 'Select Top-Up Package:'
ADDON_OPTION_RU = '➕ Добавить к заказу (на тот же аккаунт):'
ADDON_OPTION_EN = '➕ Add to order (same account):'
ADDON_COMMENT_RU = 'Отметьте всё, что хотите докупить: зачислим на тот же аккаунт вместе с основным пакетом'
ADDON_COMMENT_EN = 'Tick everything you want to add: it is topped up to the same account with the main package'
@dataclass
class PlatiLotSpec:
    key: str
    source_lot_id: int
    category: str
    game_name: str
    name_ru: str
    name_en: str
    desc_ru: str
    desc_en: str
    add_info_ru: str
    add_info_en: str
    price: float
    wholesale_rub: float
    cataloguer_category_id: int
    attributes: List[Dict[str, int]]
    variants: List[Dict[str, Any]] = field(default_factory=list)
    image_url: Optional[str] = None
    demand: int = 0
    meta: Dict[str, Any] = field(default_factory=dict)
    input_groups: List[Dict[str, Any]] = field(default_factory=list)
    addons: List[Dict[str, Any]] = field(default_factory=list)
    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)
    def option_groups(self) -> List[Dict[str, Any]]:
        if self.category == 'mobile':
            package = {'type': 'radio_button', 'title_ru': PACKAGE_OPTION_RU, 'title_en': PACKAGE_OPTION_EN, 'is_required': True, 'variants': [dict(v) for v in self.variants]}
            fields = [{**g, 'variants': [dict(v) for v in g.get('variants') or []]} for g in self.input_groups]
            extra = []
            if self.addons:
                extra.append({'type': 'check_box', 'title_ru': ADDON_OPTION_RU, 'title_en': ADDON_OPTION_EN, 'comment_ru': ADDON_COMMENT_RU, 'comment_en': ADDON_COMMENT_EN, 'is_required': False, 'variants': [{'title_ru': NO_ADDON_RU, 'title_en': NO_ADDON_EN, 'price': 0.0, 'impact_type': 'increase', 'is_default': True}, *[dict(v) for v in self.addons]]})
            return [*fields, package, *extra]
        else:
            if self.category != 'steam_gifts':
                return []
            else:
                return [{'type': 'radio_button', 'title_ru': REGION_OPTION_RU, 'title_en': REGION_OPTION_EN, 'is_required': True, 'variants': [dict(v) for v in self.variants]}, {'type': 'text', 'title_ru': LINK_OPTION_RU, 'title_en': LINK_OPTION_EN, 'is_required': True}]
    def custom_options(self, option_ids: Optional[Dict[str, Any]]=None) -> List[Dict[str, Any]]:
        ids = option_ids or {}
        groups = self.option_groups()
        if self.category == 'mobile':
            for g, got in zip(groups, ids.get('groups') or [], strict=False):
                g['plati_option_id'] = got.get('option_id')
                for v, vid in zip(g.get('variants') or [], got.get('variants') or [], strict=False):
                    v['plati_variant_id'] = vid
            return [{'type': PLATI_META_TYPE, 'key': self.key, **self.meta}, *groups]
        else:
            for g in groups:
                if g['type'] == 'radio_button':
                    g['plati_option_id'] = ids.get('region')
                    for v in g['variants']:
                        v['plati_variant_id'] = (ids.get('variants') or {}).get(v['region_code'])
                else:
                    g['plati_option_id'] = ids.get('link')
            return [{'type': PLATI_META_TYPE, 'key': self.key, **self.meta}, *groups]
    def custom_options_json(self, option_ids: Optional[Dict[str, Any]]=None) -> str:
        return json.dumps(self.custom_options(option_ids), ensure_ascii=False)
def _groups(custom_options: Any) -> List[Dict[str, Any]]:
    if isinstance(custom_options, str):
        try:
            custom_options = json.loads(custom_options)
        except ValueError:
            return []
    if isinstance(custom_options, list):
        return [g for g in custom_options or [] if isinstance(g, dict)]
    else:
        return []
def read_plati_meta(custom_options: Any) -> Optional[Dict[str, Any]]:
    for g in _groups(custom_options):
        if g.get('type') == PLATI_META_TYPE:
            return g
def _same_id(a: Any, b: Any) -> bool:
    return a not in (None, '') and b not in (None, '') and (str(a).strip() == str(b).strip())
def plati_order_options(custom_options: Any, options: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    groups = [g for g in _groups(custom_options) if g.get('plati_option_id') not in [None, '']]
    if not groups:
        return options
    else:
        out = []
        for opt in options or []:
            if not isinstance(opt, dict):
                out.append(opt)
                continue
            else:
                group = next((g for g in groups if _same_id(g.get('plati_option_id'), opt.get('id'))), None)
                if group is None:
                    out.append(opt)
                    continue
                else:
                    mapped = {**opt, 'name': group.get('title_ru') or opt.get('name')}
                    if group.get('variants'):
                        variant = next((v for v in group['variants'] if _same_id(v.get('plati_variant_id'), opt.get('user_data_id'))), None)
                        if variant is not None:
                            mapped['user_data'] = variant.get('title_ru')
                    out.append(mapped)
        return out