# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/region_restriction_service.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import asyncio
import json
import logging
import os
import time
from typing import Any, Dict, List, Optional
from app.core.paths import nova_cache_dir
logger = logging.getLogger(__name__)
def _read_json_file_sync(path: str) -> Any:
    with open(path, 'r', encoding='utf-8') as f:
        return json.load(f)
CACHE_DIR = str(nova_cache_dir())
CACHE_FILE = os.path.join(CACHE_DIR, 'region_restrictions.json')
CACHE_TTL_SECONDS = 43200
COUNTRY_NAMES_RU: Dict[str, str] = {'DE': 'Германия', 'RU': 'Россия', 'BY': 'Беларусь', 'KZ': 'Казахстан', 'UA': 'Укр. UA', 'UZ': 'Узбекистан', 'AM': 'Армения', 'AZ': 'Азербайджан', 'GE': 'Грузия', 'MD': 'Молдова', 'TJ': 'Таджикистан', 'TM': 'Туркменистан', 'KG': 'Кыргызстан', 'CN': 'Китай', 'JP': 'Япония', 'KR': 'Южная Корея', 'US': 'США', 'GB': 'Великобритания', 'UK': 'Великобритания', 'TR': 'Турция', 'FR': 'Франция', 'IT': 'Италия', 'ES': 'Испания', 'PL': 'Польша', 'BR': 'Бразилия', 'AR': 'Аргентина', 'AU': 'Австралия', 'CA': 'Канада', 'IN': 'Индия', 'IL': 'Израиль', 'SA': 'Саудовская Аравия', 'AE': 'ОАЭ', 'IR': 'Иран', 'KP': 'Северная Корея', 'SY': 'Сирия', 'CU': 'Куба', 'VE': 'Венесуэла', 'MM': 'Мьянма', 'SD': 'Судан', 'SS': 'Южный Судан', 'AT': 'Австрия', 'CH': 'Швейцария', 'SE': 'Швеция', 'NO': 'Норвегия', 'FI': 'Финляндия', 'NL': 'Нидерланды', 'BE': 'Бельгия', 'PT': 'Португалия', 'CZ': 'Чехия', 'SK': 'Словакия', 'HU': 'Венгрия', 'RO': 'Румыния', 'BG': 'Болгария', 'GR': 'Греция'}
class RegionRestrictionService:
    _cache: Dict[str, Dict[str, Any]] = {}
    _cache_loaded: bool = False
    _last_save_time: float = 0.0
    @classmethod
    def _ensure_cache_loaded(cls):
        # irreducible cflow, using cdg fallback
        # ***<module>.RegionRestrictionService._ensure_cache_loaded: Failure: Compilation Error
        if cls._cache_loaded:
            return
        else:
            cls._cache_loaded = True
            if os.path.exists(CACHE_FILE):
                pass
        with open(CACHE_FILE, 'r', encoding='utf-8') as f:
            data = json.load(f)
            if isinstance(data, dict):
                cls._cache = data
                logger.info(f'[RegionRestrictionService] Loaded {len(cls._cache)} cached restriction profiles')
            except Exception as e:
                    logger.warning(f'[RegionRestrictionService] Failed to load disk cache: {e}')
                    cls._cache = {}
    @classmethod
    def _save_cache_to_disk(cls):
        try:
            os.makedirs(CACHE_DIR, exist_ok=True)
            with open(CACHE_FILE, 'w', encoding='utf-8') as f:
                json.dump(cls._cache, f, ensure_ascii=False, indent=2)
            cls._last_save_time = time.time()
        except Exception as e:
            logger.warning(f'[RegionRestrictionService] Failed to save disk cache: {e}')
    @classmethod
    def get_country_name_ru(cls, code: str, default_en: str='') -> str:
        c = (code or '').strip().upper()
        return COUNTRY_NAMES_RU.get(c, default_en or c)
    @classmethod
    def format_country(cls, item: Any, lang: str='ru') -> str:
        if isinstance(item, dict):
            code = (item.get('code') or '').strip().upper()
            en_name = (item.get('name') or code).strip()
        else:
            code = str(item or '').strip().upper()
            en_name = code
        if lang == 'ru':
            ru_name = cls.get_country_name_ru(code, en_name)
            return f'{ru_name} ({code})' if ru_name != code else code
        else:
            return f'{en_name} ({code})' if en_name != code else code
    @classmethod
    def get_target_regions_breakdown(cls, unavailable: List[Any], available: List[Any]) -> Dict[str, bool]:
        def _get_code(c: Any) -> str:
            if isinstance(c, dict):
                return str(c.get('code', '')).strip().upper()
            else:
                return str(c or '').strip().upper()
        unavail_codes = {_get_code(c) for c in unavailable or [] if _get_code(c)}
        avail_codes = {_get_code(c) for c in available or [] if _get_code(c)} if available else set()
        def is_code_ok(code: str) -> bool:
            if avail_codes:
                return code in avail_codes and code not in unavail_codes
            else:
                return code not in unavail_codes
        cis_codes = ['AM', 'AZ', 'GE', 'KG', 'MD', 'TJ', 'TM', 'UZ']
        cis_ok_count = sum((1 for c in cis_codes if is_code_ok(c)))
        return {'RU': is_code_ok('RU'), 'BY': is_code_ok('BY'), 'KZ': is_code_ok('KZ'), 'UA': is_code_ok('UA'), 'CIS': cis_ok_count >= len(cis_codes) // 2, 'TR': is_code_ok('TR'), 'EU': is_code_ok('DE') and is_code_ok('FR')}
    @classmethod
    def format_summary(cls, unavailable: List[Any], available: List[Any], lang: str='ru') -> Optional[str]:
        def _get_code(c: Any) -> str:
            if isinstance(c, dict):
                return str(c.get('code', '')).strip().upper()
            else:
                return str(c or '').strip().upper()
        u_count = len(unavailable or [])
        a_count = len(available or [])
        if u_count == 0:
            return
        else:
            if u_count <= 4:
                names = [cls.format_country(c, lang=lang) for c in unavailable]
                joined = ', '.join(names)
                if lang == 'ru':
                    return f'КРОМЕ: {joined}'
                else:
                    return f'EXCEPT: {joined}'
            else:
                if u_count <= 10:
                    codes = [_get_code(c) for c in unavailable if _get_code(c)]
                    joined = ', '.join(codes)
                    if lang == 'ru':
                        return f'КРОМЕ {u_count} стран ({joined})'
                    else:
                        return f'EXCEPT {u_count} countries ({joined})'
                else:
                    if a_count > 0 and a_count <= 5:
                        names = [cls.format_country(c, lang=lang) for c in available]
                        joined = ', '.join(names)
                        if lang == 'ru':
                            return f'ТОЛЬКО: {joined}'
                        else:
                            return f'ONLY: {joined}'
                    else:
                        bd = cls.get_target_regions_breakdown(unavailable, available)
                        if bd.get('CIS') and (not bd.get('EU')):
                            if lang == 'ru':
                                return 'Активируется в России и странах СНГ' if bd.get('RU') else 'Регион СНГ (без России)'
                            else:
                                return 'Activates in Russia and CIS countries' if bd.get('RU') else 'CIS Region (excl. Russia)'
                        else:
                            if lang == 'ru':
                                ru_status = 'РФ доступна' if bd.get('RU') else 'РФ недоступна'
                                return f'Регион ROW ({ru_status}, исключено {u_count} стран)'
                            else:
                                ru_status = 'RU supported' if bd.get('RU') else 'RU restricted'
                                return f'ROW Edition ({ru_status}, {u_count} countries excluded)'
    @classmethod
    def format_notice_block(cls, unavailable: List[Dict[str, str]], available: List[Dict[str, str]], lang: str='ru', marketplace: str='funpay') -> str:
        # ***<module>.RegionRestrictionService.format_notice_block: Failure: Different control flow
        u_count = len(unavailable or [])
        a_count = len(available or [])
        if u_count == 0:
            return ''
        else:
            ru = lang == 'ru'
            is_ggsel = 'ggsel' in (marketplace or '').lower()
            bullet = '— ' if is_ggsel else '• '
            def block(heading: str, lines: List[str]) -> str:
                head = f'▸ {heading}' if is_ggsel else f'{heading}:'
                return head + '\n' + '\n'.join(lines) + '\n\n'
            def countries(items: List[Dict[str, str]]) -> List[str]:
                return [f'{bullet}{cls.format_country(c, lang)}' for c in items]
            if u_count <= 12:
                if is_ggsel:
                    return block('Исключённые страны' if ru else 'Excluded countries', 'Код отклоняется в профилях из:' if ru else ['The code is rejected in profiles from:'] + countries(unavailable))
                else:
                    return block('Ограничения по регионам' if ru else 'Region restrictions', ('Ключ не активируется на аккаунтах из этих стран:' if ru else ['The key does not activate on accounts from:'] + countries(unavailable)) + (['Проверьте страну аккаунта перед покупкой.'] if ru else ['Check your account country before buying.']))
            else:
                if 0 < a_count <= 12:
                    if is_ggsel:
                        return block('Допустимые страны' if ru else 'Allowed countries', 'Код принимают лишь профили из:' if ru else ['The code is accepted only by profiles from:'] + countries(available))
                    else:
                        return block('Где активируется' if ru else 'Where it activates', ('Ключ активируется только на аккаунтах из этих стран:' if ru else ['The key activates only on accounts from:'] + countries(available)) + (['В других странах ключ не активируется.'] if ru else ['It does not activate in other countries.']))
                else:
                    bd = cls.get_target_regions_breakdown(unavailable, available)
                    yes, no = ('активируется', 'не активируется') if ru else ('activates', 'does not activate')
                    popular = [('Россия (RU)', 'RU'), ('Казахстан (KZ)', 'KZ'), ('Беларусь (BY)', 'BY'), ('Укр. UA', 'UA'), ('Страны СНГ', 'CIS'), ('Турция (TR)', 'TR'), ('Европа, США и остальной мир', 'EU')] if ru else [('Europe, USA and the rest of the world', 'EU'), ('Russia (RU)', 'RU'), ('Kazakhstan (KZ)', 'KZ'), ('Belarus (BY)', 'BY'), ('Ukraine (UA)', 'UA'), ('Turkey (TR)', 'TR')]
                    top = unavailable[:8]
                    more = u_count - len(top)
                    lines = 'Издание Rest of the World: активируется в большинстве стран, кроме списка исключений.' if ru else ['Rest of the World edition: activates in most countries except the exclusion list.']
                    lines += [f'{bullet}{label}: {(yes if bd.get(code, True) else no)}' for label, code in popular]
                    lines.append(f'Исключения ({u_count} стран):' if ru else f'Excluded ({u_count} countries):')
                    lines += countries(top)
                    if more > 0:
                        lines.append(f'{bullet}и ещё {more}' if ru else f'{bullet}and {more} more')
                    return block('Регионы' if ru else 'Regions', lines)
    @staticmethod
    def activates_in_allowed_countries(restriction: Dict[str, Any]) -> bool:
        # ***<module>.RegionRestrictionService.activates_in_allowed_countries: Failure: Compilation Error
        from app.constants import ALLOWED_KEY_COUNTRIES
        def codes(key: str) -> set:
            return {str(c.get('code') if isinstance(c, dict) else c).strip().upper() for c in restriction.get(key, [])}
        unavail, avail = (codes('unavailable'), codes('available'))
            return any((c in avail and c not in unavail for c in ALLOWED_KEY_COUNTRIES))
        else:
            return any((c not in unavail for c in ALLOWED_KEY_COUNTRIES))
    @staticmethod
    def with_store_blocks(game_id: str, unavailable: List[Any], appid: Optional[int]=None) -> List[Any]:
        from app.services.steam_store_region import SteamStoreRegion
        blocked = SteamStoreRegion.blocked_for_game(game_id, appid) if game_id else []
        if not blocked:
            return list(unavailable or [])
        else:
            have = {str(c.get('code') if isinstance(c, dict) else c).strip().upper() for c in unavailable or []}
            names = {'RU': 'Russia', 'BY': 'Belarus'}
            extra = [{'code': c, 'name': names[c], 'source': 'steam_store'} for c in blocked if c not in have]
            return extra + list(unavailable or [])
    @classmethod
    def _profile(cls, game_id: str, cached_at: float, has_availability: bool, unavailable: List[Any], available: List[Any], appid: Optional[int]=None, notices: bool=True) -> Dict[str, Any]:
        unavailable = cls.with_store_blocks(game_id, unavailable, appid)
        out = {'game_id': game_id, 'cached_at': cached_at, 'is_fresh': time.time() - cached_at < CACHE_TTL_SECONDS, 'has_availability': has_availability, 'has_restrictions': len(unavailable) > 0, 'unavailable': unavailable, 'available': available, 'summary_ru': cls.format_summary(unavailable, available, 'ru'), 'summary_en': cls.format_summary(unavailable, available, 'en')}
        if notices:
            for lang in ['ru', 'en']:
                for mp, suffix in [('funpay', 'fp'), ('ggsel', 'gg')]:
                    out[f'notice_block_{lang}_{suffix}'] = cls.format_notice_block(unavailable, available, lang, mp)
        return out
    @classmethod
    def get_cached_restriction(cls, game_id: str, appid: Optional[int]=None) -> Optional[Dict[str, Any]]:
        if not game_id:
            return
        else:
            cls._ensure_cache_loaded()
            cached = cls._cache.get(game_id)
            if not cached:
                if not cls.with_store_blocks(game_id, [], appid):
                    return
                else:
                    return cls._profile(game_id, time.time(), False, [], [], appid, notices=False)
            else:
                available = cached.get('available', [])
                return cls._profile(game_id, cached.get('cached_at', 0), cached.get('has_availability', bool(available)), cached.get('unavailable', []), available, appid, notices=False)
    @classmethod
    async def get_restrictions(cls, game_id: str, force_refresh: bool=False, nova_client: Optional[Any]=None) -> Dict[str, Any]:
        # irreducible cflow, using cdg fallback
        # ***<module>.RegionRestrictionService.get_restrictions: Failure: Compilation Error
        if not game_id:
            return {'game_id': '', 'has_restrictions': False, 'unavailable': [], 'available': [], 'summary_ru': None, 'summary_en': None}
        else:
            cls._ensure_cache_loaded()
            now = time.time()
            cached = cls._cache.get(game_id)
            if not force_refresh and cached and (now - cached.get('cached_at', 0) < CACHE_TTL_SECONDS):
                return cls._profile(game_id, cached.get('cached_at', 0), cached.get('has_availability', True), cached.get('unavailable', []), cached.get('available', []))
            else:
                if not nova_client:
                    from app.connectors.nova_gifts_client import NovaGiftsClient
                    nova_client = NovaGiftsClient()
            raw = await nova_client.get_gamekey_region_restriction(game_id)
            if raw.get('ok'):
                unavailable = raw.get('unavailable', [])
                available = raw.get('available', [])
                has_avail = raw.get('has_availability', True)
                profile = {'cached_at': now, 'has_availability': has_avail, 'unavailable': unavailable, 'available': available}
                cls._cache[game_id] = profile
                cls._save_cache_to_disk()
                return cls._profile(game_id, now, has_avail, unavailable, available)
                logger.warning(f"[RegionRestrictionService] API returned non-OK for {game_id}: {raw.get('error')}")
                                    if cached:
                                        return cls._profile(game_id, cached.get('cached_at', 0), cached.get('has_availability', True), cached.get('unavailable', []), cached.get('available', []))
                                    else:
                                        return cls._profile(game_id, 0, False, [], [])
                    except Exception as e:
                            logger.warning(f'[RegionRestrictionService] Failed to query restrictions for {game_id}: {e}')
    @classmethod
    async def sync_active_restrictions(cls, batch_limit: int=5, delay_seconds: float=1.0) -> int:
        # irreducible cflow, using cdg fallback
        # ***<module>.RegionRestrictionService.sync_active_restrictions: Failure: Compilation Error
        cls._ensure_cache_loaded()
        now = time.time()
        gamekeys_path = os.path.join(CACHE_DIR, 'gamekeys.json')
        if not os.path.exists(gamekeys_path):
            return 0
        else:
            try:
                gamekeys = await asyncio.to_thread(_read_json_file_sync, gamekeys_path)
            except Exception:
                return 0
            if not isinstance(gamekeys, list):
                return 0
            else:
                candidate_ids = []
                for k in gamekeys:
                    if k.get('region_restriction') is True:
                        gid = k.get('game_id')
                        if gid:
                            candidate_ids.append(gid)
                def sort_key(gid: str) -> float:
                    if gid not in cls._cache:
                        return 0.0
                    else:
                        return float(cls._cache[gid].get('cached_at', 0))
                candidate_ids.sort(key=sort_key)
                from app.connectors.nova_gifts_client import NovaGiftsClient
                nova_client = NovaGiftsClient()
                synced_count = 0
                for gid in candidate_ids:
                    pass
                if synced_count >= batch_limit:
                    break
                else:
                    cached_entry = cls._cache.get(gid)
                    if cached_entry and now - cached_entry.get('cached_at', 0) < CACHE_TTL_SECONDS:
                            continue
                    res = await nova_client.get_gamekey_region_restriction(gid)
                    if res.get('ok'):
                        cls._cache[gid] = {'cached_at': now, 'has_availability': res.get('has_availability', True), 'unavailable': res.get('unavailable', []), 'available': res.get('available', [])}
                        synced_count += 1
                        logger.info(f"[RegionRestrictionService] Synced restriction profile for \'{gid}\' ({len(res.get('unavailable', []))} restricted countries)")
                        if '429' in str(res.get('error', '')):
                            logger.warning('[RegionRestrictionService] Hit 429 rate limit during background sync; backing off')
                                break
                                            if delay_seconds > 0:
                                                await asyncio.sleep(delay_seconds)
                if synced_count > 0:
                    cls._save_cache_to_disk()
                    logger.info(f'[RegionRestrictionService] Background sync complete: updated {synced_count} items (total cached: {len(cls._cache)})')
                return synced_count
                            except Exception as e:
                                    logger.warning(f'[RegionRestrictionService] Error syncing \'{gid}\': {e}')