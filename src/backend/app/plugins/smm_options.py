# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/plugins/smm_options.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from __future__ import annotations
import json
from dataclasses import dataclass
from typing import Any, Dict, List, Mapping, Optional, Sequence, Set, Tuple
from app.core.i18n import tr
from app.plugins.smm_options_name import _buyer_choice_summary, _candidate_texts_of, _option_id_of, _variant_ids_of, count_order_options, name_match_kind, option_name_conflict, pick_name_only
from app.plugins.smm_panels import DEFAULT_PANEL, PANEL_SLOTS, SettingError, _positive_int
from app.plugins.smm_panels import is_ascii_positive_digits
from app.plugins.smm_variant_text import clean_variant_text, norm_text
UNAVAILABLE_RULES: Tuple[str, ...] = ('hide_variant', 'hide_lot', 'warn_only')
DEFAULT_UNAVAILABLE_RULE = 'hide_variant'
VALID_PARTIAL_RULES: Tuple[str, ...] = ('manual', 'refund_part', 'refund_all')
@dataclass(frozen=True)
class OptionServiceRule:
    variant_id: str
    variant_name: str
    panel: str
    service_id: str
    quantity_per_unit: Any
    partial_rule: str
    def key(self) -> str:
        return self.variant_id or f'name:{clean_variant_text(self.variant_name)}'
    def label(self) -> str:
        return self.variant_name or self.variant_id or '?'
@dataclass(frozen=True)
class ResolvedOrderService:
    panel_id: str
    service_id: str
    quantity_per_unit: int
    partial_rule: str
    matched_option_index: Optional[int] = None
    variant_label: str = ''
def parse_raw_list(raw: Any) -> Optional[List[Any]]:
    if raw is None or raw == '':
        return []
    else:
        if isinstance(raw, list):
            return raw
        else:
            if isinstance(raw, str):
                text = raw.strip()
                if not text:
                    return []
                else:
                    try:
                        parsed = json.loads(text)
                    except ValueError:
                        return None
                    return parsed if isinstance(parsed, list) else None
            else:
                return None
def has_option_services(cfg: Mapping[str, Any]) -> bool:
    parsed = parse_raw_list(cfg.get('option_services'))
    return bool(parsed)
def unavailable_rule_of(cfg: Mapping[str, Any]) -> str:
    rule = str(cfg.get('unavailable_rule') or '').strip()
    return rule if rule in UNAVAILABLE_RULES else DEFAULT_UNAVAILABLE_RULE
def hidden_variants_of(cfg: Mapping[str, Any]) -> List[str]:
    parsed = parse_raw_list(cfg.get('hidden_by_smm_variants')) or []
    seen = set()
    out = []
    for item in parsed:
        vid = str(item or '').strip()
        if vid and vid not in seen:
                seen.add(vid)
                out.append(vid)
    return out
def parse_rules(cfg: Mapping[str, Any]) -> List[OptionServiceRule]:
    # ***<module>.parse_rules: Failure: Different control flow
    raw_list = parse_raw_list(cfg.get('option_services')) or []
    out = []
    for item in raw_list:
        if isinstance(item, dict):
            out.append(OptionServiceRule(variant_id=str(item.get('variant_id') if item.get('variant_id') is not None else '').strip(), variant_name=str(item.get('variant_name') or '').strip(), panel=str(item.get('panel') or DEFAULT_PANEL).strip(), service_id=item.get('quantity_per_unit', 1), quantity_per_unit=str(item.get('partial_rule') or 'manual').strip() or 'manual'))
    return out
def _normalize_rule_dict(item: Dict[str, Any]) -> Dict[str, Any]:
    # ***<module>._normalize_rule_dict: Failure: Different control flow
    sid = str(item.get('service_id') or '').strip()
    raw_panel = str(item.get('panel') or DEFAULT_PANEL).strip() or DEFAULT_PANEL
    raw_partial = str(item.get('partial_rule') or 'manual').strip() or 'manual'
    try:
        qty = _positive_int(item.get('quantity_per_unit', 1), 1, 'quantity_per_unit')
    except SettingError:
        qty = 1 if not sid else item.get('quantity_per_unit', 1)
    return {'variant_id': str(item.get('variant_id') if item.get('variant_id') is not None else '').strip(), 'variant_name': str(item.get('variant_name') or '').strip(), 'panel': raw_panel if not sid and raw_panel in PANEL_SLOTS else DEFAULT_PANEL, 'service_id': sid, 'quantity_per_unit': qty, 'partial_rule': raw_partial}
