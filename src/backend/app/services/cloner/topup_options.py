# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/cloner/topup_options.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

global _FIELDS_CACHE_MTIME
global _FIELDS_CACHE
import asyncio
import json
import logging
import re
from typing import Any, Dict, List, Optional
from app.core.paths import nova_cache_dir
from app.services import supplier_modules
logger = logging.getLogger(__name__)
_FIELDS_CACHE: Optional[Dict[str, Any]] = None
_FIELDS_CACHE_MTIME: float = 0.0
def _load_fields_cache() -> Dict[str, Any]:
    lootbar = {}
    if supplier_modules.available():
        from app.services import lootbar_catalog
        lootbar = lootbar_catalog.fields_meta()
    return {**_load_nova_fields_cache(), **lootbar} if lootbar else _load_nova_fields_cache()
def _load_nova_fields_cache() -> Dict[str, Any]:
    global _FIELDS_CACHE_MTIME
    global _FIELDS_CACHE
    if _FIELDS_CACHE is not None:
        for p in [nova_cache_dir() / 'mobile_topup_fields.json']:
            try:
                if p.exists() and p.stat().st_mtime != _FIELDS_CACHE_MTIME:
                        _FIELDS_CACHE = None
            except OSError:
                pass
        if _FIELDS_CACHE is not None:
            return _FIELDS_CACHE
    search_paths = [nova_cache_dir() / 'mobile_topup_fields.json']
    for p in search_paths:
        if p.exists():
            try:
                with open(p, 'r', encoding='utf-8') as f:
                    _FIELDS_CACHE = json.load(f)
                _FIELDS_CACHE_MTIME = p.stat().st_mtime
                return _FIELDS_CACHE
            except Exception as e:
                logger.warning(f'Failed to load mobile_topup_fields from {p}: {e}')
            else:
                pass
    _FIELDS_CACHE = {}
    return _FIELDS_CACHE
def is_auto_via_login(category_id: Optional[str]=None, game_name: Optional[str]=None, note: Optional[str]=None, fields: Optional[List[Dict[str, Any]]]=None) -> bool:
    cid = (category_id or '').lower().strip()
    nm = (game_name or '').lower().strip()
    nt = (note or '').lower().strip()
    if '_login' in cid or cid.endswith('_login'):
        return True
    else:
        if any((w in nm for w in ['auto via login', 'via login', '(login)', 'login:pass', 'логин:пароль', 'по логину'])):
            return True
        else:
            if any((w in nt for w in ['via login', 'auto via login', 'логин и пароль', 'логин:пароль', 'вход на аккаунт'])):
                return True
            else:
                if fields:
                    for f in fields:
                        if isinstance(f, dict):
                            k = (f.get('key') or '').lower().strip()
                            lbl = (f.get('label') or '').lower().strip()
                            if k in ['password', 'pass'] or any((w in lbl for w in ['password', 'пароль', 'pass'])):
                                return True
                return False
def is_riot_id(category_id: Optional[str]=None, game_name: Optional[str]=None, note: Optional[str]=None, fields: Optional[List[Dict[str, Any]]]=None) -> bool:
    cid = (category_id or '').lower().strip()
    nm = (game_name or '').lower().strip()
    nt = (note or '').lower().strip()
    if any((w in cid for w in ['riot', 'valorant', 'lol', 'league_of_legends', 'wild_rift', 'tft'])):
        return True
    else:
        if any((w in nm for w in ['riot id', 'valorant', 'league of legends', 'wild rift', 'teamfight tactics'])):
            return True
        else:
            if 'riot id' in nt:
                return True
            else:
                if fields:
                    for f in fields:
                        if isinstance(f, dict):
                            k = (f.get('key') or '').lower().strip()
                            lbl = (f.get('label') or '').lower().strip()
                            if k == 'riot_id' or 'riot id' in lbl:
                                return True
                return False
