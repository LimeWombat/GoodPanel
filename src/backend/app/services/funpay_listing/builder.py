# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/funpay_listing/builder.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

# ***<module>: Failure: Compilation Error
import json
import re
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Mapping, Optional, Sequence, Tuple
from app.constants import MIN_GGSEL_SELLING_PRICE
from app.services import business_rules
from app.services.funpay_listing import buyer_fields, texts
from app.services.funpay_listing.spec import INPUT_NONE, INPUT_PLAYER_ID, INPUT_STEAM_FRIEND_LINK, INPUT_STEAM_LOGIN, INPUT_TG_USERNAME, FunPayLotSpec
NODE_STEAM_GIFTS = 211
NODE_STEAM_KEYS = 1008
NODE_OTHER_GAME_KEYS = 1043
NODE_STEAM_TOPUP = 1086
NODE_TG_STARS = 2418
NODE_TG_PREMIUM = 1391
MIN_LOT_PRICE_RUB = MIN_GGSEL_SELLING_PRICE
GIFT_REGION_SELECT = {'RU': 'Россия', 'KZ': 'Казахстан', 'UA': 'Украина', 'TR': 'Турция', 'AR': 'Аргентина', 'CIS': 'СНГ', 'BY': 'Другой регион'}
STARS_PACKAGES = (100, 250, 500, 1000, 2500)
MAX_CARD_DENOMS = 3
MAX_MOBILE_PACKAGES = 4
AUTO_PACKAGE_CAP = 30
MOBILE_PACKAGE_CAPS = {'mobile_legends_ru': 40, 'pubg_mobile_auto': 40, 'genshin_impact_global': 40, 'honkai_star_rail_global': 40}
class Skip(Exception):
    pass
Schema = Mapping[str, Any]
@dataclass
class BuildResult:
    specs: List[FunPayLotSpec]
    skipped: List[Tuple[int, str, str]]
    problems: List[str] = field(default_factory=list)
def _select(schema: Schema, name: str) -> List[Dict[str, str]]:
    for sel in schema.get('selects') or []:
        if sel.get('name') == name:
            return [o for o in sel.get('options') or [] if o.get('value')]
    return []
def _norm_label(text: str) -> str:
    return re.sub('[^\\w\\s().,+\\-]', '', text or '').strip().lower()
def opt(schema: Schema, name: str, wanted: str) -> str:
    full = name if name.startswith('fields[') or name == 'server_id' else f'fields[{name}]'
    options = _select(schema, full)
    if not options:
        raise Skip(f'в разделе нет поля {full}')
    else:
        w = _norm_label(wanted)
        for o in options:
            if _norm_label(o['value']) == w or _norm_label(o.get('label') or '') == w:
                return o['value']
        raise Skip(f'в поле {full} нет варианта «{wanted}»')
def opt_matching(schema: Schema, name: str, pred: Callable[[str], bool]) -> Optional[str]:
    full = f'fields[{name}]'
    for o in _select(schema, full):
        if pred((o.get('label') or o['value']).strip()):
            return o['value']
    return
def has_input(schema: Schema, name: str) -> bool:
    full = f'fields[{name}]'
    return any((i.get('name') == full for i in schema.get('inputs') or []))
def _other_option(schema: Schema, name: str) -> Optional[str]:
    return opt_matching(schema, name, lambda lbl: lbl.lower().startswith('другое'))
def _get(lot: Any, attr: str, default: Any=None) -> Any:
    if isinstance(lot, Mapping):
        return lot.get(attr, default)
    else:
        return getattr(lot, attr, default)
def _options(lot: Any) -> List[Dict[str, Any]]:
    try:
        data = json.loads(_get(lot, 'custom_options') or '[]')
    except (TypeError, ValueError):
        return []
    if isinstance(data, list):
        return [g for g in data if isinstance(g, dict)]
    else:
        return []
def _main_variants(lot: Any, marker: str) -> List[Dict[str, Any]]:
    for g in _options(lot):
        vs = g.get('variants') or []
        if g.get('type') == 'radio_button' and any((marker in v for v in vs)):
                return vs
    return []
def _text_inputs(lot: Any) -> List[str]:
    return [g.get('title_ru') or '' for g in _options(lot) if g.get('type') == 'text']
def _variant_price(base: float, v: Dict[str, Any]) -> float:
    delta = float(v.get('price') or 0.0)
    return round(base - delta if v.get('impact_type') == 'decrease' else base + delta, 2)
def _variant_cost(lot: Any, v: Dict[str, Any], default_usd: Optional[float]) -> float:
    base_rub = float(_get(lot, 'wholesale_cost_rub') or 0.0)
    w = v.get('wholesale_usd')
    if w and default_usd:
        return round(base_rub * float(w) / float(default_usd), 2)
    else:
        return base_rub
def _default_usd(variants: Sequence[Dict[str, Any]]) -> Optional[float]:
    for v in variants:
        if v.get('is_default'):
            return v.get('wholesale_usd')
    return variants[0].get('wholesale_usd') if variants else None
def _nova_cost(nova: Optional[Mapping[str, Any]], price_usd: Any) -> float:
    if not nova or price_usd in (None, ''):
        return 0.0
    else:
        return round(float(price_usd) * float(nova.get('usd_rub') or 0), 2)
def _check_price(price: float, cost: float, unit: bool=False) -> None:
    if not unit and price < MIN_LOT_PRICE_RUB:
        raise Skip(f'цена {price} ₽ ниже {MIN_LOT_PRICE_RUB:g} ₽')
    else:
        if cost and price < cost * business_rules.floor_ratio():
                raise Skip(f'цена {price} ₽ не покрывает опт {cost} ₽ ×{business_rules.floor_ratio():g}')
