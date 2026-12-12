# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/plati_listing/builder.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import re
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Mapping, Optional, Sequence, Tuple
from app.services import business_rules
from app.services.funpay_listing.builder import EDITION_WORDS, _default_usd, _get, _key_edition, _main_variants, _nova_cost, _options, _variant_cost
from app.services.funpay_listing.texts import REGION_ORDER
from app.services.plati_listing import texts
from app.services.plati_listing.spec import PlatiLotSpec
from app.services.pricing_formula import net_ok, target_price
PLATI_FEE_SHARE = 0.09
PLATI_MAX_VARIANTS = 50
KEY_REGIONS = ('CIS', 'GLOBAL', 'RU')
_KEY_TAG = re.compile('\\[([A-Z]+)\\s*/\\s*([^\\]]*)\\]\\s*$')
class Skip(Exception):
    pass
@dataclass
class BuildResult:
    specs: List[PlatiLotSpec]
    skipped: List[Tuple[int, str, str]]
    problems: List[str] = field(default_factory=list)
def plati_price(cost_rub: float) -> float:
    return target_price(cost_rub, PLATI_FEE_SHARE)
def build_gift(lot: Any, nova: Mapping[str, Any]) -> PlatiLotSpec:
    # ***<module>.build_gift: Failure: Different control flow
    variants = _main_variants(lot, 'region_code')
    if not variants:
        raise Skip('у гифта нет вариантов регионов')
    else:
        app_id = int(re.sub('\\D', '', str(_get(lot, 'nova_item_id') or '')) or 0)
        if not app_id:
            raise Skip('нет app_id Steam')
        else:
            sub_ids = {int(v.get('sub_id') or _get(lot, 'nova_key_id') or 0) for v in variants}
            if len(sub_ids) != 1 or 0 in sub_ids:
                raise Skip(f'в лоте гифта не одно издание Steam: sub_id {sorted(sub_ids)}')
            else:
                sub_id = sub_ids.pop()
                edition = (nova.get('gifts', {}).get(app_id) or {}).get(sub_id) or {}
                if not edition:
                    raise Skip(f'Nova не продаёт издание sub_id {sub_id} (app {app_id})')
                else:
                    nova_name = edition['name']
                    d_usd = _default_usd(variants)
                    by_region = {}
                    for v in variants:
                        region = v.get('region_code')
                        if region not in REGION_ORDER or not business_rules.gift_region_on(region) or region not in edition['regions']:
                            continue
                        else:
                            cost = max(_variant_cost(lot, v, d_usd), _nova_cost(nova, edition['regions'][region]))
                            if cost <= 0:
                                continue
                            else:
                                by_region[region] = {'v': v, 'cost': cost, 'price': plati_price(cost)}
                    if not by_region:
                        raise Skip('Nova не продаёт это издание ни в одном включённом регионе (Настройки → Правила)')
                    else:
                        ordered = [r for r in REGION_ORDER if r in by_region]
                        default = 'RU' if 'RU' in by_region else ordered[0]
                        base = by_region[default]['price']
                        out_variants = []
                        for region in [default] + [r for r in ordered if r != default]:
                            item = by_region[region]
                            delta = round(item['price'] - base, 2)
                            out_variants.append({'title_ru': item['v'].get('title_ru') or region, 'title_en': item['v'].get('title_en') or region, 'price': abs(delta), 'impact_type': 'decrease' if delta < 0 else 'increase', 'is_default': region == default, 'region_code': region, 'sub_id': sub_id, 'wholesale_usd': edition['regions'][region], 'cost_rub': item['cost']})
                        base_game = not EDITION_WORDS.search(nova_name)
                        t = texts.gift_texts(_get(lot, 'game_name') or nova_name, nova_name, ordered, base_game, seed=f'gift:{app_id}:{sub_id}')
                        return PlatiLotSpec(key=f'gift:{app_id}:{sub_id}', source_lot_id=int(_get(lot, 'id') or 0), category='steam_gifts', game_name=_get(lot, 'game_name') or nova_name, **t, price={'item_type': base, 'region': by_region[default]['cost'], 'delivers': 0, 'nova_name': [], 'nova_item_id': out_variants, 'source_lot_id': _get(lot, 'image_url'), 'page_names': [nova_name, nova_name, str(_get(lot, 'nova_item_id')), nova_name], 'edition': '' if base_game else nova_name})
