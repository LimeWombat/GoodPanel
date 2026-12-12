# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/variant_resolver.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

# ***<module>: Failure: Different bytecode
from __future__ import annotations
import json
import logging
import re
from typing import Any, Dict, List, Optional, Set
from app.core.i18n import tr
from app.services.addon_options import is_addon_option
logger = logging.getLogger(__name__)
def _norm(text: Any) -> str:
    if text is None:
        return ''
    else:
        cleaned = str(text).replace('&amp;', '&').replace('&', '+')
        return re.sub('\\s+', ' ', cleaned.strip().lower())
def _clean_price_suffix(text: str) -> str:
    if not text:
        return ''
    else:
        return re.sub('\\s*\\(\\s*[+\\-]?\\s*\\d+(?:\\.\\d+)?\\s*(?:₽|rub|usd|eur|\\$|€)\\s*\\)', '', str(text), flags=re.IGNORECASE).strip()
_SERVICE_OPTION_PATTERN = re.compile('\\b(express|confirm|tips?)\\b|экспресс|чаев|на\\s+чай|подтвержд|проверил|правильност', re.IGNORECASE)
_SERVICE_CANDIDATE_PATTERN = re.compile('\\b(express|confirm|tips?|invite|password|email)\\b|экспресс|чаев|на\\s+чай|подтвержд|проверил|правильност|инвайт|пароль|s\\.team/p/|steamcommunity', re.IGNORECASE)
def _is_service_option(title: str) -> bool:
    if not title:
        return False
    else:
        return bool(_SERVICE_OPTION_PATTERN.search(str(title)))
def _is_service_candidate(text: str) -> bool:
    if not text:
        return False
    else:
        return bool(_SERVICE_CANDIDATE_PATTERN.search(str(text)))
def extract_candidate_texts(order_options: Any, keep: Optional[Set[str]]=None) -> List[str]:
    raw_texts = []
    if not order_options:
        return []
    else:
        if isinstance(order_options, str):
            for part in order_options.split('|'):
                p = part.strip()
                if p:
                    raw_texts.append(p)
        else:
            if isinstance(order_options, (list, tuple)):
                for item in order_options:
                    if isinstance(item, dict):
                        for k in ['user_data', 'variant', 'variant_title', 'value']:
                            v = item.get(k)
                            if v is not None and str(v).strip():
                                    raw_texts.append(str(v).strip())
                                    break
                        else:
                            n = item.get('name') or item.get('title')
                            if n and str(n).strip():
                                    raw_texts.append(str(n).strip())
                    else:
                        if isinstance(item, str):
                            for part in item.split('|'):
                                p = part.strip()
                                if p:
                                    raw_texts.append(p)
            else:
                if isinstance(order_options, dict):
                    for v in order_options.values():
                        if v and str(v).strip():
                                raw_texts.append(str(v).strip())
        candidates = []
        for t in raw_texts:
            if not t:
                continue
            else:
                if '://' in t or ('@' in t and '.' in t):
                    continue
                else:
                    if _is_service_candidate(t):
                        if not (keep and _norm(_clean_price_suffix(t)) in keep):
                            continue
                    candidates.append(t)
        return candidates
def extract_product_selection_options(cloned_lot: Any) -> List[Dict[str, Any]]:
    if not cloned_lot:
        return []
    else:
        raw_opts = getattr(cloned_lot, 'custom_options', None)
        if raw_opts is None and isinstance(cloned_lot, dict):
                raw_opts = cloned_lot.get('custom_options')
        if not raw_opts:
            return []
        else:
            if isinstance(raw_opts, str):
                try:
                    opts = json.loads(raw_opts)
                except Exception:
                    return []
            else:
                if isinstance(raw_opts, list):
                    opts = raw_opts
                else:
                    if isinstance(raw_opts, dict):
                        opts = [raw_opts]
                    else:
                        return []
            product_options = []
            for opt in opts:
                if not isinstance(opt, dict):
                    continue
                else:
                    variants = opt.get('variants')
                    if not variants or not isinstance(variants, list):
                        continue
                    else:
                        opt_title = str(opt.get('title_ru') or opt.get('title') or opt.get('name') or '')
                        if not _is_service_option(opt_title) and (not is_addon_option(opt)):
                                product_options.append(opt)
            return product_options
pass
def resolve_selected_variant(cloned_lot: Any, order_options: Any, order: Optional[Any]) -> Optional[Dict[str, Any]]:
    # ***<module>.resolve_selected_variant: Failure: Different control flow
    selection_options = extract_product_selection_options(cloned_lot)
    if not selection_options:
        return
    else:
        keep = {_norm(_clean_price_suffix(t)) for opt in selection_options for v in opt.get('variants', []) for t in [v.get('title_ru'), v.get('title_en'), v.get('title'), v.get('name')]}
        candidates = extract_candidate_texts(order_options, keep)
        matched_variants = []
        for opt in selection_options:
            variants = opt.get('variants', [])
            if not variants:
                continue
            else:
                optional = opt.get('is_required', True) is False
                has_choice = bool(opt.get('is_required', True)) or (len(variants) > 1 and (not optional))
                opt_matched_variant = None
                for v in variants:
                    v_titles = [v.get('title_ru'), v.get('title_en'), v.get('title'), v.get('name')]
                    v_norms = [_norm(t) for t in v_titles if t]
                    v_cleans = [_norm(_clean_price_suffix(t)) for t in v_titles if t]
                    for cand in candidates:
                        c_norm = _norm(cand)
                        c_clean = _norm(_clean_price_suffix(cand))
                        if c_norm in v_norms or c_clean in v_cleans or c_clean in v_norms or (c_norm in v_cleans):
                            opt_matched_variant = v
                            break
                    if opt_matched_variant:
                        break
                if opt_matched_variant:
                    matched_variants.append(opt_matched_variant)
                    continue
                else:
                    if has_choice:
                        opt_title = opt.get('title_ru') or opt.get('title') or tr('Вариант товара')
                        var_titles = [v.get('title_ru') or v.get('title') or str(v) for v in variants]
                        err_msg = tr('Не удалось точно сопоставить выбранный покупателем вариант для \'{opt_title}\' (передано: {candidates}). Доступные варианты лота: {var_titles}. Требуется ручная выдача.', opt_title=opt_title, candidates=candidates, var_titles=var_titles)
                        if order is not None:
                            order.requires_manual = True
                            if hasattr(order, 'status'):
                                from app.models.order import OrderStatus
                                order.status = OrderStatus.REQUIRES_MANUAL.value
                            order.error_message = err_msg
                        raise ValueError(err_msg)
                    else:
                        if len(variants) == 1 and opt.get('type') != 'check_box':
                                matched_variants.append(variants[0])
        if not matched_variants:
            return
        else:
            result = {}
            for mv in matched_variants:
                result.update(mv)
            if 'region_code' in result and 'region' not in result:
                result['region'] = result['region_code']
                return result
            else:
                if 'region' in result and 'region_code' not in result:
                        result['region_code'] = result['region']
                return result