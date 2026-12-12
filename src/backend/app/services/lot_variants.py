# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/lot_variants.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from dataclasses import dataclass
from dataclasses import field as dc_field
from typing import Any, Dict, Iterable, List, Optional, Tuple
from app.core.i18n import tr
TOL = 0.005
_DG_TYPES = {'priceplus': ('rub', 1.0), 'priceminus': ('rub', -1.0), 'percentplus': ('pct', 1.0), 'percentminus': ('pct', -1.0)}
@dataclass
class VariantOp:
    option_id: Any
    variant_id: Any
    title: str
    new_delta: Optional[float] = None
    visible: Optional[bool] = None
    is_default: Optional[bool] = None
    was_visible: Optional[bool] = dc_field(default=None, compare=False)
    was_delta: Optional[float] = dc_field(default=None, compare=False)
def buyer_price(base: float, delta: float, unit: str) -> float:
    if unit == 'pct':
        return round(base * (1.0 + delta / 100.0), 2)
    else:
        return round(base + delta, 2)
def delta_for_price(base: float, price: float, unit: str) -> float:
    if unit == 'pct':
        if base <= 0:
            raise ValueError('percent surcharge needs a base price')
        else:
            return round((price / base - 1.0) * 100.0, 2)
    else:
        if unit == 'rub':
            return round(price - base, 2)
        else:
            raise ValueError(f'unknown unit {unit!r}')
def _money(value: float) -> float:
    return round(value, 2) + 0.0
def _option_type(raw: Any) -> str:
    kind = str(raw or '').strip().lower()
    if kind.startswith('radio'):
        return 'radio'
    else:
        if kind.startswith('check'):
            return 'checkbox'
        else:
            return kind
def _variant(vid: Any, title: str, delta: float, unit: str, base: float, fee: float, default: bool, visible: bool, editable: bool) -> Dict[str, Any]:
    price = buyer_price(base, delta, unit)
    return {'id': vid, 'title': title, 'delta': _money(delta), 'unit': unit, 'buyer_price': _money(price), 'payout': _money(price * (1.0 - fee)), 'is_default': default, 'visible': visible, 'editable': editable}
def normalize_ggsel(options: Any, base: float, fee: float) -> List[Dict[str, Any]]:
    out = []
    for opt in options or []:
        if not isinstance(opt, dict):
            continue
        else:
            variants = []
            for v in opt.get('variants') or []:
                if not isinstance(v, dict) or v.get('id') is None:
                    continue
                else:
                    price = float(v.get('price') or 0.0)
                    delta = -price if v.get('impact_type') == 'decrease' else price
                    unit = 'pct' if v.get('discount_type') == 'percent' else 'rub'
                    status = str(v.get('status') or 'active')
                    variants.append(_variant(v['id'], str(v.get('title_ru') or v.get('title_en') or v['id']), delta, unit, base, fee, bool(v.get('is_default')), status == 'active', status in ('active', 'hidden')))
            if variants:
                title = str(opt.get('title_ru') or opt.get('title_en') or opt.get('id'))
                out.append({'id': opt.get('id'), 'title': title, 'type': _option_type(opt.get('type')), 'variants': variants})
    return out
def _locale_text(value: Any) -> str:
    if isinstance(value, list):
        items = [x for x in value if isinstance(x, dict) and x.get('value')]
        ru = next((x for x in items if str(x.get('locale') or '').lower().startswith('ru')), None)
        pick = ru or (items[0] if items else None)
        return str(pick['value']) if pick else ''
    else:
        return str(value or '')
def truthy(value: Any) -> bool:
    return str(value).strip().lower() in ['1', 'true', 'yes']