def _amount(text: str) -> Optional[float]:
    m = re.search('(\\d[\\d\\s]*(?:[.,]\\d+)?)', text or '')
    if not m:
        return
    else:
        return float(m.group(1).replace(' ', '').replace(',', '.'))
def _base_spec(lot: Any, key: str, category: str, node: int, fields: Dict[str, str], t: Dict[str, str], price: float, cost: float, meta: Dict[str, Any]) -> FunPayLotSpec:
    return FunPayLotSpec(key=key, source_lot_id=int(_get(lot, 'id') or 0), category=category, node_id=node, fields=fields, summary_ru=t['summary_ru'], summary_en=t['summary_en'], desc_ru=t['desc_ru'], desc_en=t['desc_en'], payment_msg_ru=t['payment_msg_ru'], payment_msg_en=texts.pay_en(t['payment_msg_en'], t['payment_msg_ru']), price=price, wholesale_rub=cost, game_name=_get(lot, 'game_name') or '', image_url=_get(lot, 'image_url'), meta={'node_id': node, 'fields': fields, 'source_lot_id': int(_get(lot, 'id') or 0), **meta})
EDITION_WORDS = re.compile('(?i)\\b(edition|editon|издание|pack|license|bundle|collection|dlc|upgrade|deluxe|gold|ultimate|goty|game of the year|anniversary|premium|complete|definitive|season pass|pass)\\b')
def is_base_offer(spec: FunPayLotSpec) -> bool:
    if spec.category == 'gamekeys':
        return not spec.meta.get('edition') and (not spec.meta.get('is_dlc'))
    else:
        return not EDITION_WORDS.search(spec.meta.get('nova_name') or '')
def build_gifts(lot: Any, schemas: Mapping[int, Schema], nova: Optional[Mapping[str, Any]]=None) -> List[FunPayLotSpec]:
    # ***<module>.build_gifts: Failure detected at line number 155 and instruction offset 614: Different bytecode
    schema = schemas[NODE_STEAM_GIFTS]
    variants = _main_variants(lot, 'region_code')
    if not variants:
        raise Skip('у гифта нет вариантов регионов')
    else:
        app_id = int(re.sub('\\D', '', str(_get(lot, 'nova_item_id') or '')) or 0)
        if not app_id:
            raise Skip('нет app_id Steam')
        else:
            base = float(_get(lot, 'selling_price_rub') or 0.0)
            d_usd = _default_usd(variants)
            game = _get(lot, 'game_name') or ''
            sub_ids = {int(v.get('sub_id') or _get(lot, 'nova_key_id') or 0) for v in variants}
            if len(sub_ids) != 1 or 0 in sub_ids:
                raise Skip(f'в лоте гифта не одно издание Steam: sub_id {sorted(sub_ids)}')
            else:
                sub_id = sub_ids.pop()
                edition = {}
                if nova is not None:
                    edition = (nova.get('gifts', {}).get(app_id) or {}).get(sub_id) or {}
                    if not edition:
                        raise Skip(f'Nova не продаёт издание sub_id {sub_id} (app {app_id})')
                    else:
                        game = edition['name']
                order = {c: i for i, c in enumerate(texts.REGION_ORDER)}
                specs = []
                for v in sorted(variants, key=lambda x: order.get(x.get('region_code'), 99)):
                    region = v.get('region_code')
                    if region not in GIFT_REGION_SELECT or not business_rules.gift_region_on(region):
                        continue
                    else:
                        price = _variant_price(base, v)
                        cost = _variant_cost(lot, v, d_usd)
                        if nova is not None:
                            if region not in edition['regions']:
                                continue
                            else:
                                cost = max(cost, _nova_cost(nova, edition['regions'][region]))
                        try:
                            _check_price(price, cost)
                        except Skip:
                            pass
                        else:
                            fields = {'fields[region]': opt(schema, 'region', GIFT_REGION_SELECT[region])}
                            specs.append(_base_spec(lot, f"{_get(lot, 'id')}:{region}", 'steam_gifts', NODE_STEAM_GIFTS, fields, texts.gift_texts(game, game, region), {'item_type': price, 'app_id': cost, 'sub_id': 'steam_gift', 'region': app_id, 'delivers': sub_id, 'nova_name': region, 'ggsel_game': f'подарок Steam — {game}', 'input': game, 'nova_item_id': _get(lot, 'game_name') or '', 'pred': INPUT_STEAM_FRIEND_LINK, '<Code311 code object opt_matching at 0x1206b1e10, file app/services/funpay_listing/builder.py>, line 105': str(_get(lot, 'nova_item_id'))}))
                return specs
_KEY_TAG = re.compile('\\[([A-Z]+)\\s*/\\s*([^\\]]*)\\]\\s*$')
KEY_REGION2 = {'CIS': 'CIS', 'GLOBAL': 'Global', 'RU': 'Russia'}
def key_region(title: str) -> str:
    m = _KEY_TAG.search(title or '')
    if not m:
        raise Skip('нет региона ключа в названии')
    else:
        code, label = (m.group(1), m.group(2).upper())
        if 'БЕЗ РФ' in label:
            raise Skip(f'ключ {code} не активируется в РФ — на FunPay не выкладываем')
        else:
            if code not in KEY_REGION2:
                raise Skip(f'регион ключа {code} пока не выкладываем')
            else:
                return code