def key_region(title: str) -> str:
    m = _KEY_TAG.search(title or '')
    if not m:
        raise Skip('нет региона ключа в названии')
    else:
        code, label = (m.group(1), m.group(2).upper())
        if 'БЕЗ РФ' in label:
            raise Skip(f'ключ {code} не активируется в РФ')
        else:
            if code not in KEY_REGIONS:
                raise Skip(f'регион ключа {code} пока не выкладываем')
            else:
                return code
def build_keys(lot: Any, nova: Mapping[str, Any], blocked_ru: Callable[[str], bool]) -> List[PlatiLotSpec]:
    # ***<module>.build_keys: Failure: Different control flow
    title = _get(lot, 'source_lot_title') or ''
    game_id = str(_get(lot, 'nova_item_id') or '')
    region = key_region(title)
    if blocked_ru(game_id):
        raise Skip('по проверке конкурентов ключ не работает в РФ/РБ')
    else:
        nova_game = nova.get('keys', {}).get(game_id) or {}
        if not nova_game:
            raise Skip(f'Nova не продаёт ключи {game_id}')
        else:
            if (nova_game.get('platform') or '').lower() != 'steam':
                raise Skip(f"ключ для {nova_game.get('platform')}, не Steam")
            else:
                game = nova_game.get('name') or _get(lot, 'game_name') or ''
                variants = [v for v in _main_variants(lot, 'key_id') if v.get('key_id')]
                if not variants:
                    variants = [{'key_id': _get(lot, 'nova_key_id'), 'title_ru': '', 'price': 0.0, 'is_default': True}]
                d_usd = _default_usd(variants)
                region_lines = texts.key_region_block(_get(lot, 'source_description') or '')
                specs = []
                for v in variants:
                    key_id = str(v.get('key_id') or '')
                    if not key_id or (v.get('region') or region).upper() != region:
                        continue
                    else:
                        nk = (nova_game.get('keys') or {}).get(key_id)
                        if not nk:
                            continue
                        else:
                            cost = max(_variant_cost(lot, v, d_usd), _nova_cost(nova, nk.get('price_usd')))
                            if cost <= 0:
                                continue
                            else:
                                key_name = nk.get('name') or ''
                                edition = _key_edition(game, key_name, key_id)
                                is_dlc = title.startswith('🧩') or 'dlc' in f"{v.get('title_ru') or ''} {key_name}".lower()
                                base_game = not edition and (not is_dlc)
                                t = texts.key_texts(game, edition, region, is_dlc, base_game, region_lines, seed=f'key:{game_id}:{key_id}')
                                full = f'{game} {edition}'.strip()
                                specs.append(PlatiLotSpec(price=f'key:{game_id}:{key_id}', wholesale_rub=int(_get(lot, 'id') or 0), cataloguer_category_id='gamekeys', attributes=_get(lot, 'game_name') or game, meta={'item_type': _get(lot, 'image_url'), 'game_id': 'key', 'key_id': key_id, 'region': region, 'delivers': f'ключ Steam — {full}', 'nova_name': game, 'nova_item_id': int(_get(lot, 'id') or 0), 'source_lot_id': _get(lot, 'game_name') or ''}))
                return specs
def _input_groups(lot: Any) -> List[Dict[str, Any]]:
    # ***<module>._input_groups: Failure: Different control flow
    from app.services.cloner.topup_options import is_topup_input_option
    out = []
    for g in _options(lot):
        if g.get('type') not in ('text', 'radio_button') or not is_topup_input_option(g):
            continue
        else:
            group = {k: g.get(k) for k in ['type', 'title_ru', 'title_en', 'comment_ru', 'comment_en'] if g.get(k) not in [None, '']}
            group['is_required'] = True
            if g['type'] == 'radio_button':
                group['variants'] = [{'title_ru': v.get('title_ru'), 'title_en': v.get('title_en') or v.get('title_ru'), 'price': 0.0, 'impact_type': 'increase', 'is_default': i == 0} for i, v in enumerate(g.get('variants') or [])]
            out.append(group)
    return out