def normalize_digiseller(infos: Any, base: float, fee: float) -> List[Dict[str, Any]]:
    out = []
    for info in infos or []:
        if not isinstance(info, dict):
            continue
        else:
            variants = []
            for v in info.get('variants') or []:
                if not isinstance(v, dict) or v.get('variant_id') is None:
                    continue
                else:
                    rate = float(v.get('rate') or 0.0)
                    known = _DG_TYPES.get(str(v.get('type') or '').strip().lower())
                    unit, sign = known or ('rub', 1.0)
                    variants.append(_variant(int(v['variant_id']), _locale_text(v.get('name')) or str(v['variant_id']), sign * rate, unit, base, fee, bool(v.get('is_default')), truthy(v.get('visible', True)), known is not None))
            if variants:
                oid = info.get('id', info.get('option_id'))
                out.append({'id': int(oid) if oid is not None else None, 'title': _locale_text(info.get('name')) or str(oid), 'type': _option_type(info.get('type')), 'variants': variants})
    return out
def _error(option_id: Any, variant_id: Any, title: str, reason: str) -> Dict[str, Any]:
    return {'option_id': option_id, 'variant_id': variant_id, 'title': title, 'reason': reason}
def _merge(requested: Iterable[Dict[str, Any]]) -> Tuple[Dict[Tuple[str, str], Dict[str, Any]], List[Dict[str, Any]]]:
    merged = {}
    errors = []
    for entry in requested:
        oid, vid = (entry.get('option_id'), entry.get('variant_id'))
        if entry.get('buyer_price') is not None and entry.get('delta') is not None:
                errors.append(_error(oid, vid, '', tr('Укажите либо итоговую цену, либо надбавку, не оба поля сразу')))
                continue
        slot = merged.setdefault((str(oid), str(vid)), {'option_id': oid, 'variant_id': vid})
        for field in ['buyer_price', 'delta']:
            if entry.get(field) is not None:
                slot.pop('buyer_price', None)
                slot.pop('delta', None)
                slot[field] = float(entry[field])
        for field in ['visible', 'is_default']:
            if entry.get(field) is not None:
                slot[field] = bool(entry[field])
    return (merged, errors)
def plan_changes(options: List[Dict[str, Any]], requested: List[Dict[str, Any]], base: float, default_without_surcharge: bool=False) -> Tuple[List[VariantOp], List[Dict[str, Any]]]:
    by_option = {str(o['id']): o for o in options}
    merged, errors = _merge(requested)
    ops = []
    wants_default = {}
    for (oid, vid), want in merged.items():
        if want.get('is_default') is True:
            wants_default[oid] = vid
    for (oid, vid), want in merged.items():
        opt = by_option.get(oid)
        live = next((v for v in (opt or {}).get('variants', []) if str(v['id']) == vid), None)
        if opt is None or live is None:
            errors.append(_error(want['option_id'], want['variant_id'], '', tr('Такого варианта нет на площадке')))
            continue
        else:
            op = VariantOp(opt['id'], live['id'], live['title'], was_visible=live['visible'], was_delta=live['delta'])
            problem = _fill(op, opt, live, want, base, str(wants_default.get(oid)) if oid in wants_default else None)
            if problem:
                errors.append(_error(op.option_id, op.variant_id, op.title, problem))
            else:
                if op.new_delta is None and op.visible is None and (op.is_default is None):
                            continue
                if not live['editable']:
                    errors.append(_error(op.option_id, op.variant_id, op.title, tr('Этот вариант нельзя править через API')))
                else:
                    ops.append(op)
    errors += _default_conflicts(options, ops, by_option)
    if default_without_surcharge:
        errors += _zero_default_conflicts(ops, by_option)
    if errors:
        bad = {(str(e['option_id']), str(e['variant_id'])) for e in errors}
        ops = [o for o in ops if (str(o.option_id), str(o.variant_id)) not in bad]
    return (ops, errors)
def _fill(op: VariantOp, opt: Dict[str, Any], live: Dict[str, Any], want: Dict[str, Any], base: float, new_default: Optional[str]) -> str:
    if 'buyer_price' in want or 'delta' in want:
        try:
            delta = want['delta'] if 'delta' in want else delta_for_price(base, want['buyer_price'], live['unit'])
        except ValueError:
            return tr('Не удалось посчитать надбавку из цены')
        if buyer_price(base, delta, live['unit']) <= 0:
            return tr('Цена варианта должна быть больше нуля')
        else:
            if abs(delta - live['delta']) > TOL:
                op.new_delta = round(delta, 2)
    if 'visible' in want and want['visible'] != live['visible']:
            op.visible = want['visible']
    if want.get('is_default') is True and (not live['is_default']):
            if opt['type'] != 'radio':
                return tr('«По умолчанию» бывает только в списке с выбором одного варианта')
            else:
                op.is_default = True
    if want.get('is_default') is False and live['is_default'] and (new_default is None):
        return tr('Нельзя снять «по умолчанию» — выберите другой вариант по умолчанию')
    else:
        return ''