def get_topup_fields_meta(category_id: Optional[str]=None, game_name: Optional[str]=None, region: Optional[str]=None) -> Optional[Dict[str, Any]]:
    cache = _load_fields_cache()
    if not cache:
        return
    else:
        cid = (category_id or '').strip()
        if cid and cid in cache:
            return cache[cid]
        else:
            cid_lower = cid.lower()
            if cid_lower in cache:
                return cache[cid_lower]
            else:
                search_name = (game_name or cid).strip()
                if not search_name:
                    return
                else:
                    from app.services.cloner.regions import detect_region_from_text
                    req_is_login = is_auto_via_login(category_id=cid, game_name=search_name)
                    req_reg = (region or detect_region_from_text(search_name) or '').upper().strip()
                    if req_reg in ['ALL', 'NONE', '']:
                        req_reg = ''
                    target_base = re.sub('\\[.*?\\]|\\(.*?\\)', '', search_name).strip()
                    target_base = re.sub('\\s*\\(AUTO VIA LOGIN\\)', '', target_base, flags=re.IGNORECASE).strip()
                    target_base = re.sub('\\s*\\(LOGIN\\)', '', target_base, flags=re.IGNORECASE).strip()
                    gn_clean = re.sub('[^a-z0-9]', '', (target_base or search_name).lower())
                    gn_full_clean = re.sub('[^a-z0-9]', '', search_name.lower())
                    candidates = []
                    for c_key, item in cache.items():
                        item_name = item.get('name') or ''
                        item_is_login = is_auto_via_login(category_id=c_key, game_name=item_name, fields=item.get('fields'))
                        item_base = re.sub('\\[.*?\\]|\\(.*?\\)', '', item_name).strip()
                        item_base = re.sub('\\s*\\(AUTO VIA LOGIN\\)', '', item_base, flags=re.IGNORECASE).strip()
                        item_base = re.sub('\\s*\\(LOGIN\\)', '', item_base, flags=re.IGNORECASE).strip()
                        in_base_clean = re.sub('[^a-z0-9]', '', (item_base or item_name).lower())
                        in_full_clean = re.sub('[^a-z0-9]', '', item_name.lower())
                        item_reg = (detect_region_from_text(item_name) or detect_region_from_text(c_key) or 'GLOBAL').upper()
                        is_exact = (gn_clean == in_base_clean or gn_full_clean == in_full_clean) and len(gn_clean) > 0
                        login_penalty = 0 if item_is_login == req_is_login else 10
                        if req_reg:
                            reg_penalty = 0 if item_reg == req_reg else 1 if item_reg == 'GLOBAL' else 2
                        else:
                            reg_penalty = 0 if item_reg == 'GLOBAL' else 1
                        if is_exact:
                            rank = login_penalty * 10 + reg_penalty
                            candidates.append((0, rank, item))
                        else:
                            if len(gn_clean) >= 4 and (gn_clean in in_base_clean or in_base_clean in gn_clean):
                                    len_diff = abs(len(in_base_clean) - len(gn_clean))
                                    rank = login_penalty * 10 + len_diff * 2 + reg_penalty
                                    candidates.append((1, rank, item))
                    if candidates:
                        candidates.sort(key=lambda x: (x[0], x[1]))
                        return candidates[0][2]
                    else:
                        return None
