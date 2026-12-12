# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/plugins/smm_lot_options.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

# ***<module>: Failure: Different bytecode
from __future__ import annotations
import logging
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Set, Tuple
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.i18n import tr
from app.models.marketplace_account import MarketplaceAccount
from app.plugins.smm_options import OptionServiceRule
from app.plugins.smm_options_name import name_match_kind
from app.plugins.smm_panels import is_ascii_positive_digits
from app.plugins.smm_variant_text import clean_variant_text, norm_text
from app.services.lot_variants import _locale_text, _option_type, truthy
from app.services.lot_variants_live import TEXT_OPTION_TYPES, ggsel_offer_id, plati_product_id
logger = logging.getLogger(__name__)
class MarketplaceOptionsError(RuntimeError):
    pass
def _unreadable() -> MarketplaceOptionsError:
    return MarketplaceOptionsError(tr('Не удалось загрузить опции лота с площадки — можно настроить варианты вручную'))
def _price_change(delta: Any, unit: str) -> Dict[str, Any]:
    return {'price_delta': delta, 'price_unit': unit}
def _ggsel_price_change(v: Dict[str, Any]) -> Dict[str, Any]:
    try:
        price = float(v.get('price') or 0.0)
    except (TypeError, ValueError):
        price = 0.0
    unit = 'pct' if v.get('discount_type') == 'percent' else 'rub'
    return _price_change(-price if v.get('impact_type') == 'decrease' else price, unit)
def _plati_price_change(v: Dict[str, Any]) -> Dict[str, Any]:
    kind = str(v.get('type') or '').strip().lower()
    try:
        rate = float(v.get('rate') or 0.0)
    except (TypeError, ValueError):
        rate = 0.0
    unit = 'pct' if kind.startswith('percent') else 'rub'
    return _price_change(-rate if kind.endswith('minus') else rate, unit)