def _default_conflicts(options: List[Dict[str, Any]], ops: List[VariantOp], by_option: Dict[str, Dict[str, Any]]) -> List[Dict[str, Any]]:
    errors = []
    changed = {(str(o.option_id), str(o.variant_id)): o for o in ops}
    for oid, opt in by_option.items():
        moved = next((o for o in ops if str(o.option_id) == oid and o.is_default), None)
        for v in opt['variants']:
            op = changed.get((oid, str(v['id'])))
            is_default = moved is None and v['is_default'] or (moved is not None and op is moved)
            visible = op.visible if op is not None and op.visible is not None else v['visible']
            if is_default and (not visible) and (op is not None or moved is not None):
                        errors.append(_error(opt['id'], v['id'], v['title'], tr('Вариант по умолчанию нельзя скрыть')))
    return errors
def _zero_default_conflicts(ops: List[VariantOp], by_option: Dict[str, Dict[str, Any]]) -> List[Dict[str, Any]]:
    errors = []
    for oid, opt in by_option.items():
        group = [o for o in ops if str(o.option_id) == oid]
        if opt['type'] != 'radio' or not group:
            continue
        else:
            moved = next((o for o in group if o.is_default), None)
            if moved is not None:
                delta = moved.new_delta if moved.new_delta is not None else moved.was_delta or 0.0
                if abs(delta) > TOL:
                    reason = tr('На GGSel вариант по умолчанию стоит как базовая цена (надбавка 0). Чтобы сделать его по умолчанию, поставьте ему цену, равную базовой, или поменяйте базовую цену лота')
                    errors.append(_error(moved.option_id, moved.variant_id, moved.title, reason))
                continue
            else:
                defaults = {str(v['id']) for v in opt['variants'] if v['is_default']}
                for o in group:
                    if str(o.variant_id) in defaults and o.new_delta is not None and (abs(o.new_delta) > TOL):
                                reason = tr('Цену варианта по умолчанию на GGSel меняет базовая цена лота')
                                errors.append(_error(o.option_id, o.variant_id, o.title, reason))
    return errors
def unconfirmed(ops: List[VariantOp], options_after: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    shown = {(str(o['id']), str(v['id'])): v for o in options_after for v in o['variants']}
    defaults = {str(o['id']): sum((1 for v in o['variants'] if v['is_default'])) for o in options_after}
    bad = []
    for op in ops:
        now = shown.get((str(op.option_id), str(op.variant_id)))
        if now is None:
            bad.append(_error(op.option_id, op.variant_id, op.title, tr('Вариант не найден на площадке после записи')))
            continue
        else:
            why = []
            expected = op.new_delta if op.new_delta is not None else op.was_delta
            if expected is not None and abs(now['delta'] - expected) > TOL:
                    why.append(tr('цена не сохранилась (на площадке {price} ₽)', price=now['buyer_price']))
            if op.visible is not None and now['visible'] != op.visible:
                why.append(tr('видимость не сохранилась'))
            else:
                if op.visible is None and op.was_visible is False and now['visible']:
                            why.append(tr('вариант остался видимым — скройте его на сайте площадки'))
            if op.is_default and (not now['is_default']):
                why.append(tr('«по умолчанию» не сохранилось'))
            else:
                if op.is_default and defaults.get(str(op.option_id), 0) > 1:
                        why.append(tr('прежний вариант тоже остался «по умолчанию»'))
            if why:
                bad.append(_error(op.option_id, op.variant_id, op.title, '; '.join(why)))
    return bad