def resolve_topup_details(category_id: Optional[str]=None, game_name: Optional[str]=None, region: Optional[str]=None, note: Optional[str]=None) -> Dict[str, Any]:
    from app.services.cloner.regions import detect_region_from_text, get_region_label, get_region_label_en
    meta = get_topup_fields_meta(category_id=category_id, game_name=game_name, region=region) or {}
    meta_name = meta.get('name') or game_name or category_id or 'Товар'
    meta_note = meta.get('note') or note or ''
    meta_cid = meta.get('category_id') or category_id or ''
    fields = meta.get('fields') or []
    clean_base = re.sub('\\[.*?\\]|\\(.*?\\)', '', meta_name).strip()
    clean_base = re.sub('\\s*\\(AUTO VIA LOGIN\\)', '', clean_base, flags=re.IGNORECASE).strip()
    clean_base = re.sub('\\s*\\(LOGIN\\)', '', clean_base, flags=re.IGNORECASE).strip()
    clean_base = re.sub('\\s+', ' ', clean_base).strip()
    if not clean_base:
        clean_base = meta_name
    reg_code = None
    if region and str(region).upper() not in ['GLOBAL', 'NONE', '']:
            reg_code = str(region).upper().strip()
    if not reg_code:
        reg_code = detect_region_from_text(meta_name)
    if not reg_code:
        reg_code = detect_region_from_text(meta_note)
    if not reg_code:
        reg_code = detect_region_from_text(meta_cid)
    if not reg_code and game_name:
            reg_code = detect_region_from_text(game_name)
    if not reg_code:
        reg_code = 'GLOBAL'
    reg_label_ru = get_region_label(reg_code)
    reg_label_en = get_region_label_en(reg_code)
    is_login = is_auto_via_login(category_id=meta_cid, game_name=meta_name, note=meta_note, fields=fields)
    is_riot = is_riot_id(category_id=meta_cid, game_name=meta_name, note=meta_note, fields=fields)
    is_support_id = False
    is_server_id = False
    for f in fields:
        if not isinstance(f, dict):
            continue
        else:
            fk = (f.get('key') or '').lower()
            fl = (f.get('label') or '').lower()
            if 'support_id' in fk or 'support id' in fl:
                is_support_id = True
            if 'server' in fk or 'zone' in fk or 'server' in fl or ('zone' in fl):
                is_server_id = True
    if is_login:
        input_method = 'login'
        input_label_ru = 'Логин:Пароль (Email/Пароль)'
        input_label_en = 'Login Credentials (Email/Password)'
        tag_ru_gg = '| ДОНАТ ПО ЛОГИН:ПАРОЛЬ'
        tag_ru_fp = '| По ЛОГИН:ПАРОЛЬ'
        tag_en = 'by Login:Pass'
    else:
        if is_riot:
            input_method = 'riot_id'
            input_label_ru = 'Riot ID (Имя#TAG)'
            input_label_en = 'Riot ID (Name#TAG)'
            tag_ru_gg = '| ДОНАТ ПО RIOT ID'
            tag_ru_fp = '| По Riot ID'
            tag_en = 'by Riot ID'
        else:
            if is_support_id:
                input_method = 'support_id'
                input_label_ru = 'Support ID'
                input_label_en = 'Support ID'
                tag_ru_gg = '| ДОНАТ ПО SUPPORT ID'
                tag_ru_fp = '| По Support ID'
                tag_en = 'by Support ID'
            else:
                if is_server_id:
                    input_method = 'player_server_id'
                    input_label_ru = 'Player ID + Server/Zone ID'
                    input_label_en = 'Player ID + Server/Zone ID'
                    tag_ru_gg = '| ДОНАТ ПО ID+СЕРВЕР'
                    tag_ru_fp = '| По ID+Сервер'
                    tag_en = 'by Player ID + Server'
                else:
                    input_method = 'player_id'
                    input_label_ru = 'Player ID / UID'
                    input_label_en = 'Player ID / UID'
                    tag_ru_gg = '| ДОНАТ ПО PLAYER ID'
                    tag_ru_fp = '| По UID'
                    tag_en = 'by Player ID'
    return {'clean_base': clean_base, 'region_code': reg_code, 'region_label_ru': reg_label_ru, 'region_label_en': reg_label_en, 'is_regional': reg_code != 'GLOBAL', 'input_method': input_method, 'input_label_ru': input_label_ru, 'input_label_en': input_label_en, 'tag_ru_gg': tag_ru_gg, 'tag_ru_fp': tag_ru_fp, 'tag_en': tag_en, 'note': meta_note, 'fields': fields, 'meta': meta}