def _key_edition(game: str, key_name: str, key_id: str) -> str:
    kn = (key_name or '').strip()
    if not kn or key_id in ('base', 'standard', 'standard_edition') or kn.lower() == game.lower():
        return ''
    else:
        if kn.lower().startswith(game.lower()):
            return kn[len(game):].strip(' :-–—')
        else:
            gw = [re.sub('\\W', '', w).lower() for w in game.split()]
            kw = kn.split()
            for n in range(min(len(gw), len(kw) - 1), 0, (-1)):
                if gw[-n:] == [re.sub('\\W', '', w).lower() for w in kw[:n]]:
                    return ' '.join(kw[n:])
            return kn
def build_keys(lot: Any, schemas: Mapping[int, Schema], blocked_ru: Callable[[str], bool], nova: Optional[Mapping[str, Any]]=None) -> List[FunPayLotSpec]:
    # ***<module>.build_keys: Failure detected at line number 238 and instruction offset 750: Different bytecode
    schema = schemas[NODE_STEAM_KEYS]
    title = _get(lot, 'source_lot_title') or ''
    game_id = str(_get(lot, 'nova_item_id') or '')
    region = key_region(title)
    if blocked_ru(game_id):
        raise Skip('по проверке конкурентов ключ не работает в РФ/РБ')
    else:
        is_dlc_lot = title.startswith('🧩')
        base = float(_get(lot, 'selling_price_rub') or 0.0)
        game = _get(lot, 'game_name') or ''
        nova_game = {}
        if nova is not None:
            nova_game = nova.get('keys', {}).get(game_id) or {}
            if not nova_game:
                raise Skip(f'Nova не продаёт ключи {game_id}')
            else:
                if (nova_game.get('platform') or '').lower() != 'steam':
                    raise Skip(f"ключ для {nova_game.get('platform')}, не Steam — в раздел Steam не кладём")
                else:
                    game = nova_game.get('name') or game
        variants = [v for v in _main_variants(lot, 'key_id') if v.get('key_id')]
        if not variants:
            variants = [{'key_id': _get(lot, 'nova_key_id'), 'title_ru': '', 'price': 0.0, 'is_default': True}]
        d_usd = _default_usd(variants)
        specs = []
        for v in variants:
            if not v.get('key_id'):
                continue
            else:
                v_region = (v.get('region') or region).upper()
                if v_region != region:
                    continue
                else:
                    key_id = str(v['key_id'])
                    price = _variant_price(base, v)
                    cost = _variant_cost(lot, v, d_usd)
                    if nova is not None:
                        nk = (nova_game.get('keys') or {}).get(key_id)
                        if not nk:
                            continue
                        else:
                            key_name = nk.get('name') or ''
                            cost = max(cost, _nova_cost(nova, nk.get('price_usd')))
                    else:
                        key_name = '' if v.get('is_default') else re.sub('\\s*\\[[^\\]]*\\]\\s*$', '', v.get('title_ru') or '')
                    edition = _key_edition(game, key_name, key_id)
                    is_dlc = is_dlc_lot or 'dlc' in f"{v.get('title_ru') or ''} {key_name}".lower()
                    try:
                        _check_price(price, cost)
                    except Skip:
                        pass
                    else:
                        fields = {'fields[type]': opt(schema, 'type', 'DLC' if is_dlc else 'Игра'), 'fields[method]': opt(schema, 'method', 'Цифровой ключ'), 'fields[region2]': opt(schema, 'region2', KEY_REGION2[region]), 'fields[name][ru]': game, 'fields[name][en]': texts.ascii_en(game) or game}
                        specs.append(_base_spec(lot, f"{_get(lot, 'id')}:{key_id}", 'gamekeys', NODE_STEAM_KEYS, fields, texts.key_texts(game, game, edition, region, is_dlc), price, cost, 'key', {'item_type': game_id, 'game_id': key_id, 'key_id': region, 'delivers': f'ключ Steam — {game} {edition}'.strip(), 'nova_name': game, 'edition': edition, 'is_dlc': is_dlc, 'input': INPUT_NONE, 'nova_item_id': game_id}))
        return specs
REGION_NAMES = {'us': ('США', 'USA'), 'eu': ('Европа', 'Europe'), 'de': ('Германия', 'Germany'), 'uk': ('Великобритания', 'UK'), 'pl': ('Польша', 'Poland'), 'tr': ('Турция', 'Turkey'), 'in': ('Индия', 'India'), 'br': ('Бразилия', 'Brazil'), 'ae': ('ОАЭ', 'UAE'), 'ru': ('Россия', 'Russia'), 'global': ('весь мир', 'Global'), 'robux_us': ('США', 'USA'), 'ua': ('Укр. UA', 'UA')}
def _denom(v: Dict[str, Any]) -> Tuple[Optional[float], str]:
    label = (v.get('title_ru') or '').strip()
    return (_amount(label), label.split()[(-1)].upper() if label else '')
def _currency_quantity(schema: Schema, select_name: str, amount: float, unit: str, other_input: Optional[str]) -> Dict[str, str]:
    exact = opt_matching(schema, select_name, lambda lbl: _amount(lbl) == amount and (unit.lower() in lbl.lower() or lbl.replace(' ', '').isdigit()))
    if exact:
        return {f'fields[{select_name}]': exact}
    else:
        other = _other_option(schema, select_name)
        if other and other_input and has_input(schema, other_input):
            return {f'fields[{select_name}]': other, f'fields[{other_input}]': f'{amount:g}'}
        else:
            raise Skip(f'номинала {amount:g} {unit} нет в поле {select_name}')
