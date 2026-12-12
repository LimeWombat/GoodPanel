# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/funpay_listing/placement.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import copy
import re
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple
from app.core.i18n import tr
from app.services.funpay_listing import builder
from app.services.funpay_listing.builder import Skip, opt
from app.services.funpay_listing.spec import FunPayLotSpec
GENERAL_NODES = {'steam_gifts': builder.NODE_STEAM_GIFTS, 'gamekeys': builder.NODE_STEAM_KEYS}
GAME_SECTION_SELECTS = {'fields[region2]', 'fields[type]', 'fields[method]', 'fields[platform]', 'fields[region]'}
_EDITION_NOISE = {'the', 'edition', 'издание', 'digital'}
def norm_game(name: str) -> str:
    return re.sub('[^0-9a-zа-яё]', '', (name or '').lower().replace('™', '').replace('®', ''))
def _ed_norm(text: str) -> str:
    words = re.findall('[0-9a-zа-яё]+', (text or '').lower())
    return ' '.join((w for w in words if w not in _EDITION_NOISE))
def edition_value(schema: Mapping[str, Any], edition: str, is_dlc: bool) -> Optional[str]:
    options = builder._select(schema, 'fields[type]')
    if not options:
        return
    else:
        by_label = {(o.get('label') or o['value']).strip().lower(): o['value'] for o in options}
        if is_dlc:
            if 'dlc' in by_label:
                return by_label['dlc']
            else:
                raise Skip(tr('в разделе игры нет варианта DLC'))
        else:
            if not edition:
                for base in ['standard edition', 'игра', 'стандартное издание']:
                    if base in by_label:
                        return by_label[base]
                raise Skip(tr('в разделе игры нет базового издания'))
            else:
                want = _ed_norm(edition)
                for label, value in by_label.items():
                    if want and _ed_norm(label) == want:
                            return value
                raise Skip(tr('издания «{edition}» нет в разделе игры ({items})', edition=edition, items=', '.join(by_label)))
def game_section_fields(spec: FunPayLotSpec, schema: Mapping[str, Any], edition: str, is_dlc: bool) -> Dict[str, str]:
    names = {s['name'] for s in schema.get('selects') or []}
    unknown = names - GAME_SECTION_SELECTS
    if unknown:
        raise Skip(tr('в разделе игры незнакомые поля {sorted}', sorted=sorted(unknown)))
    else:
        if not schema.get('has_summary', True):
            raise Skip(tr('в разделе игры нет поля названия'))
        else:
            out = {}
            srv = schema.get('server_id') or []
            if srv:
                pc = [o for o in srv if o.get('label') in ['PC (Steam)', 'PC']]
                if not pc:
                    raise Skip(tr('в разделе игры нет сервера PC'))
                else:
                    out['server_id'] = sorted(pc, key=lambda o: o['label'] != 'PC (Steam)')[0]['value']
            if 'fields[platform]' in names:
                plats = {o.get('label') or o['value']: o['value'] for o in builder._select(schema, 'fields[platform]')}
                val = plats.get('PC (Steam)') or plats.get('PC')
                if not val:
                    raise Skip(tr('в разделе игры нет платформы PC'))
                else:
                    out['fields[platform]'] = val
            gift = spec.category == 'steam_gifts'
            out['fields[method]'] = opt(schema, 'method', 'Подарком' if gift else 'Цифровой ключ')
            if gift:
                region = spec.meta['region']
                if region == 'BY':
                    raise Skip(tr('в разделе игры нет региона Беларусь'))
                else:
                    out['fields[region]'] = opt(schema, 'region', builder.GIFT_REGION_SELECT[region])
            else:
                out['fields[region2]'] = opt(schema, 'region2', builder.KEY_REGION2[spec.meta['region']])
            ed = edition_value(schema, edition, is_dlc)
            if ed is not None:
                out['fields[type]'] = ed
            return out
def _move(spec: FunPayLotSpec, node: int, fields: Dict[str, str], schema: Mapping[str, Any], edition: str) -> FunPayLotSpec:
    moved = copy.deepcopy(spec)
    moved.node_id = node
    moved.fields = fields
    moved.key = f'{spec.key}@{node}'
    moved.meta.update({'node_id': node, 'fields': fields, 'key': moved.key})
    moved.meta['section_edition'] = edition
    moved.meta['match_labels'] = builder.select_labels(schema, fields)
    return moved
ANY_GAME_SERVER = '7065'
def _generic_server(spec: FunPayLotSpec, generic_games: Optional[Mapping[str, str]]) -> Optional[str]:
    for name in [spec.meta.get('ggsel_game'), spec.meta.get('nova_name'), spec.game_name]:
        hit = (generic_games or {}).get(norm_game(name or ''))
        if hit:
            return hit
    return ANY_GAME_SERVER