def normalize_and_preserve(existing: Dict[str, Any], merged: Dict[str, Any]) -> Dict[str, Any]:
    out = dict(merged)
    if 'option_id' in out:
        out['option_id'] = str(out['option_id'] if out['option_id'] is not None else '').strip()
    if 'option_name' in out:
        out['option_name'] = str(out['option_name'] or '').strip()
    if 'variants_manual' in out:
        if str(out['variants_manual'] or '').strip().lower() in ['1', 'true', 'yes', 'on']:
            out['variants_manual'] = '1'
        else:
            out.pop('variants_manual', None)
    if 'unavailable_rule' in out:
        if (raw_rule := str(out['unavailable_rule'] or '').strip()):
            out['unavailable_rule'] = raw_rule
        else:
            out.pop('unavailable_rule', None)
    if 'option_services' in out:
        parsed = parse_raw_list(out['option_services'])
        if parsed is not None:
            out['option_services'] = [_normalize_rule_dict(x) if isinstance(x, dict) else x for x in parsed]
    existing_hidden = hidden_variants_of(existing)
    if existing_hidden:
        out['hidden_by_smm_variants'] = existing_hidden
        if not str(out.get('option_id') or '').strip() and str(existing.get('option_id') or '').strip():
                out['option_id'] = str(existing['option_id']).strip()
        if not str(out.get('option_name') or '').strip() and str(existing.get('option_name') or '').strip():
                out['option_name'] = str(existing['option_name']).strip()
        return out
    else:
        out.pop('hidden_by_smm_variants', None)
        return out
def validate_config(config: Dict[str, Any], partial_rules: Tuple[str, ...]) -> str:
    raw_unavail = str(config.get('unavailable_rule') or '').strip()
    if raw_unavail and raw_unavail not in UNAVAILABLE_RULES:
        return tr('Правило при недоступности услуги: hide_variant, hide_lot или warn_only, а не «{value}»', value=raw_unavail)
    else:
        raw_opts = config.get('option_services')
        if raw_opts not in (None, '', []):
            parsed = parse_raw_list(raw_opts)
            if parsed is None:
                return tr('option_services должен быть списком правил')
            else:
                seen_ids = set()
                seen_names_no_id = set()
                bound_count = 0
                for idx, item in enumerate(parsed, start=1):
                    if not isinstance(item, dict):
                        return tr('Правило варианта #{idx} задано неверно', idx=idx)
                    else:
                        vid = str(item.get('variant_id') if item.get('variant_id') is not None else '').strip()
                        vname = str(item.get('variant_name') or '').strip()
                        if not vid and (not vname):
                            return tr('Укажите название или ID варианта в строке #{idx}', idx=idx)
                        else:
                            if vid:
                                if vid in seen_ids:
                                    return tr('Вариант с ID {id} указан дважды', id=vid)
                                else:
                                    seen_ids.add(vid)
                            else:
                                norm_n = clean_variant_text(vname)
                                if norm_n in seen_names_no_id:
                                    return tr('Вариант «{name}» указан дважды', name=vname)
                                else:
                                    seen_names_no_id.add(norm_n)
                            sid = str(item.get('service_id') or '').strip()
                            if not sid:
                                continue
                            else:
                                if not is_ascii_positive_digits(sid):
                                    return tr('Укажите числовой ID услуги панели для варианта «{name}»', name=vname or vid)
                                else:
                                    bound_count += 1
                                    panel = str(item.get('panel') or DEFAULT_PANEL).strip() or DEFAULT_PANEL
                                    if panel not in PANEL_SLOTS:
                                        return tr('Панель: 1, 2 или 3, а не «{value}»', value=panel)
                                    else:
                                        try:
                                            _positive_int(item.get('quantity_per_unit'), 1, tr('Сколько отправить за 1 шт. лота'))
                                        except SettingError as e:
                                            return f'{vname or vid}: {e}'
                                        prule = str(item.get('partial_rule') or 'manual').strip() or 'manual'
                                        if prule not in partial_rules:
                                            return tr('Правило частичного выполнения: manual, refund_part или refund_all, а не «{value}»', value=prule)
                if bound_count == 0:
                    return tr('Привяжите хотя бы одну услугу — иначе всё уйдёт в ручную выдачу')
                else:
                    return ''
        else:
            root_sid = str(config.get('service_id') or '').strip()
            if not root_sid:
                return tr('Укажите ID услуги панели или настройте услуги по вариантам опции')
            else:
                if not is_ascii_positive_digits(root_sid):
                    return tr('ID услуги панели должен быть числом больше 0')
                else:
                    try:
                        _positive_int(config.get('quantity_per_unit'), 1, tr('Сколько отправить за 1 шт. лота'))
                    except SettingError as e:
                        return str(e)
                    rule = str(config.get('partial_rule') or 'manual')
                    if rule not in partial_rules:
                        return tr('Правило частичного выполнения: manual, refund_part или refund_all, а не «{value}»', value=rule)
                    else:
                        panel = str(config.get('panel') or DEFAULT_PANEL)
                        if panel not in PANEL_SLOTS:
                            return tr('Панель: 1, 2 или 3, а не «{value}»', value=panel)
                        else:
                            return ''