def _card_app_store_like(node: int, currency_sel: Dict[str, str]) -> Callable[[Schema, float, str], Dict[str, str]]:
    def fields(schema: Schema, amount: float, unit: str) -> Dict[str, str]:
        if unit not in currency_sel:
            raise Skip(f'валюты {unit} нет в разделе')
        else:
            out = {'fields[currency]': opt(schema, 'currency', currency_sel[unit])}
            q = unit.lower()
            if _select(schema, f'fields[{q}]'):
                out.update(_currency_quantity(schema, q, amount, unit, f'{q}2'))
                return out
            else:
                if has_input(schema, q):
                    out[f'fields[{q}]'] = f'{amount:g}'
                    return out
                else:
                    raise Skip(f'нет поля номинала для {unit}')
    return fields
def _card_playstation(schema: Schema, amount: float, unit: str) -> Dict[str, str]:
    country = {'GBP': 'Великобритания (GBP)', 'EUR': 'Германия (EUR)', 'INR': 'Индия (INR)', 'PLN': 'Польша (PLN)', 'USD': 'США (USD)', 'TRY': 'Турция (TRY)'}
    qsel = {'GBP': 'gbquantity', 'EUR': 'eurquantity', 'INR': 'inrquantity', 'PLN': 'plnquantity', 'USD': 'usaquantity', 'TRY': 'tryquantity'}
    if unit not in country:
        raise Skip(f'валюты {unit} нет в разделе PlayStation')
    else:
        out = {'fields[type]': opt(schema, 'type', 'Карта пополнения'), 'fields[country]': opt(schema, 'country', country[unit])}
        out.update(_currency_quantity(schema, qsel[unit], amount, unit, None))
        return out
def _card_xbox(schema: Schema, amount: float, unit: str) -> Dict[str, str]:
    out = {'fields[type]': opt(schema, 'type', unit), 'fields[method]': opt(schema, 'method', 'Подарочная карта')}
    q = f'{unit.lower()}quantity'
    if not _select(schema, f'fields[{q}]'):
        raise Skip(f'нет поля номинала {unit} в разделе Xbox')
    else:
        out.update(_currency_quantity(schema, q, amount, unit, None))
        return out
def _card_razer(schema: Schema, amount: float, unit: str) -> Dict[str, str]:
    if unit not in ['USD', 'TRY']:
        raise Skip(f'валюты {unit} нет в разделе Razer Gold')
    else:
        return {'fields[currency]': opt(schema, 'currency', unit), f'fields[{unit.lower()}]': f'{amount:g}'}
def _card_roblox(region_label: str) -> Callable[[Schema, float, str], Dict[str, str]]:
    def fields(schema: Schema, amount: float, unit: str) -> Dict[str, str]:
        if unit != 'ROBUX':
            raise Skip('в разделе Roblox номинал в робуксах, а карта в валюте')
        else:
            out = {'fields[region]': opt(schema, 'region', region_label)}
            out.update(_currency_quantity(schema, 'quantity', amount, 'робукс', 'quantity2'))
            return out
    return fields
def _card_netflix(region_label: str) -> Callable[[Schema, float, str], Dict[str, str]]:
    return lambda schema, amount, unit: {'fields[region]': opt(schema, 'region', region_label)}
def _card_battlenet(schema: Schema, amount: float, unit: str) -> Dict[str, str]:
    return {'fields[type]': opt(schema, 'type', unit), 'fields[method]': opt(schema, 'method', 'Подарочная карта')}
def _card_valorant(region: str) -> Callable[[Schema, float, str], Dict[str, str]]:
    def fields(schema: Schema, amount: float, unit: str) -> Dict[str, str]:
        out = {'fields[region]': opt(schema, 'region', region), 'fields[method]': opt(schema, 'method', 'Цифровой код')}
        q = f'{region.lower()}quantity'
        out.update(_currency_quantity(schema, q, amount, 'VP', f'other{q}'))
        return out
    return fields
def _card_steam_wallet(currency_label: str) -> Callable[[Schema, float, str], Dict[str, str]]:
    def fields(schema: Schema, amount: float, unit: str) -> Dict[str, str]:
        return {'fields[currency]': opt(schema, 'currency', currency_label), 'fields[type]': opt(schema, 'type', 'Подарочная карта'), 'fields[quantity]': f'{amount:g}'}
    return fields
def _card_pubg_uc(schema: Schema, amount: float, unit: str) -> Dict[str, str]:
    out = {'fields[method]': opt(schema, 'method', 'Пополнение кодом')}
    out.update(_currency_quantity(schema, 'quantity2', amount, 'UC', 'quantity3'))
    return out