def _generic_fits(spec: FunPayLotSpec, generic_games: Optional[Mapping[str, str]], schema: Optional[Mapping[str, Any]]) -> bool:
    return bool(schema and generic_games is not None and (spec.category == 'steam_gifts') and (spec.meta.get('region') == 'RU') and builder.is_base_offer(spec))
def _move_generic(spec: FunPayLotSpec, generic_games: Optional[Mapping[str, str]], schema: Mapping[str, Any]) -> FunPayLotSpec:
    node = builder.NODE_OTHER_GAME_KEYS
    fields = {'server_id': str(_generic_server(spec, generic_games)), 'fields[method]': opt(schema, 'method', 'Подарком')}
    return _move(spec, node, fields, schema, '')
def _edition_part(extra: str) -> str:
    return extra if builder.EDITION_WORDS.search(extra or '') else ''
def _gift_edition(spec: FunPayLotSpec, fp_title: str) -> str:
    return _edition_part(builder._key_edition(fp_title, spec.meta.get('nova_name') or '', ''))
def _is_base(spec: FunPayLotSpec, fp_title: Optional[str]) -> bool:
    if spec.category == 'gamekeys':
        return not spec.meta.get('edition') and (not spec.meta.get('is_dlc'))
    else:
        return builder.is_base_offer(spec)
def _demand_key(spec: FunPayLotSpec) -> str:
    return str(spec.meta.get('app_id') if spec.category == 'steam_gifts' else spec.meta.get('game_id'))
def _game_title(spec: FunPayLotSpec, fp_games: Mapping[str, Tuple[str, Optional[int]]]) -> Optional[Tuple[str, Optional[int]]]:
    for name in [spec.meta.get('ggsel_game'), spec.meta.get('nova_name'), spec.game_name]:
        hit = fp_games.get(norm_game(name or ''))
        if hit:
            return hit
    return
def allocate(specs: Sequence[FunPayLotSpec], demand: Mapping[str, int], fp_games: Mapping[str, Tuple[str, Optional[int]]], game_schemas: Mapping[int, Mapping[str, Any]], capacity: Mapping[int, int], generic_games: Optional[Mapping[str, str]]=None, generic_schema: Optional[Mapping[str, Any]]=None) -> Tuple[List[FunPayLotSpec], List[Tuple[int, str, str]]]:
    placed = [s for s in specs if s.category not in GENERAL_NODES]
    skipped = []
    generic = []
    for cat, general in GENERAL_NODES.items():
        pool = [s for s in specs if s.category == cat]
        best = {}
        pop = {}
        for s in pool:
            if cat == 'steam_gifts' and s.meta.get('region') != 'RU':
                    continue
            game = _game_title(s, fp_games)
            if not _is_base(s, game[0] if game else None):
                continue
            else:
                k = norm_game(game[0] if game else s.meta.get('nova_name') or s.game_name)
                pop[k] = max(pop.get(k, 0), int(demand.get(_demand_key(s), 0)))
                if k not in best or s.price < best[k].price:
                    best[k] = s
        ranked = sorted(best.items(), key=lambda kv: (-pop[kv[0]], kv[1].price))
        ranked = [s for _, s in ranked]
        chosen = {id(s) for s in ranked[:capacity.get(general, 0)]}
        for s in pool:
            if id(s) in chosen:
                placed.append(s)
                continue
            else:
                game = _game_title(s, fp_games)
                if (not game or not game[1]) and _generic_fits(s, generic_games, generic_schema):
                        generic.append(_move_generic(s, generic_games, generic_schema))
                        continue
                if not game or not game[1]:
                    skipped.append((s.source_lot_id, s.title, tr('нет места в общем разделе и нет раздела игры на FunPay')))
                    continue
                else:
                    title, node = game
                    schema = game_schemas.get(node)
                    if not schema:
                        skipped.append((s.source_lot_id, s.title, tr('нет схемы раздела игры {node}', node=node)))
                        continue
                    else:
                        try:
                            if cat == 'steam_gifts':
                                edition, is_dlc = (_gift_edition(s, title), False)
                            else:
                                edition = _edition_part(builder._key_edition(title, s.meta.get('nova_name') or '', ''))
                                edition = ' '.join((x for x in (edition, s.meta.get('edition') or '') if x)).strip()
                                is_dlc = bool(s.meta.get('is_dlc'))
                            fields = game_section_fields(s, schema, edition, is_dlc)
                        except Skip as e:
                            skipped.append((s.source_lot_id, s.title, tr('раздел игры {title}: {e}', title=title, e=e)))
                        else:
                            placed.append(_move(s, node, fields, schema, edition))
    generic.sort(key=lambda g: (-int(demand.get(_demand_key(g), 0)), g.price))
    placed.extend(generic)
    return (placed, skipped)