def _match_rule(p_settings: Mapping[str, Any], rules: Sequence[OptionServiceRule], options: Sequence[Dict[str, Any]]) -> Tuple[Optional[Tuple[OptionServiceRule, int]], str]:
    cfg_opt_id = str(p_settings.get('option_id') if p_settings.get('option_id') is not None else '').strip()
    cfg_opt_name = norm_text(p_settings.get('option_name'))
    conflict = option_name_conflict(p_settings, options, cfg_opt_id, cfg_opt_name)
    if conflict:
        return (None, conflict)
    else:
        has_bound_opt = bool(cfg_opt_id and any((isinstance(opt, dict) and _option_id_of(opt) == cfg_opt_id for opt in options)))
        id_hits = {}
        for opt_idx, opt in enumerate(options):
            if not isinstance(opt, dict):
                continue
            else:
                opt_id = _option_id_of(opt)
                if cfg_opt_id and (opt_id and opt_id != cfg_opt_id or (not opt_id and has_bound_opt)):
                        continue
                cand_ids = _variant_ids_of(opt)
                if not cand_ids:
                    continue
                else:
                    for r_idx, rule in enumerate(rules):
                        if rule.variant_id and rule.variant_id in cand_ids:
                                id_hits.setdefault(r_idx, opt_idx)
        if len(id_hits) > 1:
            names = ', '.join((rules[i].label() for i in id_hits))
            return (None, tr('в заказе совпало несколько вариантов услуги ({variants}) — нужна ручная выдача', variants=names))
        else:
            if len(id_hits) == 1:
                r_idx, opt_idx = next(iter(id_hits.items()))
                return ((rules[r_idx], opt_idx), '')
            else:
                if not cfg_opt_name and (not has_bound_opt) and (count_order_options(options) >= 2):
                    if cfg_opt_id:
                        return (None, tr('в заказе нет опции лота с ID {option_id}, а опций несколько — нужна ручная выдача', option_id=cfg_opt_id))
                    else:
                        return (None, tr('в заказе несколько опций, а опция лота не указана — выберите её в настройке выдачи; нужна ручная выдача'))
                else:
                    name_hits = {}
                    name_only = {}
                    price_clash = {}
                    name_opt = {}
                    spread = set()
                    for opt_idx, opt in enumerate(options):
                        if not isinstance(opt, dict):
                            continue
                        else:
                            opt_id = _option_id_of(opt)
                            if cfg_opt_id and (opt_id and opt_id != cfg_opt_id or (not opt_id and has_bound_opt)):
                                    continue
                            opt_name = norm_text(opt.get('name') or opt.get('title') or opt.get('option_name') or '')
                            if (not cfg_opt_id or not opt_id) and cfg_opt_name and opt_name and (opt_name != cfg_opt_name):
                                            continue
                            texts = _candidate_texts_of(opt)
                            if not texts:
                                continue
                            else:
                                cand_ids = _variant_ids_of(opt)
                                for r_idx, rule in enumerate(rules):
                                    if rule.variant_id and cand_ids and (rule.variant_id not in cand_ids):
                                                continue
                                    kind = name_match_kind(rule.variant_name, texts)
                                    if kind in ['exact', 'name']:
                                        if name_opt.setdefault(r_idx, opt_idx) != opt_idx:
                                            spread.add(r_idx)
                                    if kind == 'exact':
                                        name_hits.setdefault(r_idx, opt_idx)
                                    else:
                                        if kind == 'name':
                                            name_only.setdefault(r_idx, opt_idx)
                                        else:
                                            if kind == 'price':
                                                price_clash.setdefault(r_idx, opt_idx)
                    if spread:
                        names = ', '.join((rules[i].label() for i in sorted(spread)))
                        if cfg_opt_id or cfg_opt_name:
                            return (None, tr('вариант «{variants}» совпал сразу с несколькими опциями заказа — нужна ручная выдача', variants=names))
                        else:
                            return (None, tr('вариант «{variants}» есть в нескольких опциях заказа, а опция лота не указана — нужна ручная выдача', variants=names))
                    else:
                        if len(name_hits) > 1:
                            names = ', '.join((rules[i].label() for i in name_hits))
                            return (None, tr('в заказе совпало несколько вариантов услуги ({variants}) — нужна ручная выдача', variants=names))
                        else:
                            if len(name_hits) == 1:
                                r_idx, opt_idx = next(iter(name_hits.items()))
                                return ((rules[r_idx], opt_idx), '')
                            else:
                                if name_only or price_clash:
                                    return pick_name_only(rules, name_only, price_clash, options)
                                else:
                                    summary = _buyer_choice_summary(options, cfg_opt_id, cfg_opt_name)
                                    if summary:
                                        return (None, tr('вариант заказа «{chosen}» не привязан к услуге SMM-панели', chosen=summary))
                                    else:
                                        opt_label = str(p_settings.get('option_name') or p_settings.get('option_id') or '').strip() or tr('опции')
                                        return (None, tr('в заказе не найден выбранный вариант опции «{option}»', option=opt_label))