_APPSTORE_CUR = {'USD': 'USD', 'EUR': 'EUR', 'TRY': 'TRY', 'RUB': 'RUB', 'PLN': 'PLN', 'INR': 'INR', 'BRL': 'BRL'}
_GPLAY_CUR = {'EUR': 'EUR', 'TRY': 'TRY', 'PLN': 'PLN', 'INR': 'INR', 'BRL': 'BRL'}
США = {'ru': ({'tr': ('ru', 'tr', 'pl', 'in', 'de', 'br'), 'roblox_ru': ('app_store_itunes_', r), 'roblox_global': (1316, 'App Store & iTunes', _card_app_store_like(1316, _APPSTORE_CUR)), 'roblox_robux_us': ('4381', 'Google Play', _GPLAY_CUR)}, {'_GPLAY_CUR': ('_GPLAY_CUR', '1264', 'Roblox', '_card_roblox'), 'Россия': ('_GPLAY_CUR', '1264', 'Roblox', '_card_roblox'), 'Другие страны': ('_GPLAY_CUR', '1264', 'Roblox', '_card_roblox'), 'Америка': ('_GPLAY_CUR', '1264', 'Roblox', '_card_roblox'), 'roblox_ru': ('_GPLAY_CUR', '1264', 'Roblox', '_card_roblox'), 'roblox_global': ('_GPLAY_CUR', '1264',
def _region_suffix(category_id: str) -> str:
    for suf in sorted(REGION_NAMES, key=len, reverse=True):
        if category_id.endswith('_' + suf):
            return suf
    return 'global'
def build_cards(lot: Any, schemas: Mapping[int, Schema], nova: Optional[Mapping[str, Any]]=None) -> List[FunPayLotSpec]:
    cid = str(_get(lot, 'nova_item_id') or '')
    if cid not in CARD_SECTIONS:
        raise Skip(f'карта {cid}: раздел FunPay пока не подобран')
    else:
        node, brand, make_fields = CARD_SECTIONS[cid]
        schema = schemas[node]
        variants = [v for v in _main_variants(lot, 'card_id') if v.get('card_id')]
        if not variants and _get(lot, 'nova_key_id'):
                variants = [{'card_id': _get(lot, 'nova_key_id'), 'title_ru': _get(lot, 'game_name'), 'is_default': True}]
        base = float(_get(lot, 'selling_price_rub') or 0.0)
        d_usd = _default_usd(variants)
        reg_ru, reg_en = REGION_NAMES[_region_suffix(cid)]
        candidates = []
        for v in variants:
            amount, unit = _denom(v)
            if not amount:
                continue
            else:
                try:
                    fields = make_fields(schema, amount, unit)
                    price = _variant_price(base, v)
                    cost = _variant_cost(lot, v, d_usd)
                    if nova is not None:
                        nc = (nova.get('cards', {}).get(cid) or {}).get(str(v['card_id']))
                        if not nc:
                            raise Skip('Nova не продаёт этот номинал')
                        else:
                            n_amount, n_unit = _denom({'title_ru': nc.get('name') or ''})
                            if n_amount != amount or n_unit != unit:
                                raise Skip(f"номинал Nova «{nc.get('name')}» ≠ «{v.get('title_ru')}»")
                            else:
                                cost = max(cost, _nova_cost(nova, nc.get('price_usd')))
                    _check_price(price, cost)
                except Skip:
                    pass
                else:
                    preset = not any((k.endswith('2]') or 'other' in k or k in ['fields[quantity]'] for k in fields)) or node == 1359
                    candidates.append((not preset, amount, v, fields, price, cost))
        if not candidates:
            raise Skip('ни один номинал не подходит к полям раздела')
        else:
            candidates.sort(key=lambda c: (c[0], c[1]))
            specs = []
            for _, _amt, v, fields, price, cost in sorted(candidates[:MAX_CARD_DENOMS], key=lambda c: c[1]):
                denom = (v.get('title_ru') or '').strip().upper()
                specs.append(_base_spec(lot, f"{_get(lot, 'id')}:{v['card_id']}", 'giftcards', node, fields, texts.card_texts(brand, denom, reg_ru, reg_en, category_id=cid), price, cost, {'item_type': 'giftcard', 'category_id': cid, 'card_id': str(v['card_id']), 'delivers': f'код карты {brand} {denom}', 'input': INPUT_NONE, 'nova_item_id': cid}))
            return specs
def _mob_pubg(schema: Schema, amount: float, package: str='') -> Dict[str, str]:
    if not re.search('\\bUC\\b', package, re.I):
        raise Skip(f'пакет «{package}» не UC')
    else:
        out = {'fields[method]': opt(schema, 'method', 'Пополнение по ID')}
        exact = opt_matching(schema, 'quantity2', lambda lbl: _amount(lbl) == amount and 'UC' in lbl)
        if not exact:
            raise Skip(f'{amount:g} UC нет среди пакетов')
        else:
            out['fields[quantity2]'] = exact
            return out
def _mob_prefix(select: str, word: str, unit_re: str) -> Callable[..., Dict[str, str]]:
    def fields(schema: Schema, amount: float, package: str='') -> Dict[str, str]:
        if not re.search(unit_re, package, re.I):
            raise Skip(f'пакет «{package}» не {unit_re}')
        else:
            exact = opt_matching(schema, select, lambda lbl: _amount(lbl) == amount and word in lbl.lower())
            if not exact:
                raise Skip(f'пакета {amount:g} нет в разделе')
            else:
                return {'fields[method]': opt(schema, 'method', 'Пополнение по ID'), f'fields[{select}]': exact}
    return fields
def _mob_mlbb(region: str) -> Callable[..., Dict[str, str]]:
    def fields(schema: Schema, amount: float, package: str='') -> Dict[str, str]:
        if not re.search('diamond|алмаз', package, re.I):
            raise Skip(f'пакет «{package}» не алмазы')
        else:
            best = None
            for o in _select(schema, 'fields[number]'):
                thr = _amount(o.get('label') or o['value'])
                if thr is not None and thr <= amount and (best is None or thr > best[0]):
                            best = (thr, o['value'])
            if not best:
                raise Skip(f'пакет {amount:g} алмазов меньше минимального в разделе')
            else:
                return {'fields[region]': opt(schema, 'region', region), 'fields[method]': opt(schema, 'method', 'Пополнение по ID'), 'fields[number]': best[1]}
    return fields
def _type_route(type_label: str, region: Optional[str]=None, extra: Optional[Dict[str, str]]=None):
    def fields(schema: Schema) -> Dict[str, str]:
        out = {'fields[type]': opt(schema, 'type', type_label)}
        if region:
            out['fields[region]'] = opt(schema, 'region', region)
        if _select(schema, 'fields[method]'):
            out['fields[method]'] = opt(schema, 'method', 'Пополнение по ID')
        for name, label in (extra or {}).items():
            out[f'fields[{name}]'] = opt(schema, name, label)
        return out
    return fields
def _quantity_route(label: str):
    def fields(schema: Schema) -> Dict[str, str]:
        return {'fields[method]': opt(schema, 'method', 'Пополнение по ID'), 'fields[quantity]': opt(schema, 'quantity', label)}
    return fields
MOBILE_PASS_ROUTES: Dict[str, List[Tuple[str, int, Callable[[Schema], Dict[str, str]]]]] = {'mobile_legends_ru': [('weekly\\s*pass', 1232, _type_route('Алмазный пропуск', region='RU'))], 'pubg_mobile_auto': [('elite\\s*pass', 1246, _type_route('Пропуск')), ('^prime', 1246, _type_route('Подписка')), ('pack', 1246, _type_route('Наборы'))], 'genshin_impact_global': [('welkin', 1132, _type_route('Благословение полой луны', extra={'quantity': '30 дней'}))], 'honkai_star_rail_global': [('express supply pass', 1401, _quantity_route('Пропуск снабжения экспресса'))]}
PACKAGE_TITLE_RU = {'weekly pass': 'АЛМАЗНЫЙ ПРОПУСК (НЕДЕЛЯ)', 'blessing of the welkin moon': 'БЛАГОСЛОВЕНИЕ ПОЛОЙ ЛУНЫ (30 ДНЕЙ)', 'express supply pass': 'ПРОПУСК СНАБЖЕНИЯ ЭКСПРЕССА'}
def _pass_route(cid: str, package: str):
    for pattern, node, fields_fn in MOBILE_PASS_ROUTES.get(cid, []):
        if re.search(pattern, package or '', re.I):
            return (node, fields_fn)
    return
MOBILE_SECTIONS: Dict[str, Tuple[int, Callable[..., Dict[str, str]]]] = {'pubg_mobile_auto': (1013, _mob_pubg), 'genshin_impact_global': (1000, _mob_prefix('quantity', 'кристалл', 'genesis|кристалл')), 'honkai_star_rail_global': (1401, _mob_prefix('quantity', 'сущност', 'oneiric|сущност')), 'mobile_legends_ru': (948, _mob_mlbb('RU')), 'mobile_legends_global': (948, _mob_mlbb('Global'))}
def _input_labels(lot: Any, extras: Sequence[Dict[str, Any]]=()) -> Tuple[str, str]:
    # ***<module>._input_labels: Failure: Different control flow
    skip = {_norm_label(f.get('label') or '') for f in extras}
    titles = [t for t in _text_inputs(lot) if t and _norm_label(t) not in skip]
    ru = ' + '.join(titles) or 'игровой ID'
    en_map = {'player id': 'Player ID', 'server': 'Server ID', 'zone': 'Zone ID', 'uid': 'UID'}
    en = ' + '.join((next((v for k, v in en_map.items() if k in t.lower()), 'Player ID') for t in titles if en is not None))
    for f in extras:
        ru += f' + {buyer_fields.ask_label(f)}'
        en += f' + {buyer_fields.label_en(f)}'
    return (ru, en)
def build_mobile(lot: Any, schemas: Mapping[int, Schema], nova: Optional[Mapping[str, Any]]=None) -> List[FunPayLotSpec]:
    # ***<module>.build_mobile: Failure: Compilation Error
    from app.services.funpay_listing import mobile_auto
    cid = str(_get(lot, 'nova_item_id') or '')
    auto = mobile_auto.is_auto(cid) and cid not in MOBILE_SECTIONS
    if cid not in MOBILE_SECTIONS and (not auto):
        from app.services.funpay_listing import mobile_dynamic
        why = (mobile_dynamic._load().get('refused') or {}).get(cid)
        raise Skip(f"донат {cid}: {why or 'раздел FunPay пока не подобран'}")
    else:
        if any(('пароль' in t.lower() or 'логин' in t.lower() or 'почт' in t.lower() for t in _text_inputs(lot))):
            raise Skip('донат через вход в аккаунт пока не выкладываем')
        else:
            node, make_fields = MOBILE_SECTIONS.get(cid, (0, None))
            schema = schemas[node] if node else {}
            variants = [v for v in _main_variants(lot, 'offer_id') if v.get('offer_id')]
            base = float(_get(lot, 'selling_price_rub') or 0.0)
            d_usd = _default_usd(variants)
            game = _get(lot, 'game_name') or ''
            extras = buyer_fields.extra_fields_for(cid)
            f_ru, f_en = _input_labels(lot, extras)
            specs = []
            for v in sorted(variants, key=lambda x: _amount(x.get('title_ru') or '') or 0):
                pass
        if not auto and len(specs) >= MOBILE_PACKAGE_CAPS.get(cid, MAX_MOBILE_PACKAGES):
                break
        title = v.get('title_ru') or ''
        route = _pass_route(cid, title)
        amount = _amount(title)
        if not amount and (not route) and (not auto):
                    continue
        spec_node = node
        try:
            no = {}
            if nova is not None:
                no = (nova.get('mobile', {}).get(cid) or {}).get(str(v['offer_id'])) or {}
                if not no:
                    raise Skip('Nova не продаёт этот пакет')
                else:
                    if _norm_label(no.get('name') or '') != _norm_label(title):
                        raise Skip(f"пакет Nova «{no.get('name')}» ≠ «{title}»")
            if route:
                spec_node, route_fields = route
                fields = route_fields(schemas[spec_node])
            else:
                if auto:
                    spec_node, fields = mobile_auto.auto_route(cid, title, schemas)
                else:
                    fields = make_fields(schema, amount, title)
            price = _variant_price(base, v)
            cost = _variant_cost(lot, v, d_usd)
            if no:
                cost = max(cost, _nova_cost(nova, no.get('price_usd')))
            _check_price(price, cost)
        except Skip:
            pass
        else:
            if not route and (not auto) and any((sp.fields == fields and sp.node_id == spec_node for sp in specs)):
                        continue
            package = PACKAGE_TITLE_RU.get(title.strip().lower()) or title.strip().upper()
            specs.append(_base_spec(lot, f"{_get(lot, 'id')}:{v['offer_id']}", 'mobile', spec_node, fields, texts.mobile_texts(game, package, f_ru, f_en, category_id=cid), price, cost, {'item_type': 'mobile', 'category_id': cid, 'offer_id': str(v['offer_id']), 'delivers': f'{game}: {package}', 'input': INPUT_PLAYER_ID, 'input_titles': _text_inputs(lot), 'nova_item_id': cid, **({'extra_fields': extras} if extras else {})}))
    if not specs:
        raise Skip('ни один пакет не совпал с пакетами раздела')
    else:
        if auto:
            specs = _spread(specs, MOBILE_PACKAGE_CAPS.get(cid, AUTO_PACKAGE_CAP))
        return specs
def _spread(specs: List[FunPayLotSpec], cap: int) -> List[FunPayLotSpec]:
    if len(specs) <= cap:
        return specs
    else:
        ordered = sorted(specs, key=lambda sp: sp.price)
        picks = sorted({round(i * (len(ordered) - 1) / (cap - 1)) for i in range(cap)})
        return [ordered[i] for i in picks]
TOPUP_CURRENCY = {'rub': 'RUB', 'kzt': 'KZT', 'uah': 'UAH', 'usd': 'USD'}
def build_steam_topup(lot: Any, schemas: Mapping[int, Schema], limits: Optional[Mapping[str, Tuple[float, float]]]=None) -> List[FunPayLotSpec]:
    schema = schemas[NODE_STEAM_TOPUP]
    m = re.search('steam-topup-([a-z]+)', str(_get(lot, 'nova_item_id') or ''))
    if not m or m.group(1) not in TOPUP_CURRENCY:
        raise Skip('неизвестная валюта пополнения')
    else:
        cur = TOPUP_CURRENCY[m.group(1)]
        price = float(_get(lot, 'selling_price_rub') or 0.0)
        cost = float(_get(lot, 'wholesale_cost_rub') or 0.0)
        _check_price(price, cost, unit=True)
        lo, hi = (limits or {}).get(cur, (None, None))
        fields = {'fields[currency]': opt(schema, 'currency', cur), 'fields[type]': opt(schema, 'type', 'По логину')}
        t = texts.steam_topup_texts(cur, lo, hi)
        spec = _base_spec(lot, f"{_get(lot, 'id')}:{cur}", 'steam_topup', NODE_STEAM_TOPUP, fields, t, price, cost, {'item_type': 'steam_topup', 'currency': cur, 'unit_price': price, 'min_amount': lo, 'max_amount': hi, 'input': INPUT_STEAM_LOGIN, 'display_title': f'Пополнение Steam {cur} по логину', 'nova_item_id': str(_get(lot, 'nova_item_id'))})
        return [spec]
def build_stars(lot: Any, schemas: Mapping[int, Schema]) -> List[FunPayLotSpec]:
    schema = schemas[NODE_TG_STARS]
    unit = float(_get(lot, 'selling_price_rub') or 0.0)
    unit_cost = float(_get(lot, 'wholesale_cost_rub') or 0.0)
    specs = []
    for n in STARS_PACKAGES:
        price = round(unit * n, 2)
        cost = round(unit_cost * n, 2)
        _check_price(price, cost)
        fields = {'fields[quantity]': opt(schema, 'quantity', _stars_label(schema, n)), 'fields[method]': opt(schema, 'method', 'По username')}
        specs.append(_base_spec(lot, f"{_get(lot, 'id')}:stars{n}", 'telegram', NODE_TG_STARS, fields, texts.stars_texts(n), price, cost, {'item_type': 'telegram_stars', 'stars': n, 'input': INPUT_TG_USERNAME, 'display_title': f'Telegram Stars {n} шт. по @username', 'nova_item_id': str(_get(lot, 'nova_item_id'))}))
    return specs
def _stars_label(schema: Schema, n: int) -> str:
    for o in _select(schema, 'fields[quantity]'):
        lbl = o.get('label') or o['value']
        if _amount(lbl) == n:
            return lbl
    raise Skip(f'пакета {n} звёзд нет в разделе')
PREMIUM_RANGE = {3: '3 месяца', 6: '6 месяцев', 12: '12 месяцев'}
def build_premium(lot: Any, schemas: Mapping[int, Schema]) -> List[FunPayLotSpec]:
    schema = schemas[NODE_TG_PREMIUM]
    m = re.search('tg-prem-(\\d+)$', str(_get(lot, 'nova_item_id') or ''))
    if not m or int(m.group(1)) not in PREMIUM_RANGE:
        raise Skip('не лот Premium на фиксированный срок')
    else:
        months = int(m.group(1))
        price = float(_get(lot, 'selling_price_rub') or 0.0)
        cost = float(_get(lot, 'wholesale_cost_rub') or 0.0)
        _check_price(price, cost)
        fields = {'fields[range]': opt(schema, 'range', PREMIUM_RANGE[months]), 'fields[method]': opt(schema, 'method', 'Подарком')}
        return [_base_spec(lot, f"{_get(lot, 'id')}:prem{months}", 'telegram', NODE_TG_PREMIUM, fields, texts.premium_texts(months), price, cost, {'item_type': 'telegram_premium', 'months': months, 'input': INPUT_TG_USERNAME, 'nova_item_id': str(_get(lot, 'nova_item_id'))})]
def build_telegram(lot: Any, schemas: Mapping[int, Schema]) -> List[FunPayLotSpec]:
    nid = str(_get(lot, 'nova_item_id') or '')
    if nid.startswith('tg-prem-'):
        return build_premium(lot, schemas)
    else:
        if bool(_get(lot, 'is_unit_rate')) or 'star' in nid.lower():
            return build_stars(lot, schemas)
        else:
            raise Skip(f'лот Telegram {nid} не выкладываем')
DEFAULT_EXCLUDE: Tuple[str, ...] = ()
REQUIRED_NODES = sorted({NODE_STEAM_GIFTS, NODE_STEAM_KEYS, NODE_STEAM_TOPUP, NODE_TG_STARS, NODE_TG_PREMIUM} | {n for n, _, _ in CARD_SECTIONS.values()} | {n for _, n, _ in MOBILE_SECTIONS.values()} | {n for _, n, _ in MOBILE_PASS_ROUTES.values()})
def required_nodes() -> List[int]:
    from app.services.funpay_listing import mobile_auto
    return sorted(set(REQUIRED_NODES) | set(mobile_auto.auto_nodes()))
def build_all(lots: Sequence[Any], schemas: Mapping[int, Schema], blocked_ru: Callable[[str], bool]=lambda game_id: False, topup_limits: Optional[Mapping[str, Tuple[float, float]]]=None, exclude: Sequence[str]=DEFAULT_EXCLUDE, nova: Optional[Mapping[str, Any]]=None) -> BuildResult:
    specs = []
    skipped = []
    for lot in lots:
        cat = _get(lot, 'category_type')
        try:
            if cat in exclude:
                raise Skip(f'категория {cat} исключена из выкладки')
            else:
                if cat == 'steam_gifts':
                    out = build_gifts(lot, schemas, nova)
                else:
                    if cat == 'gamekeys':
                        out = build_keys(lot, schemas, blocked_ru, nova)
                    else:
                        if cat == 'giftcards':
                            out = build_cards(lot, schemas, nova)
                        else:
                            if cat == 'mobile':
                                out = build_mobile(lot, schemas, nova)
                            else:
                                if cat == 'steam_topup':
                                    out = build_steam_topup(lot, schemas, topup_limits)
                                else:
                                    if cat == 'telegram':
                                        out = build_telegram(lot, schemas)
                                    else:
                                        raise Skip(f'категория {cat} не выкладывается')
                if not out:
                    raise Skip('нет подходящих вариантов')
                else:
                    specs.extend(out)
        except Skip as e:
            skipped.append((int(_get(lot, 'id') or 0), _get(lot, 'source_lot_title') or '', str(e)))
            pass
    for sp in specs:
        sp.meta['match_labels'] = select_labels(schemas[sp.node_id], sp.fields)
        if sp.meta.get('delivers'):
            base = sp.category in ('gamekeys', 'steam_gifts') and is_base_offer(sp)
            extra = ', стандартное (базовое) издание, без дополнений' if base else ''
            if sp.category in ('gamekeys', 'steam_gifts') and (not base):
                    extra = ', ровно в этой комплектации'
            sp.desc_ru = f"📦 Вы получите: {sp.meta['delivers']}{extra}.\n\n{sp.desc_ru}"
        if schemas[sp.node_id].get('has_summary') is False:
            sp.meta.setdefault('display_title', sp.summary_ru)
            sp.summary_ru = sp.summary_en = ''
    _drop_lookalikes(specs, skipped)
    return BuildResult(specs=specs, skipped=skipped)
ITEM_KEYS = ('item_type', 'game_id', 'key_id', 'app_id', 'sub_id', 'region', 'category_id', 'card_id', 'offer_id', 'stars', 'months', 'currency')
def item_identity(meta: Mapping[str, Any]) -> Tuple[Any, ...]:
    return tuple((meta.get(k) for k in ITEM_KEYS))
def order_signature(spec: FunPayLotSpec) -> Tuple[Any, ...]:
    if spec.summary_ru:
        return (spec.node_id, 'title', spec.summary_ru)
    else:
        return (spec.node_id, 'fields', tuple(sorted(spec.meta.get('match_labels') or [])))
def select_labels(schema: Schema, fields: Mapping[str, str]) -> List[str]:
    out = []
    for name, value in fields.items():
        for o in _select(schema, name):
            if o['value'] == value:
                out.append(_norm_label(o.get('label') or value))
                break
    return out
def _drop_lookalikes(specs: List[FunPayLotSpec], skipped: List[Tuple[int, str, str]]) -> None:
    groups = {}
    for sp in specs:
        groups.setdefault(order_signature(sp), []).append(sp)
    keep = []
    for sp in specs:
        group = groups[order_signature(sp)]
        if len(group) == 1:
            keep.append(sp)
        else:
            if len({item_identity(g.meta) for g in group}) == 1:
                if sp is group[0]:
                    keep.append(sp)
            else:
                others = [g.key for g in group if g is not sp]
                skipped.append((sp.source_lot_id, sp.title, f'в заказе неотличим от {others}'))
    specs[:] = keep