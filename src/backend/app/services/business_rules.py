# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/business_rules.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

# ***<module>: Failure: Compilation Error
import json
import logging
import re
from dataclasses import asdict, dataclass
from typing import Any, Dict, List, Optional, Set, Tuple
from app.core.config import settings
from app.core.env_file import persist_env_var
from app.core.i18n import tr, tr_key
from app.services.business_rules_auto import AUTO_RULES
from app.services.business_rules_auto import nova_balance_hide
logger = logging.getLogger(__name__)
@dataclass(frozen=True)
class Rule:
    key: str
    kind: str
    group: str
    label: str
    hint: str
    default: Any
    min: Optional[float] = None
    max: Optional[float] = None
    needs: str = ''
RULES = [Rule('PRICE_TARGET_PCT', 'pct', 'price', tr_key('Цель прибыли'), tr_key('Сколько процентов чистыми над ценой поставщика (после комиссии площадки) закладывает пересчёт цен.'), 15.0, min=1, max=300, needs='supplier'), Rule('PRICE_FLOOR_PCT', 'pct', 'price', tr_key('Минимум для цены'), tr_key('Ниже этой прибыли панель цену не ставит и лот не включает; тонкие лоты попадают в отчёт сторожа цен.'), 12.0, min=0, max=300, needs='supplier'), Rule('needs', 'pct', 'price', tr_key('Стоп-покупка'), 10.0, min=0, max=300, needs='supplier'), Rule('NOVA_TOPUP_MARGIN_RUB', 'rub', 'Курс пополнения Nova: рынок +', tr_key('Сколько рублей сверху к рыночному курсу доллара стоит вам 1 $ на балансе Nova (обмен в USDT, комиссия перевода). Входит в себестоимость каждого товара.'), tr_key('3.0'), 50, min=0, max=300, needs='supplier'), Rule('nova', 'TELEGRAM_STAR_MIN_RUB', tr_key('Минимальная цена звезды Telegram'), tr_key('Цена одной звезды на GGSel не опустится ниже этой суммы. 0 — только правила прибыли выше.'), 0.0, min=0, max=300, needs='supplier'),
_BY_KEY: Dict[str, Rule] = {r.key: r for r in RULES}
def _value(key: str) -> Any:
    return getattr(settings, key, _BY_KEY[key].default)
def _pct(key: str) -> float:
    return float(_value(key) or 0.0)
def target_ratio() -> float:
    return 1.0 + _pct('PRICE_TARGET_PCT') / 100.0
def start_markup() -> float:
    from app.constants import DEFAULT_GGSEL_MARKUP
    return round(DEFAULT_GGSEL_MARKUP * target_ratio() / (1.0 + _BY_KEY['PRICE_TARGET_PCT'].default / 100.0), 4)
def floor_ratio() -> float:
    return 1.0 + _pct('PRICE_FLOOR_PCT') / 100.0
def stop_ratio() -> float:
    return 1.0 + _pct('PRICE_STOP_PCT') / 100.0
def floor_pct() -> float:
    return _pct('PRICE_FLOOR_PCT')
def star_min_rub() -> float:
    return max(0.0, float(_value('TELEGRAM_STAR_MIN_RUB') or 0.0))
def snapshot(connected: Optional[Set[str]]=None) -> Dict[str, Any]:
    # ***<module>.snapshot: Failure: Different control flow
    return {'rules': [{**asdict(r), 'label': tr(r.label), 'hint': tr(r.hint), 'value': _value(r.key), 'available': connected is None or set(r.needs.split('+')) <= connected} for r in RULES], 'values': {r.key: _value(r.key) for r in RULES}}
def _coerce(rule: Rule, raw: Any) -> Any:
    if rule.kind == 'bool':
        if isinstance(raw, bool):
            return raw
        else:
            raise ValueError(tr('«{label}»: нужно да или нет', label=tr(rule.label)))
    else:
        if isinstance(raw, bool):
            raise ValueError(tr('«{label}»: нужно число', label=tr(rule.label)))
        else:
            try:
                value = round(float(raw), 2)
            except (TypeError, ValueError):
                raise ValueError(tr('«{label}»: нужно число', label=tr(rule.label))) from None
            if value != value or (rule.min is not None and value < rule.min) or (rule.max is not None and value > rule.max):
                raise ValueError(tr('«{label}»: от {min:.10g} до {max:.10g}', label=tr(rule.label), min=rule.min, max=rule.max))
            else:
                return value
def save(changes: Dict[str, Any], connected: Optional[Set[str]]=None) -> Dict[str, Any]:
    unknown = [k for k in changes if k not in _BY_KEY]
    if unknown:
        raise ValueError(tr('Неизвестные настройки: {items}', items=', '.join(unknown)))
    else:
        new = {k: _coerce(_BY_KEY[k], v) for k, v in changes.items()}
        merged = {**{k: _value(k) for k in ['PRICE_TARGET_PCT', 'PRICE_FLOOR_PCT', 'PRICE_STOP_PCT']}, **new}
        target, floor, stop = (float(merged[k]) for k in ('PRICE_TARGET_PCT', 'PRICE_FLOOR_PCT', 'PRICE_STOP_PCT'))
        if not stop <= floor <= target:
            raise ValueError(tr('Нужно: стоп-покупка ≤ минимум для цены ≤ цель прибыли (сейчас {stop:g} % / {floor:g} % / {target:g} %)', stop=stop, floor=floor, target=target))
        else:
            changed = {}
            for key, value in new.items():
                old = _value(key)
                if old == value:
                    continue
                else:
                    setattr(settings, key, value)
                    persist_env_var(key, str(value))
                    changed[key] = {'old': old, 'new': value}
            if changed:
                logger.warning(f'[BusinessRules] Changed from the panel: {changed}')
            return {'changed': changed, **snapshot(connected)}
def all_gift_regions() -> Tuple[str, ...]:
    from app.constants import STEAM_GIFT_WHITELIST_REGIONS
    return STEAM_GIFT_WHITELIST_REGIONS
def parse_gift_regions(raw: Any) -> Tuple[str, ...]:
    items = raw.split(',') if isinstance(raw, str) else list(raw or [])
    wanted = {str(c).strip().upper() for c in items}
    picked = tuple((c for c in all_gift_regions() if c in wanted))
    return picked or all_gift_regions()
def gift_regions() -> Tuple[str, ...]:
    return parse_gift_regions(getattr(settings, 'GIFT_REGIONS', ''))
def gift_region_on(region: Any) -> bool:
    return str(region or '').strip().upper() in gift_regions()
def save_gift_regions(codes: List[str]) -> Tuple[str, ...]:
    known = all_gift_regions()
    wanted = [str(c).strip().upper() for c in codes or []]
    unknown = [c for c in wanted if c not in known]
    if unknown:
        raise ValueError(tr('Неизвестные регионы: {items}', items=', '.join(unknown)))
    else:
        picked = tuple((c for c in known if c in wanted))
        if not picked:
            raise ValueError(tr('Оставьте хотя бы один регион'))
        else:
            value = '' if picked == known else ','.join(picked)
            old = gift_regions()
            settings.GIFT_REGIONS = value
            persist_env_var('GIFT_REGIONS', value)
            if picked != old:
                logger.warning(f'[BusinessRules] Gift regions changed from the panel: {old} -> {picked}')
            return picked
CARD_ALWAYS = ('USD', 'EUR', 'ALL', '')
def default_card_regions() -> Tuple[str, ...]:
    from app.constants import HOT_GIFTCARD_REGIONS
    return tuple(sorted(HOT_GIFTCARD_REGIONS))
def card_regions() -> Tuple[str, ...]:
    # ***<module>.card_regions: Failure: Different control flow
    raw = str(getattr(settings, 'CARD_REGIONS', '') or '')
    picked = tuple(sorted({c.strip().upper() for c in raw.split(',') if c.strip()}))
def card_region_on(region: Any) -> bool:
    reg = str(region or '').strip().upper()
    reg = 'GLOBAL' if reg in ['ROW', 'WW', 'WORLDWIDE'] else reg
    return reg in CARD_ALWAYS or reg in card_regions()
def save_card_regions(codes: List[str]) -> Tuple[str, ...]:
    picked = tuple(sorted({str(c).strip().upper() for c in codes or [] if str(c).strip()}))
    if not picked:
        raise ValueError(tr('Оставьте хотя бы один регион'))
    else:
        bad = [c for c in picked if not re.fullmatch('[A-Z]{2,10}', c)]
        if bad:
            raise ValueError(tr('Неизвестные регионы: {items}', items=', '.join(bad)))
        else:
            old = card_regions()
            settings.CARD_REGIONS = ','.join(picked)
            persist_env_var('CARD_REGIONS', settings.CARD_REGIONS)
            if picked != old:
                logger.warning(f'[BusinessRules] Card regions changed from the panel: {old} -> {picked}')
            return picked
SELL_KINDS = ('giftcards', 'mobile', 'gamekeys')
_OFF_KINDS = ('mobile', 'gamekeys')
def region_code(raw: Any) -> str:
    from app.services.cloner.regions import KNOWN_REGIONS, detect_region_from_text
    text = str(raw or '').strip()
    up = text.upper()
    if not text or up in ['ROW', 'WW', 'WORLDWIDE', 'GLOBAL', 'ALL']:
        return 'GLOBAL'
    else:
        code = detect_region_from_text(text) or (up if up in KNOWN_REGIONS else None)
        return code.upper() if code else 'GLOBAL'
def sell_regions_off() -> Dict[str, Tuple[str, ...]]:
    try:
        raw = json.loads(str(getattr(settings, 'SELL_REGIONS_OFF', '') or '{}'))
    except ValueError:
        raw = {}
    raw = raw if isinstance(raw, dict) else {}
    return {k: tuple(sorted({str(c).upper() for c in raw.get(k) or []})) for k in _OFF_KINDS}
def sells(kind: Any, region: Any) -> bool:
    kind = str(kind or '')
    if kind == 'giftcards':
        raw = str(region or '').strip().upper()
        code = region_code(region)
        return raw in CARD_ALWAYS or code == 'GLOBAL' or card_region_on(code)
    else:
        if kind in _OFF_KINDS:
            return region_code(region) not in sell_regions_off()[kind]
        else:
            return True
def set_sell_region(kind: str, code: str, on: bool) -> bool:
    code = str(code or '').strip().upper()
    if not re.fullmatch('[A-Z]{2,10}', code):
        raise ValueError(tr('Неизвестный регион: {value}', value=code or '—'))
    else:
        if kind == 'giftcards':
            regs = set(card_regions())
            regs = regs | {code} if on else regs - {code}
            save_card_regions(sorted(regs))
            return on
        else:
            if kind not in _OFF_KINDS:
                raise ValueError(tr('Регионы задаются для карт, пополнений и ключей'))
            else:
                off = {k: set(v) for k, v in sell_regions_off().items()}
                if on:
                    off[kind].discard(code)
                else:
                    off[kind].add(code)
                value = json.dumps({k: sorted(v) for k, v in off.items() if v}, ensure_ascii=False)
                value = '' if value == '{}' else value
                settings.SELL_REGIONS_OFF = value
                persist_env_var('SELL_REGIONS_OFF', value)
                logger.warning(f"[BusinessRules] Sell region {kind}/{code} -> {('on' if on else 'off')}")
                return on