def resolve_order_service(p_settings: Mapping[str, Any], options: Optional[Sequence[Dict[str, Any]]]) -> Tuple[Optional[ResolvedOrderService], str]:
    if not has_option_services(p_settings):
        service_id = str(p_settings.get('service_id') or '').strip()
        if not service_id:
            return (None, tr('у товара не указан ID услуги панели'))
        else:
            try:
                per_unit = _positive_int(p_settings.get('quantity_per_unit'), 1, tr('Сколько отправить за 1 шт. лота'))
            except SettingError as e:
                return (None, str(e))
            panel_id = str(p_settings.get('panel') or DEFAULT_PANEL).strip() or DEFAULT_PANEL
            rule = str(p_settings.get('partial_rule') or 'manual')
            return (ResolvedOrderService(panel_id, service_id, per_unit, rule), '')
    else:
        rules = parse_rules(p_settings)
        matched, err = _match_rule(p_settings, rules, list(options or []))
        if err or matched is None:
            return (None, err)
        else:
            rule_obj, opt_idx = matched
            if not rule_obj.service_id:
                return (None, tr('у варианта «{variant}» не указан ID услуги панели', variant=rule_obj.label()))
            else:
                try:
                    per_unit = _positive_int(rule_obj.quantity_per_unit, 1, tr('Сколько отправить за 1 шт. лота'))
                except SettingError as e:
                    return (None, f'{rule_obj.label()}: {e}')
                return (ResolvedOrderService(panel_id=rule_obj.panel, service_id=rule_obj.service_id, quantity_per_unit=per_unit, partial_rule=rule_obj.partial_rule, matched_option_index=opt_idx, variant_label=rule_obj.label()), '')