def build_topup_input_options(category_id: Optional[str]=None, game_name: Optional[str]=None, meta: Optional[Dict[str, Any]]=None) -> List[Dict[str, Any]]:
    # ***<module>.build_topup_input_options: Failure: Different bytecode
    if not meta:
        meta = get_topup_fields_meta(category_id=category_id, game_name=game_name) or {}
    raw_fields = meta.get('fields') or []
    note = (meta.get('note') or '').lower()
    cid = (category_id or meta.get('category_id') or '').lower()
    name = (game_name or meta.get('name') or '').lower()
    options = []
    if not raw_fields:
        if is_riot_id(category_id=cid, game_name=name, note=note):
            raw_fields = [{'key': 'riot_id', 'label': 'Riot ID', 'type': 'text'}]
        else:
            if is_auto_via_login(category_id=cid, game_name=name, note=note):
                raw_fields = [{'key': 'email', 'label': 'Email', 'type': 'text'}, {'key': 'password', 'label': 'Password', 'type': 'text'}]
            else:
                if 'server id' in note or 'zone id' in note or 'mobile_legends' in cid:
                    raw_fields = [{'key': 'player_id', 'label': 'Player ID', 'type': 'text'}, {'key': 'server_id', 'label': 'Server ID', 'type': 'text'}]
                else:
                    raw_fields = [{'key': 'player_id', 'label': 'Player ID', 'type': 'text'}]
    has_password_field = any((isinstance(f, dict) and (f.get('key') in ('password', 'pass') or any((w in (f.get('label') or '').lower() for w in raw_fields))) for f in raw_fields))
    pos = 0
    for f in raw_fields:
        if not isinstance(f, dict):
            continue
        else:
            key = (f.get('key') or '').lower().strip()
            label = (f.get('label') or '').strip()
            ftype = f.get('type', 'text')
            raw_options = f.get('options') or []
            if ftype == 'select' and raw_options:
                var_list = []
                for idx, opt_item in enumerate(raw_options):
                    if isinstance(opt_item, dict):
                        opt_lbl = str(opt_item.get('label') or opt_item.get('value') or f'Option #{idx + 1}')
                        var_list.append({'title_ru': opt_lbl, 'title_en': opt_lbl, 'price': 0.0, 'discount_type': 'fixed', 'impact_type': 'increase', 'is_default': idx == 0, 'status': 'active', 'position': idx})
                if var_list:
                    if key == 'platform':
                        title_ru = 'Выберите платформу:'
                        title_en = 'Select Platform:'
                        comment_ru = 'Выберите вашу игровую платформу перед покупкой'
                    else:
                        if key in ['server', 'server_id']:
                            title_ru = 'Выберите сервер:'
                            title_en = 'Select Server:'
                            comment_ru = 'Выберите ваш игровой сервер'
                        else:
                            if key in ['region', 'server_region']:
                                title_ru = 'Выберите регион:'
                                title_en = 'Select Region:'
                                comment_ru = 'Выберите регион вашего игрового аккаунта'
                            else:
                                title_ru = f'Выберите {label}:'
                                title_en = f'Select {label}:'
                                comment_ru = f'Выберите {label}'
                    options.append({'type': 'radio_button', 'title_ru': title_ru, 'title_en': title_en, 'comment_ru': comment_ru, 'comment_en': f'Select {label} before purchasing', 'is_required': True, 'position': pos, 'variants': var_list})
                    pos += 1
            else:
                if key == 'riot_id' or 'riot id' in label.lower():
                    title_ru = 'Riot ID (Формат: Имя#TAG)'
                    title_en = 'Riot ID (Format: Name#TAG)'
                    comment_ru = 'Укажите ваш Riot ID в формате Имя#TAG (например: Player#1234)'
                    comment_en = 'Enter your Riot ID (e.g. Player#1234)'
                else:
                    if key in ['password', 'pass'] or any((w in label.lower() for w in ['password', 'пароль', 'pass'])):
                        title_ru = 'Пароль от аккаунта'
                        title_en = 'Account Password'
                        comment_ru = 'Пароль от аккаунта (только для прямого авто-пополнения)'
                        comment_en = 'Account password for automatic top-up'
                    else:
                        if (key in ['email', 'login', 'username'] or any((w in label.lower() for w in ['email', 'логин', 'login']))) and has_password_field:
                            title_ru = 'Email / Логин от аккаунта'
                            title_en = 'Email / Account Login'
                            comment_ru = 'Email или логин для автоматического входа на аккаунт'
                            comment_en = 'Account email or login for automatic top-up'
                        else:
                            if key in ['server_id', 'zone_id'] or 'server id' in label.lower() or 'zone id' in label.lower():
                                title_ru = 'Server ID / Zone ID'
                                title_en = 'Server ID / Zone ID'
                                comment_ru = 'Укажите Server ID (номер сервера в скобках рядом с ID)'
                                comment_en = 'Enter your in-game Server ID / Zone ID'
                            else:
                                if key == 'server':
                                    title_ru = 'Сервер (название сервера)'
                                    title_en = 'Server Name'
                                    comment_ru = 'Укажите точное название вашего сервера в игре'
                                    comment_en = 'Enter your in-game server name'
                                else:
                                    if key == 'region':
                                        title_ru = 'Регион / Сервер'
                                        title_en = 'Region / Server'
                                        comment_ru = 'Укажите ваш регион или сервер в игре'
                                        comment_en = 'Enter your in-game region or server'
                                    else:
                                        if key == 'platform':
                                            title_ru = 'Платформа (Android / iOS / Windows)'
                                            title_en = 'Platform (Android / iOS / Windows)'
                                            comment_ru = 'Укажите вашу игровую платформу'
                                            comment_en = 'Enter your gaming platform'
                                        else:
                                            if key == 'genshin_uid':
                                                title_ru = 'Genshin UID аккаунта'
                                                title_en = 'Genshin UID'
                                                comment_ru = 'Укажите ваш UID в игре Genshin Impact'
                                                comment_en = 'Enter your Genshin Impact UID'
                                            else:
                                                if key in ['character_name', 'role_name']:
                                                    title_ru = 'Имя персонажа (Никнейм в игре)'
                                                    title_en = 'Character Name'
                                                    comment_ru = 'Укажите ваш точный никнейм персонажа в игре'
                                                    comment_en = 'Enter your in-game character name'
                                                else:
                                                    if key == 'role_id':
                                                        title_ru = 'Role ID персонажа'
                                                        title_en = 'Role ID'
                                                        comment_ru = 'Укажите ваш Role ID персонажа в игре'
                                                        comment_en = 'Enter your in-game Role ID'
                                                    else:
                                                        if key == 'support_id' or 'support id' in label.lower():
                                                            title_ru = 'Support ID аккаунта'
                                                            title_en = 'Support ID'
                                                            comment_ru = 'Укажите ваш Support ID из настроек игры'
                                                            comment_en = 'Enter your in-game Support ID'
                                                        else:
                                                            if label and any((w in label.lower() for w in ['bigo', 'imo', 'likee', 'dena', 'tiktok', 'sky'])):
                                                                title_ru = f'{label} аккаунта'
                                                                title_en = label
                                                                comment_ru = f'Укажите ваш {label}'
                                                                comment_en = f'Enter your {label}'
                                                            else:
                                                                if 'user id' in label.lower():
                                                                    title_ru = 'User ID аккаунта'
                                                                    title_en = 'User ID'
                                                                    comment_ru = 'Укажите ваш игровой User ID'
                                                                    comment_en = 'Enter your in-game User ID'
                                                                else:
                                                                    if 'account id' in label.lower():
                                                                        title_ru = 'Account ID аккаунта'
                                                                        title_en = 'Account ID'
                                                                        comment_ru = 'Укажите ваш Account ID в игре'
                                                                        comment_en = 'Enter your in-game Account ID'
                                                                    else:
                                                                        if 'open id' in label.lower():
                                                                            title_ru = 'Open ID аккаунта'
                                                                            title_en = 'Open ID'
                                                                            comment_ru = 'Укажите ваш Open ID в игре'
                                                                            comment_en = 'Enter your in-game Open ID'
                                                                        else:
                                                                            if 'uid' in label.lower() and 'player' not in label.lower():
                                                                                title_ru = 'UID аккаунта'
                                                                                title_en = 'UID'
                                                                                comment_ru = 'Укажите ваш игровой UID'
                                                                                comment_en = 'Enter your in-game UID'
                                                                            else:
                                                                                if label and 'player' not in label.lower() and (key not in ('player_id', 'id', 'uid')):
                                                                                    title_ru = label
                                                                                    title_en = label
                                                                                    comment_ru = f'Укажите ваш {label}'
                                                                                    comment_en = f'Enter your {label}'
                                                                                else:
                                                                                    title_ru = 'Player ID / UID аккаунта'
                                                                                    title_en = 'Player ID / UID'
                                                                                    comment_ru = 'Укажите ваш точный игровой Player ID / UID'
                                                                                    comment_en = 'Enter your in-game Player ID / UID'
                options.append({'type': 'text', 'title_ru': title_ru, 'title_en': title_en, 'comment_ru': comment_ru, 'comment_en': comment_en, 'is_required': True, 'position': pos, 'variants': []})
                pos += 1
    return options