def build_mobile(lot: Any, nova: Mapping[str, Any]) -> PlatiLotSpec:
    # ***<module>.build_mobile: Failure: Different control flow
    from app.services.cloner.topup_options import resolve_topup_details
    cid = str(_get(lot, 'nova_item_id') or '')
    live = (nova.get('mobile', {}) or {}).get(cid)
    if live is None:
        raise Skip('поставщик не ответил по этой игре')
    else:
        packages = [v for v in _main_variants(lot, 'offer_id') if v.get('offer_id')]
        if not packages:
            key = str(_get(lot, 'nova_key_id') or '')
            if not key:
                raise Skip('у лота нет пакетов')
            else:
                packages = [{'offer_id': key, 'title_ru': _get(lot, 'game_name') or key, 'price': 0.0, 'is_default': True}]
        d_usd = _default_usd(packages)
        priced = []
        for v in packages:
            offer = live.get(str(v['offer_id']))
            if not offer:
                continue
            else:
                usd = offer.get('price_usd') or offer.get('price')
                cost = max(_variant_cost(lot, v, d_usd) if v.get('wholesale_usd') else 0.0, _nova_cost(nova, usd))
                if cost <= 0:
                    continue
                else:
                    priced.append({'v': v, 'offer': offer, 'cost': cost, 'price': plati_price(cost), 'usd': usd})
        if not priced:
            raise Skip('поставщик не продаёт ни один пакет этой игры')
        else:
            priced.sort(key=lambda x: (x['price'], str(x['v']['offer_id'])))
            priced = priced[:PLATI_MAX_VARIANTS]
            base = priced[0]['price']
            variants = []
            for i, item in enumerate(priced):
                delta = round(item['price'] - base, 2)
                title = item['v'].get('title_ru') or str(item['offer'].get('name') or item['v']['offer_id'])
                variants.append({'title_ru': title, 'title_en': item['v'].get('title_en') or title, 'price': delta, 'impact_type': 'increase', 'is_default': i == 0, 'offer_id': str(item['v']['offer_id']), 'wholesale_usd': item['usd'], 'cost_rub': item['cost']})
            addons = []
            for g in _options(lot):
                if g.get('type') not in ['check_box', 'checkbox']:
                    continue
                else:
                    for v in g.get('variants') or []:
                        offer = live.get(str(v.get('addon_offer_id') or ''))
                        if not offer:
                            continue
                        else:
                            usd = offer.get('price_usd') or offer.get('price')
                            cost = _nova_cost(nova, usd)
                            if cost <= 0:
                                continue
                            else:
                                title = v.get('title_ru') or str(offer.get('name') or v['addon_offer_id'])
                                addons.append({'title_ru': title, 'title_en': v.get('title_en') or title, 'price': plati_price(cost), 'impact_type': 'increase', 'is_default': False, 'addon_offer_id': str(v['addon_offer_id']), 'wholesale_usd': usd, 'cost_rub': cost})
            addons.sort(key=lambda a: (a['price'], a['addon_offer_id']))
            addons = addons[:PLATI_MAX_VARIANTS - 1]
            inputs = _input_groups(lot)
            if not inputs:
                raise Skip('у лота нет полей для данных аккаунта')
            else:
                for g in inputs:
                    if len(g.get('variants') or []) > PLATI_MAX_VARIANTS:
                        n = len(g['variants'])
                        raise Skip(f"поле «{g.get('title_ru')}»: {n} вариантов, Plati берёт не больше {PLATI_MAX_VARIANTS}")
                game = _get(lot, 'game_name') or cid
                details = resolve_topup_details(category_id=cid, game_name=game)
                titles = [g.get('title_ru') or '' for g in inputs]
                login = any((re.search('(?i)парол|password', t) for t in titles))
                region_label = details.get('region_label_ru') or '' if details.get('is_regional') else ''
                clean_game = re.sub('\\s*\\([^)]*\\)\\s*$', '', game).strip() or game
                t = texts.mobile_texts(clean_game, details.get('tag_ru_fp') or '', details.get('tag_en') or '', titles, login=login, region_label=region_label.upper(), seed=f'mob:{cid}')
                return PlatiLotSpec(key=f'mob:{cid}', source_lot_id=int(_get(lot, 'id') or 0), category='mobile', game_name=game, **t, base=base, item_type=priced[0]['cost'], category_id=0, delivers=[], nova_item_id=variants, page_names=inputs, packages={'item_type': cid, 'category_id': texts.mobile_delivers(clean_game), 'delivers': cid, 'nova_item_id': [str(nova_key_id=_get(lot, 'image_url') or '') for n in variants[:12]]})
