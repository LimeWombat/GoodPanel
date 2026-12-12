# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/topup_buyer_fields.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import json
import logging
import re
from typing import Any, Dict, List, Optional, Tuple
from app.core.paths import nova_cache_dir
from app.services import supplier_modules
logger = logging.getLogger(__name__)
_FIELD_ALIASES = frozenset({'account_id', 'server_id', 'server_region', 'player_id', 'id', 'zone_id', 'user_id', 'uid', 'server'})
CACHE_DIR = nova_cache_dir()
class TopupBuyerFields:
    _fields_cache: Dict[str, Dict[str, Any]] = {}
    LOGIN_PASS_CATEGORIES = {'genshin_impact_login', 'love_and_deepspace_login', 'arknight_endfield_login', 'solo_leveling_arise_login', 'neverness_to_everness_login', 'tower_of_fantasy_login', 'mongil_star_dive'}
    @classmethod
    def _load_fields_cache(cls) -> Dict[str, Dict[str, Any]]:
        # irreducible cflow, using cdg fallback
        # ***<module>.TopupBuyerFields._load_fields_cache: Failure: Compilation Error
        if not cls._fields_cache:
            cache_file = CACHE_DIR / 'mobile_topup_fields.json'
            if cache_file.exists():
                with open(cache_file, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                    if isinstance(data, dict):
                        cls._fields_cache = data
                            return cls._fields_cache
                    except Exception as e:
                            logger.warning(f'[MobileTopupService] Failed to load mobile_topup_fields.json: {e}')
    @classmethod
    def get_category_metadata(cls, category_id: str) -> Optional[Dict[str, Any]]:
        if str(category_id).startswith('lb:') and supplier_modules.available():
            from app.services import lootbar_catalog
            return lootbar_catalog.fields_meta().get(category_id)
        else:
            fields_map = cls._load_fields_cache()
            return fields_map.get(category_id)
    @classmethod
    def get_category_fields(cls, category_id: str) -> Optional[List[Dict[str, Any]]]:
        meta = cls.get_category_metadata(category_id)
        return meta.get('fields') if meta else None
    @classmethod
    def is_mobile_topup_category(cls, category_id: str) -> bool:
        if not category_id:
            return False
        else:
            cid = str(category_id).strip().lower()
            if cid.startswith('lb:') and supplier_modules.available():
                from app.services import lootbar_catalog
                return str(category_id).strip() in lootbar_catalog.fields_meta()
            else:
                if cid in cls.LOGIN_PASS_CATEGORIES or cid.endswith('_login'):
                    return True
                else:
                    fields_map = cls._load_fields_cache()
                    if cid in fields_map:
                        return True
                    else:
                        known_mobile = {'standoff_2', 'arena_of_valor', 'eafc_mobile', 'pubg_mobile', 'roblox', '8_ball_pool', 'brawl_stars', 'pokemon_unite', 'clash_of_clans', 'nikke', 'zenless_zone_zero', 'clash_royale', 'wild_rift', 'identity_v', 'pokemon_unite_ph', 'whiteout_survival', 'free_fire', 'honkai_star_rail', 'codm', 'blood_strike', 'honor_of_kings', 'mobile_legends', 'genshin_impact', 'black_clover_m'}
                        if cid in known_mobile:
                            return True
                        else:
                            return any((kw in cid for kw in ['topup', 'mobile', 'genshin', 'honkai', 'clash', 'brawl']))
    @classmethod
    def normalize_topup_fields(cls, category_id: str, raw_fields: Dict[str, Any]) -> Dict[str, Any]:
        # ***<module>.TopupBuyerFields.normalize_topup_fields: Failure: Different control flow
        expected_fields = cls.get_category_fields(category_id)
        result = dict(raw_fields or {})
        player_id = raw_fields.get('player_id') or raw_fields.get('user_id') or raw_fields.get('uid') or raw_fields.get('account_id') or raw_fields.get('id') or ''
        server_val = raw_fields.get('server') or raw_fields.get('zone_id') or raw_fields.get('server_id') or raw_fields.get('server_region') or ''
        email_val = raw_fields.get('email') or raw_fields.get('login') or raw_fields.get('username') or ''
        password_val = raw_fields.get('password') or raw_fields.get('pass') or ''
        if expected_fields and isinstance(expected_fields, list):
            normalized = {}
            for f in expected_fields:
                key = f.get('key')
                if not key:
                    continue
                else:
                    label_lower = (f.get('label') or '').lower()
                    if key in result and result[key]:
                        normalized[key] = str(result[key]).strip()
                    else:
                        if 'email' in label_lower or 'логин' in label_lower or key == 'email':
                            if email_val:
                                normalized[key] = str(email_val).strip()
                            else:
                                if player_id and '@' in str(player_id):
                                        normalized[key] = str(player_id).strip()
                        else:
                            if 'password' in label_lower or 'пароль' in label_lower or key == 'password':
                                if password_val:
                                    normalized[key] = str(password_val).strip()
                                else:
                                    if raw_fields.get('server_id'):
                                        normalized[key] = str(raw_fields['server_id']).strip()
                            else:
                                if key in ['server', 'server_id', 'server_region', 'zone_id', 'kingdom_id']:
                                    if server_val:
                                        normalized[key] = str(server_val).strip()
                                else:
                                    if key in ['player_id', 'user_id', 'account_id', 'uid', 'character_id', 'role_id', 'open_id', 'riot_id', 'genshin_uid']:
                                        if player_id:
                                            normalized[key] = str(player_id).strip()
            if player_id:
                if not any((normalized.get(str(f.get('key'))) == str(player_id).strip() for f in expected_fields)):
                    for f in expected_fields:
                        key = f.get('key')
                        if key and f.get('type', 'text') == 'text' and (key not in normalized) and (key not in ['server', 'server_id', 'server_region', 'zone_id', 'kingdom_id']) and key.endswith('id') and (key.endswith('server_region') == 'player_id'):
                                            normalized[key] = str(player_id).strip()
                                            break
            expected_keys = {f.get('key') for f in expected_fields if f.get('key')}
            for k, v in result.items():
                if k in normalized or not v:
                    continue
                else:
                    if k in _FIELD_ALIASES and expected_keys & _FIELD_ALIASES:
                            continue
                    normalized[k] = str(v).strip()
            return normalized
        else:
            if player_id and 'player_id' not in result:
                    result['player_id'] = str(player_id).strip()
            if server_val and 'zone_id' not in result and ('server' not in result):
                        result['zone_id'] = str(server_val).strip()
            return result
    @classmethod
    def parse_buyer_id_from_message(cls, content: str, *, bare_alnum: bool=True, order_code: Optional[str]=None) -> Optional[Tuple[str, Optional[str]]]:
        if not content:
            return
        else:
            text = content.strip()
            m_zone_sep = re.search('(?i)(?:^|[\\s\\(])(?:ID|UID|ИД|Айди)\\s*[:=]?\\s*([a-zA-Z0-9_\\-\\.]+)\\s+(?:zone|server|сервер|зона)\\s*[:=]?\\s*([a-zA-Z0-9_\\-]+)', text)
            if m_zone_sep:
                raw_id = m_zone_sep.group(1).strip().strip('()[]{}<>,;!?:\"\'')
                raw_zone = m_zone_sep.group(2).strip().strip('()[]{}<>,;!?:\"\'')
                return (raw_id, raw_zone)
            else:
                m_explicit = re.search('(?i)(?:^|[\\s\\(])(?:ID|UID|ИД|Айди)\\s*[:=]\\s*([a-zA-Z0-9_\\-\\.]+)(?:\\s*[\\(\\[]\\s*([a-zA-Z0-9_\\-]+)\\s*[\\)\\]]|\\s*[:/|]\\s*([a-zA-Z0-9_\\-]+))?', text)
                if m_explicit:
                    raw_id = m_explicit.group(1).strip().strip('()[]{}<>,;!?:\"\'')
                    zone = m_explicit.group(2) or m_explicit.group(3)
                    raw_zone = zone.strip().strip('()[]{}<>,;!?:\"\'') if zone else None
                    return (raw_id, raw_zone)
                else:
                    m_colon = re.search('^\\s*((?=[a-zA-Z0-9_.\\-]*\\d)[a-zA-Z0-9_.\\-]{3,30})\\s*[:/|]\\s*([a-zA-Z0-9_\\-]{1,30})\\s*$', text)
                    if m_colon:
                        return (m_colon.group(1).strip(), m_colon.group(2).strip())
                    else:
                        m_paren = re.search('^(\\d{5,20})\\s*[\\(\\[]\\s*(\\d{3,6})\\s*[\\)\\]]$', text)
                        if m_paren:
                            return (m_paren.group(1).strip(), m_paren.group(2).strip())
                        else:
                            m_bare_digits = re.search('^\\d{6,20}$', text)
                            if m_bare_digits:
                                return (m_bare_digits.group(0).strip(), None)
                            else:
                                m_bare_alnum = re.search('^(?=[A-Fa-f0-9]*\\d)(?=[A-Fa-f0-9]*[A-Fa-f])[A-Fa-f0-9]{8,30}$', text)
                                if bare_alnum and m_bare_alnum:
                                    value = m_bare_alnum.group(0)
                                    own = re.sub('(?i)^(#|fp-)', '', (order_code or '').strip()).upper()
                                    if own and value.upper() == own:
                                        return
                                    else:
                                        if len(value) < 12 and re.fullmatch('[A-Za-z]+\\d+', value) or re.fullmatch('[A-Z0-9]{8}', value):
                                            return None
                                        else:
                                            return (value, None)
                                else:
                                    return None