def _normalize_ggsel_options(raw: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    # ***<module>._normalize_ggsel_options: Failure: Different control flow
    out = []
    for opt in raw:
        if not isinstance(opt, dict) or opt.get('id') is None:
            continue
        else:
            variants = [{'id': str(v.get('id') or 'active'), 'name': str(v.get('status') or 'active'), 'is_default': bool(v.get('is_default')), 'visible': str(v.get('status') or 'active').lower() == 'active', **_ggsel_price_change(v)} for v in opt.get('variants') or []]
            if variants:
                out.append({'id': str(opt['id']), 'name': str(opt.get('title_ru') or opt.get('title_en') or opt['id']), 'type': _option_type(opt.get('type')), 'variants': variants})
    return out
def _normalize_plati_options(infos: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    # ***<module>._normalize_plati_options: Failure: Different control flow
    out = []
    for info in infos:
        oid = info.get('id', info.get('option_id'))
        if oid is None:
            continue
        else:
            variants = [{'id': str(v['variant_id']), 'name': _locale_text(v.get('name')) or str(v['variant_id']), 'is_default': bool(v.get('is_default')), 'visible': truthy(v.get('visible', True)), **_plati_price_change(v)} for v in info.get('variants') or []]
            if variants:
                out.append({'id': str(oid), 'name': _locale_text(info.get('name')) or str(oid), 'type': _option_type(info.get('type')), 'variants': variants})
    return out
async def read_lot_options(db: AsyncSession, account: MarketplaceAccount, lot_id: str) -> List[Dict[str, Any]]:
    from app.services import review_sync
    if account.marketplace == 'ggsel':
        oid = ggsel_offer_id(lot_id)
        if not oid:
            raise ValueError(tr('Некорректный ID лота'))
        else:
            try:
                client = await review_sync.ggsel_client(account, db)
                raw = await client.fetch_options(oid)
            except Exception as e:
                logger.warning(f'[AutoSMM] GGSel lot-options for #{oid} failed: {e}', exc_info=True)
                raise _unreadable() from e
            if raw is None:
                raise _unreadable()
            else:
                return _normalize_ggsel_options(raw)
    else:
        if account.marketplace == 'digiseller':
            pid = plati_product_id(lot_id)
            if not pid:
                raise ValueError(tr('Некорректный ID лота'))
            else:
                try:
                    client = review_sync.plati_client(account)
                    listed = await client.list_options(int(pid))
                except Exception as e:
                    logger.warning(f'[AutoSMM] Plati list_options for #{pid} failed: {e}', exc_info=True)
                    raise _unreadable() from e
                if not isinstance(listed, list):
                    raise _unreadable()
                else:
                    infos = []
                    for item in listed:
                        if not isinstance(item, dict) or item.get('id') is None:
                            continue
                        else:
                            if not is_ascii_positive_digits(str(item['id']).strip()):
                                continue
                            else:
                                if str(item.get('type') or '').strip().lower() in TEXT_OPTION_TYPES:
                                    continue
                                else:
                                    try:
                                        info = await client.option_info(int(item['id']))
                                    except Exception as e:
                                        logger.warning(f"[AutoSMM] Plati option_info #{item['id']} failed: {e}", exc_info=True)
                                        raise _unreadable() from e
                                    if not isinstance(info, dict):
                                        raise _unreadable()
                                    else:
                                        infos.append({'id': item['id'], **info})
                    return _normalize_plati_options(infos)
        else:
            raise ValueError(tr('Опции лота поддерживаются только на GGSel и Plati'))
def find_ggsel_option(options: List[Dict[str, Any]], cfg: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    opt_id, opt_name = (str(cfg.get('option_id') or '').strip(), norm_text(cfg.get('option_name')))
    if opt_id:
        for o in options:
            if isinstance(o, dict) and str(o.get('id')) == opt_id:
                    return o
    if opt_name:
        for o in options:
            if isinstance(o, dict) and norm_text(o.get('title_ru') or o.get('title_en')) == opt_name:
                    return o
    return None
async def plati_option_info(client: Any, pid: int, cfg: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    # ***<module>.plati_option_info: Failure: Different control flow
    opt_id = str(cfg.get('option_id') or '').strip()
    target_name = norm_text(cfg.get('option_name'))
    if not is_ascii_positive_digits(opt_id) and (not target_name):
        return
    else:
        listed = await client.list_options(pid)
        if not isinstance(listed, list):
            return
        else:
            selectable = [item for item in listed if isinstance(item, dict) and item.get('id') is not None and (str(item.get('type') or '').strip().lower() not in TEXT_OPTION_TYPES)]
            if is_ascii_positive_digits(opt_id):
                for item in selectable:
                    if str(item['id']) == opt_id:
                        info = await client.option_info(int(opt_id))
                        if isinstance(info, dict):
                            return {'id': int(opt_id), **info}
                        else:
                            break
            if target_name:
                for item in selectable:
                    if norm_text(_locale_text(item.get('name'))) != target_name:
                        continue
                    else:
                        if not is_ascii_positive_digits(str(item['id']).strip()):
                            continue
                        else:
                            info = await client.option_info(int(item['id']))
                            if isinstance(info, dict):
                                return {'id': int(item['id']), **info}
            return None
def ggsel_variant_name(v: Dict[str, Any]) -> str:
    return str(v.get('title_ru') or v.get('title_en') or v['id'])
def plati_variant_name(v: Dict[str, Any]) -> str:
    return _locale_text(v.get('name')) or str(v['variant_id'])
def plati_variant_payload(cur: Dict[str, Any], *, visible: bool) -> Dict[str, Any]:
    return {'name': cur.get('name'), 'type': cur.get('type'), 'rate': cur.get('rate'), 'default': bool(cur.get('is_default')), 'visible': visible, 'order': cur.get('order')}
@dataclass
class VisibilityPlan:
    hide_whole_lot: bool = False
    whole_lot_reason: str = ''
    to_hide: List[str] = field(default_factory=list)
    to_show: List[str] = field(default_factory=list)
    stale: Set[str] = field(default_factory=set)
    by_id: Dict[str, Dict[str, Any]] = field(default_factory=dict)
pass
def _match_live(rule: OptionServiceRule, live_vs: List[Dict[str, Any]], id_field: str, name_fn: Callable[[Dict[str, Any]], str], claimed_ids: Optional[Set[str]]) -> Optional[Dict[str, Any]]:
    # ***<module>._match_live: Failure: Different control flow
    if rule.variant_id:
        for v in live_vs:
            if str(v.get(id_field)) == rule.variant_id:
                return v
    target = clean_variant_text(rule.variant_name)
    if not target:
        return
    else:
        kinds = [(v, name_match_kind(rule.variant_name, [name_fn(v)])) for v in live_vs if str(v.get(id_field)) not in (claimed_ids or set()) or str(v.get(id_field)) == rule.variant_id]
        exact = [v for v, k in kinds if k == 'exact']
        if exact:
            return exact[0] if len(exact) == 1 else None
        else:
            candidates = [(v, k) for v, k in kinds if k in ['name', 'price']]
            if len(candidates) == 1 and candidates[0][1] == 'name':
                return candidates[0][0]
            else:
                return None
@False
def plan_variant_sync(rules: List[OptionServiceRule], live_vs: List[Dict[str, Any]], broken: Dict[str, Tuple[OptionServiceRule, str]], healthy_keys: Set[str], unknown_keys: Set[str], hidden_marks: Set[str], *, id_field: str, name_fn: Callable[[Dict[str, Any]], str], is_visible_fn: Callable[[Dict[str, Any]], bool], restore_only: bool, other_market: bool) -> VisibilityPlan:
    by_id = {str(v[id_field]): v for v in live_vs}
    broken_live = {}
    broken_missing = []
    healthy_live = set()
    unknown_live = set()
    mapped_live = set()
    claimed = {x.variant_id for x in rules if x.variant_id}
    bound_rules = [r for r in rules if r.service_id]
    for r in bound_rules:
        lv = _match_live(r, live_vs, id_field, name_fn, claimed)
        key = r.key()
        if lv is not None:
            mapped_live.add(str(lv[id_field]))
        if key in broken:
            if lv is None:
                broken_missing.append(r)
            else:
                broken_live[str(lv[id_field])] = (r, lv)
        else:
            if lv is not None:
                vid = str(lv[id_field])
                if key in healthy_keys:
                    healthy_live.add(vid)
                else:
                    if key in unknown_keys:
                        unknown_live.add(vid)
    if not restore_only and broken:
        if broken_missing:
            why = '; '.join((f'{r.label()}: {broken[r.key()][1]}' for r in broken_missing))
            return VisibilityPlan(hide_whole_lot=True, whole_lot_reason=why, by_id=by_id)
        else:
            for r, lv in broken_live.values():
                if lv.get('is_default'):
                    why = tr('недоступен основной вариант «{name}»: {reason}', name=r.label(), reason=broken[r.key()][1])
                    return VisibilityPlan(hide_whole_lot=True, whole_lot_reason=why, by_id=by_id)
            visible_ids = {vid for vid, lv in by_id.items() if is_visible_fn(lv)}
            if not visible_ids or visible_ids.issubset(set(broken_live)):
                reasons = '; '.join((f'{r.label()}: {why}' for r, why in broken.values()))
                return VisibilityPlan(hide_whole_lot=True, whole_lot_reason=tr('недоступны все активные варианты лота: {reason}', reason=reasons), by_id=by_id)
    to_hide = [vid for vid, (_r, lv) in broken_live.items() if not restore_only and is_visible_fn(lv)]
    to_show = []
    stale = set()
    for vid in hidden_marks:
        if not restore_only and (vid in broken_live or vid in unknown_live):
                continue
        if not restore_only and vid in mapped_live and (vid not in healthy_live):
                    continue
        lv = by_id.get(vid)
        if lv is None:
            if not other_market:
                stale.add(vid)
        else:
            if is_visible_fn(lv):
                stale.add(vid)
            else:
                to_show.append(vid)
    return VisibilityPlan(to_hide=to_hide, to_show=to_show, stale=stale, by_id=by_id)
# return (False,)
def needs_marketplace_sync(rules: List[OptionServiceRule], broken: Dict[str, Tuple[OptionServiceRule, str]], healthy_keys: Set[str], hidden_marks: List[str], restore_only: bool, both_markets: bool) -> bool:
    hidden_set = set(hidden_marks)
    if restore_only:
        return bool(hidden_set)
    else:
        if not broken and (not hidden_set):
            return False
        else:
            if both_markets:
                return True
            else:
                if any((not r.variant_id or r.variant_id not in hidden_set for r, _why in broken.values())):
                    return True
                else:
                    if not hidden_set:
                        return False
                    else:
                        bound_rules = [r for r in rules if r.service_id]
                        if any((not r.variant_id for r in bound_rules)):
                            return True
                        else:
                            rule_vids = {r.variant_id for r in bound_rules}
                            healthy_vids = {r.variant_id for r in bound_rules if r.key() in healthy_keys}
                            return any((vid in healthy_vids or vid not in rule_vids for vid in hidden_set))