def is_topup_input_option(opt: Dict[str, Any]) -> bool:
    t_ru = (opt.get('title_ru') or opt.get('title') or '').lower()
    t_en = (opt.get('title_en') or '').lower()
    opt_type = opt.get('type', '')
    if any((k in t_ru for k in ['экспресс', 'чаев', 'подтвержд', 'проверил', 'пакет', 'номинал'])):
        return False
    else:
        if any((k in t_en for k in ['express', 'tip', 'confirm', 'package', 'denomination'])):
            return False
        else:
            if opt_type in ['text', 'multiline_text']:
                return True
            else:
                if opt_type in ['radio', 'radio_button'] and any((k in t_ru for k in ['платформ', 'сервер', 'регион', 'server', 'platform', 'region'])):
                    vars_list = opt.get('variants') or []
                    if all((float(v.get('price') or 0.0) == 0.0 for v in vars_list if isinstance(v, dict))):
                        return True
                return False
def patch_lot_topup_options(existing_options: List[Dict[str, Any]], category_id: Optional[str]=None, game_name: Optional[str]=None) -> tuple[bool, List[Dict[str, Any]]]:
    if not isinstance(existing_options, list):
        existing_options = []
    new_input_opts = build_topup_input_options(category_id=category_id, game_name=game_name)
    preserved_addons = []
    for opt in existing_options:
        if isinstance(opt, dict) and (not is_topup_input_option(opt)):
                preserved_addons.append(opt)
    existing_inputs = [opt for opt in existing_options if isinstance(opt, dict) and is_topup_input_option(opt)]
    def _sig(opts: List[Dict[str, Any]]) -> list:
        # ***<module>.patch_lot_topup_options._sig: Failure: Different control flow
        return [(o.get('type'), o.get('title_ru'), [(v.get('title_ru'), float(v.get('price') or 0)) for v in o.get('variants') or []]) for o in opts]
    if _sig(existing_inputs) == _sig(new_input_opts):
        return (False, existing_options)
    else:
        updated_options = []
        for idx, opt in enumerate(new_input_opts + preserved_addons):
            opt_copy = dict(opt)
            opt_copy['position'] = idx
            updated_options.append(opt_copy)
        return (True, updated_options)