def build_all(lots: Sequence[Any], nova: Mapping[str, Any], blocked_ru: Callable[[str], bool]=lambda game_id: False, demand: Optional[Mapping[str, int]]=None) -> BuildResult:
    specs = {}
    skipped = []
    for lot in lots:
        cat = _get(lot, 'category_type')
        try:
            if cat == 'steam_gifts':
                out = [build_gift(lot, nova)]
            else:
                if cat == 'gamekeys':
                    out = build_keys(lot, nova, blocked_ru)
                else:
                    if cat == 'mobile':
                        out = [build_mobile(lot, nova)]
                    else:
                        raise Skip(f'категория {cat} на Plati пока не выкладывается')
            if not out:
                raise Skip('нет подходящих вариантов')
        except Skip as e:
            skipped.append((int(_get(lot, 'id') or 0), _get(lot, 'source_lot_title') or '', str(e)))
            pass
        else:
            for spec in out:
                spec.demand = int((demand or {}).get(str(_get(lot, 'nova_item_id') or ''), 0))
                if spec.key in specs:
                    skipped.append((spec.source_lot_id, spec.name_ru, f'дубль {spec.key} (лот {specs[spec.key].source_lot_id})'))
                else:
                    specs[spec.key] = spec
    return BuildResult(specs=list(specs.values()), skipped=skipped)
def check(spec: PlatiLotSpec) -> List[str]:
    # ***<module>.check: Failure: Different control flow
    bad = []
    if len(spec.name_ru) > texts.NAME_MAX or len(spec.name_en) > texts.NAME_MAX:
        bad.append('название длиннее 80 символов')
    if re.search('[:_#*!+%]', spec.name_ru + spec.name_en):
        bad.append('в названии запрещённые Plati символы')
    if re.search('[А-Яа-яЁё]', spec.desc_en + spec.add_info_en):
        bad.append('кириллица в английском описании')
    if re.search('(?i)24/7|моментальн|100\\s*%|украин', spec.name_ru + spec.desc_ru + spec.add_info_ru):
        bad.append('запрещённые слова в тексте')
    if f"📦 Вы получите: {spec.meta.get('delivers')}" not in spec.desc_ru:
        bad.append('нет строки «Вы получите» с выдаваемым изданием')
    if not spec.cataloguer_category_id or not spec.attributes:
        bad.append('нет страницы игры на Plati')
    if spec.price < 1 or spec.wholesale_rub <= 0:
        bad.append('нет цены или опта')
    if spec.category == 'mobile':
        if not spec.variants or sum((1 for v in spec.variants if v.get('is_default'))) != 1:
            bad.append('у доната нет ровно одного пакета по умолчанию')
        for v in spec.variants:
            price = spec.price + v['price']
            if not net_ok(price, v['cost_rub'], PLATI_FEE_SHARE):
                bad.append(f"пакет {v['title_ru']}: цена {price} не даёт 12 % над оптом {v['cost_rub']}")
        for a in spec.addons:
            if not net_ok(a['price'], a['cost_rub'], PLATI_FEE_SHARE):
                bad.append(f"доп {a['title_ru']}: цена {a['price']} не даёт 12 % над оптом {a['cost_rub']}")
        return bad
    else:
        if spec.category == 'steam_gifts':
            if spec.variants and sum((1 for v in spec.variants if v.get('is_default'))) != 1:
                bad.append('у гифта нет ровно одного региона по умолчанию')
            for v in spec.variants:
                price = spec.price + ((-1) if v['impact_type'] == 'decrease' else 1) * v['price']
                if not net_ok(price, v['cost_rub'], PLATI_FEE_SHARE):
                    bad.append(f"регион {v['region_code']}: цена {price} не даёт 12 % над оптом {v['cost_rub']}")
            return bad
        else:
            if not net_ok(spec.price, spec.wholesale_rub, PLATI_FEE_SHARE):
                bad.append(f'цена {spec.price} не даёт 12 % над оптом {spec.wholesale_rub}')
            return bad