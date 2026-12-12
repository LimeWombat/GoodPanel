# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/plugins/smm_options_name.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from __future__ import annotations
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple
from app.core.i18n import tr
from app.plugins.smm_variant_text import _VALUE_KEYS, clean_variant_text, norm_text, suffix_amount
def name_match_kind(rule_name: str, texts: Sequence[str]) -> str:
    r_clean = clean_variant_text(rule_name)
    r_raw = norm_text(rule_name)
    if not r_clean and (not r_raw):
        return ''
    else:
        r_amount = suffix_amount(rule_name)
        kinds = set()
        for text in texts:
            if clean_variant_text(text) != r_clean and norm_text(text) != r_raw:
                    continue
            t_amount = suffix_amount(text)
            if t_amount == r_amount:
                kinds.add('exact')
            else:
                kinds.add('price' if t_amount is not None and r_amount is not None else 'name')
        for kind in ['price', 'exact', 'name']:
            if kind in kinds:
                return kind
        return ''
def pick_name_only(rules: Sequence[Any], name_only: Mapping[int, int], price_clash: Mapping[int, int], options: Sequence[Dict[str, Any]]) -> Tuple[Optional[Tuple[Any, int]], str]:
    if not price_clash and len(name_only) == 1:
        r_idx, opt_idx = next(iter(name_only.items()))
        cleaned = clean_variant_text(rules[r_idx].variant_name)
        if sum((1 for r in rules if clean_variant_text(r.variant_name) == cleaned)) == 1:
            return ((rules[r_idx], opt_idx), '')
    opt_idx = next(iter({**price_clash, **name_only}.values()))
    opt = options[opt_idx]
    chosen = next((str(opt.get(k)).strip() for k in _VALUE_KEYS if opt.get(k) and opt.get(k)), '')
    if len(price_clash) == 1 and (not name_only):
        r_idx = next(iter(price_clash))
        cleaned = clean_variant_text(rules[r_idx].variant_name)
        if sum((1 for r in rules if clean_variant_text(r.variant_name) == cleaned)) == 1:
            return (None, tr('в заказе вариант «{chosen}», а в правиле «{rule}»: цена в скобках отличается — нужна ручная выдача', chosen=chosen, rule=rules[r_idx].label()))
    return (None, tr('в заказе вариант «{chosen}», он совпадает с несколькими вариантами лота только по названию — нужна ручная выдача', chosen=chosen))
def _option_id_of(opt: Mapping[str, Any]) -> str:
    raw = opt.get('option_id') if opt.get('option_id') is not None else opt.get('id')
    return str(raw).strip() if raw is not None else ''
def _variant_ids_of(opt: Mapping[str, Any]) -> List[str]:
    out = []
    for key in ['variant_id', 'user_data_id']:
        val = opt.get(key)
        if val is None:
            continue
        else:
            s = str(val).strip()
            if s and s not in out:
                    out.append(s)
    return out
def count_order_options(options: Sequence[Any]) -> int:
    return sum((1 for opt in options if isinstance(opt, dict) and (_variant_ids_of(opt) or any((opt.get(k) or '') for k in _VALUE_KEYS))))
def _candidate_texts_of(opt: Mapping[str, Any]) -> List[str]:
    out = []
    for key in _VALUE_KEYS:
        val = opt.get(key)
        if val is None:
            continue
        else:
            text = str(val).strip()
            if not text or text.startswith(('http://', 'https://')):
                continue
            else:
                if text not in out:
                    out.append(text)
    return out
def _buyer_choice_summary(options: Sequence[Dict[str, Any]], cfg_opt_id: str, cfg_opt_name: str) -> str:
    targeted = []
    fallback = []
    for opt in options:
        if not isinstance(opt, dict):
            continue
        else:
            texts = _candidate_texts_of(opt)
            if not texts:
                continue
            else:
                opt_id = _option_id_of(opt)
                opt_name = norm_text(opt.get('name') or opt.get('title') or opt.get('option_name') or '')
                id_match = bool(cfg_opt_id and opt_id and (opt_id == cfg_opt_id))
                name_match = bool(not (cfg_opt_id and opt_id) and cfg_opt_name and (opt_name == cfg_opt_name))
                if id_match or name_match:
                    targeted.append(texts[0])
                else:
                    fallback.append(texts[0])
    chosen = targeted or fallback
    return ', '.join(chosen[:3])
def option_name_conflict(p_settings: Mapping[str, Any], options: Sequence[Dict[str, Any]], cfg_opt_id: str, cfg_opt_name: str) -> str:
    if not cfg_opt_id or not cfg_opt_name:
        return ''
    else:
        id_opt = None
        for opt in options:
            if isinstance(opt, dict) and _option_id_of(opt) == cfg_opt_id:
                    id_opt = opt
                    break
        if id_opt is None:
            return ''
        else:
            id_raw = str(id_opt.get('name') or id_opt.get('title') or id_opt.get('option_name') or '').strip()
            if norm_text(id_raw) == cfg_opt_name:
                return ''
            else:
                other_hit = any((isinstance(opt, dict) and _option_id_of(opt) != cfg_opt_id and (norm_text(opt.get('name') or opt.get('title') or opt.get('option_name') or '') == cfg_opt_name) for opt in options))
                if not other_hit:
                    return ''
                else:
                    return tr('в настройках AutoSMM указана опция «{id_name}» (ID {option_id}), а в названии — «{cfg_name}»: проверьте привязку опции — нужна ручная выдача', id_name=id_raw or cfg_opt_id, option_id=cfg_opt_id, cfg_name=str(p_settings.get('option_name') or '').strip())