def are_input_options_matching(live_inputs: List[Dict[str, Any]], target_inputs: List[Dict[str, Any]]) -> bool:
    # ***<module>.are_input_options_matching: Failure: Different control flow
    if len(live_inputs) != len(target_inputs):
        return False
    else:
        for live, target in zip(live_inputs, target_inputs):
            live_type = 'radio_button' if live.get('type') in ['radio', 'radio_button'] else 'text'
            target_type = 'radio_button' if target.get('type') in ['radio', 'radio_button'] else 'text'
            if live_type != target_type:
                return False
            else:
                live_title = (live.get('title_ru') or live.get('title') or '').strip().lower()
                target_title = (target.get('title_ru') or target.get('title') or '').strip().lower()
                if live_title != target_title:
                    return False
                else:
                    if target_type == 'radio_button':
                        live_vars = [(v.get('title_ru') or v.get('title') or '').strip().lower() if isinstance(v, dict) else v.get('title_ru') for v in live.get('variants') or []]
                        target_vars = [(v.get('title_ru') or v.get('title') or '').strip().lower() if isinstance(v, dict) else v.get('title_ru') for v in target.get('variants') or []]
                        if live_vars != target_vars:
                            return False
        return True
async def patch_offer_topup_options(client: Any, offer_id: int | str, target_input_options: List[Dict[str, Any]]) -> Dict[str, Any]:
    # irreducible cflow, using cdg fallback
    # ***<module>.patch_offer_topup_options: Failure: Compilation Error
    clean_id = str(offer_id).replace('GG', '').strip()
    if hasattr(client, '_clean_offer_id') and callable(client._clean_offer_id):
            res_clean = client._clean_offer_id(offer_id)
            if isinstance(res_clean, str) and res_clean:
                    clean_id = res_clean
        existing = await client.get_options(clean_id)
        if not isinstance(existing, list):
            existing = []
        current_inputs = [opt for opt in existing if isinstance(opt, dict) and is_topup_input_option(opt)]
        if are_input_options_matching(current_inputs, target_input_options):
            return {'success': True, 'status': 'already_correct', 'offer_id': clean_id}
            old_ids = [opt['id'] for opt in current_inputs if opt.get('id')]
            created_ids = []
            async def _undo() -> None:
                # ***<module>.patch_offer_topup_options._undo: Failure detected at line number 455 and instruction offset 4: Different bytecode
                if created_ids and (not await client.delete_options(clean_id, created_ids)):
                        logger.warning(f'Could not roll back new input options {created_ids} on GGsel offer #{clean_id}')
            created_count = 0
            for idx, opt in enumerate(target_input_options):
                    if not isinstance(opt, dict):
                        continue
                    opt_type = opt.get('type', 'text')
                    if opt_type in ['radio', 'radio_button']:
                        opt_type = 'radio_button'
                    else:
                        if opt_type in ['checkbox', 'check_box']:
                            opt_type = 'check_box'
                        else:
                            opt_type = 'text'
                    opt_title = opt.get('title_ru') or opt.get('title') or 'Input'
                    opt_comment = opt.get('comment_ru') or opt.get('comment') or ''
                    is_req = bool(opt.get('is_required', True))
                    opt_payload = {'type': opt_type, 'status': 'active', 'has_splitted_products': False, 'title_ru': opt_title, 'title_en': opt.get('title_en') or opt_title, 'comment_ru': opt_comment or None, 'comment_en': opt.get('comment_en') or opt_comment or None, 'is_required': is_req, 'position': idx}
                    opt_res = await client.create_options(clean_id, [opt_payload])
                    if not opt_res.get('success') or not opt_res.get('data'):
                        err_str = str(opt_res.get('error', ''))
                        if 'archived' in err_str.lower():
                            logger.info(f'Offer #{clean_id} is archived on GGsel; skipping option patch.')
                            return {'success': True, 'status': 'archived', 'offer_id': clean_id, 'message': 'Offer is archived'}
                            logger.warning(f'Failed to create option \'{opt_title}\' on GGsel offer #{clean_id}: {err_str}')
                            await _undo()
                            return {'success': False, 'status': 'error', 'error': err_str}
                        opt_obj = opt_res['data'][0] if isinstance(opt_res['data'], list) else opt_res['data']
                        option_id = opt_obj.get('id') if isinstance(opt_obj, dict) else None
                        if option_id:
                            created_ids.append(option_id)
                        raw_variants = opt.get('variants') or []
                        if option_id and raw_variants:
                            variants_payload = []
                            for v_idx, v in enumerate(raw_variants):
                                if not isinstance(v, dict):
                                    continue
                                else:
                                    v_title = v.get('title_ru') or v.get('title') or f'Variant {v_idx + 1}'
                                    variants_payload.append({'title_ru': v_title, 'title_en': v.get('title_en') or v_title, 'price': float(v.get('price') or 0.0), 'discount_type': v.get('discount_type', 'fixed'), 'impact_type': v.get('impact_type', 'increase'), 'is_default': bool(v.get('is_default', v_idx == 0)), 'status': 'active', 'position': v_idx})
                            if variants_payload:
                                var_res = await client.create_variants(clean_id, option_id, variants_payload)
                                if not var_res.get('success'):
                                    logger.error(f"Failed to create variants for option #{option_id} on offer #{clean_id}: {var_res.get('error')}")
                                    await _undo()
                                    return {'success': False, 'status': 'error', 'error': str(var_res.get('error'))}
                            created_count += 1
                            await asyncio.sleep(0.2)
                    if old_ids:
                        await asyncio.sleep(0.25)
                        if not await client.delete_options(clean_id, old_ids):
                            logger.warning(f'Could not delete old input options {old_ids} on GGsel offer #{clean_id}')
                    return {'success': True, 'status': 'updated', 'offer_id': clean_id, 'deleted_ids': old_ids, 'created_count': created_count}
                except Exception as e:
                        logger.error(f'Exception patching topup options on GGsel offer #{clean_id}: {e}', exc_info=True)
                        return {'success': False, 'status': 'error', 'error': str(e)}
def _norm_title(text: Any) -> str:
    return re.sub('[\\s:]+', ' ', str(text or '')).strip().lower()
def map_order_options_to_nova_fields(category_id: Optional[str], order_options: List[Dict[str, Any]]) -> Dict[str, str]:
    meta = get_topup_fields_meta(category_id=category_id) or {}
    fields = [f for f in meta.get('fields') or [] if isinstance(f, dict) and f.get('key')]
    by_title = {}
    for opt in order_options or []:
        val = str(opt.get('user_data') or opt.get('value') or opt.get('variant') or '').strip()
        if val:
            by_title[_norm_title(opt.get('name') or opt.get('title'))] = val
    result = {}
    for f in fields:
        generated = build_topup_input_options(category_id=category_id, meta={**meta, 'fields': [f]})
        if generated:
            titles = {_norm_title(generated[0].get('title_ru')), _norm_title(generated[0].get('title_en'))}
            val = next((by_title[t] for t in titles if t in by_title), None)
            if val is None:
                continue
            else:
                if f.get('type') == 'select':
                    for o in f.get('options') or []:
                        if isinstance(o, dict):
                            if _norm_title(val) in [_norm_title(o.get('label')), _norm_title(o.get('value'))]:
                                val = str(o.get('value') or o.get('label'))
                                break
                result[str(f['key'])] = val
    return result