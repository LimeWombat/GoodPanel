# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/connectors/funpay_schema.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

global _funpay_games_cache
global _funpay_games_cache_timestamp
import asyncio
import json
import logging
import re
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple, cast
from bs4 import BeautifulSoup
from curl_cffi import requests
from app.connectors.funpay_parsers import _attr, _attr_req
from app.connectors.funpay_schema_forms import _form_field_label, form_has_images
from app.constants import FunPayNodes
from app.core.config import settings as _settings
logger = logging.getLogger('app.connectors.funpay')
_funpay_games_cache: List[Dict[str, Any]] = []
_funpay_games_cache_timestamp: float = 0.0
FUNPAY_SCHEMA_TTL_SECONDS = 86400
_funpay_node_schema_cache: Dict[str, Tuple[float, Dict[str, Any]]] = {}
def _schema_file() -> Path:
    return Path(_settings.DATA_DIR) / 'funpay_schemas.json'
def _schema_is_usable(schema: Any) -> bool:
    return isinstance(schema, dict) and bool(schema.get('server_id') or schema.get('selects'))
def _schema_disk_load() -> Dict[str, Any]:
    try:
        data = json.loads(_schema_file().read_text(encoding='utf-8'))
        if isinstance(data, dict):
            return data
        else:
            return {}
    except (OSError, ValueError):
        return {}
def schema_cache_get(key: str, ttl: float=FUNPAY_SCHEMA_TTL_SECONDS) -> Optional[Dict[str, Any]]:
    now = time.time()
    hit = _funpay_node_schema_cache.get(key)
    if hit and now - hit[0] < ttl:
        return hit[1]
    else:
        entry = _schema_disk_load().get(key)
        if isinstance(entry, dict) and now - float(entry.get('at') or 0) < ttl and _schema_is_usable(entry.get('schema')):
            _funpay_node_schema_cache[key] = (float(entry['at']), entry['schema'])
            return cast(Optional[Dict[str, Any]], entry['schema'])
        else:
            return None
def schema_cache_put(key: str, schema: Dict[str, Any]) -> None:
    if not _schema_is_usable(schema):
        return
    else:
        now = time.time()
        _funpay_node_schema_cache[key] = (now, schema)
        try:
            data = _schema_disk_load()
            data[key] = {'at': now, 'schema': schema}
            path = _schema_file()
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp = path.with_suffix('.tmp')
            tmp.write_text(json.dumps(data, ensure_ascii=False), encoding='utf-8')
            tmp.replace(path)
        except OSError as e:
            logger.warning(f'FunPay schema cache not written: {e}')
            return
def schema_cache_clear() -> None:
    _funpay_node_schema_cache.clear()
    try:
        _schema_file().unlink(missing_ok=True)
    except OSError:
        return None
_FUNPAY_FALLBACK_GAMES: List[Dict[str, Any]] = [{'title': 'League of Legends', 'sections': [{'node_id': '1315', 'title': 'Riot Points', 'url': 'https://funpay.com/lots/1315/'}, {'node_id': '85', 'title': 'Аккаунты', 'url': 'https://funpay.com/lots/85/'}, {'node_id': '2132', 'title': 'Донат', 'url': 'https://funpay.com/lots/2132/'}]}, {'title': 'Valorant', 'sections': [{'node_id': '1058', 'title': 'Points', 'url': 'https://funpay.com/lots/1058/'}, {'node_id': '612', 'title': 'Аккаунты', 'url': 'https://funpay.com/lots/612/'}, {'node_id': '3388', 'title': 'Донат', 'url': 'https://funpay.com/lots/3388/'}]}, {'title': 'Cyberpunk 2077', 'sections': [{'node_id': '976', 'title': 'Ключи', 'url': 'https://funpay.com/lots/976/'}, {'node_id': '977', 'title': 'Аккаунты', 'url': 'https://funpay.com/lots/977/'}]}, {'title': 'Steam', 'sections': [{'node_id': '1086', 'title': 'Баланс кошелька', 'url': 'https://funpay.com/lots/1086/'}, {'node_id': '211', 'title': 'Игры (Gifts)', 'url': 'https://funpay.com/lots/211/'}, {'node_id': '89', 'title': 'Ключи', 'url': 'https://funpay.com/lots/89/'}, {'node_id': '147', 'title': 'Аккаунты', 'url': 'https://funpay.com/lots/147/'}]}]
async def get_funpay_all_games() -> List[Dict[str, Any]]:
    global _funpay_games_cache
    global _funpay_games_cache_timestamp
    import os
    import time
    if os.environ.get('PYTEST_CURRENT_TEST'):
        return _FUNPAY_FALLBACK_GAMES
    else:
        if _funpay_games_cache and time.time() - _funpay_games_cache_timestamp < 7200:
            return _funpay_games_cache
        else:
            def _sync_fetch_games() -> Any:
                import httpx
                from bs4 import BeautifulSoup
                headers = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36', 'Accept-Language': 'ru-RU,ru;q=0.9,en-US;q=0.8,en;q=0.7'}
                res = []
                try:
                    r = httpx.get('https://funpay.com/', headers=headers, timeout=12.0)
                    if r.status_code == 200:
                        html_text = r.content.decode('utf-8', errors='replace')
                        soup = BeautifulSoup(html_text, 'html.parser')
                        for g in soup.find_all('div', class_='promo-game-item'):
                            title_el = g.find('div', class_='game-title')
                            if not title_el:
                                continue
                            else:
                                game_title = title_el.text.strip()
                                sections = []
                                for a in g.find_all('a', href=True):
                                    href = _attr_req(a, 'href')
                                    if '/lots/' in href:
                                        node_id = href.rstrip('/').split('/')[(-1)]
                                        sec_title = a.text.strip()
                                        if sec_title and sec_title != game_title:
                                                sections.append({'node_id': node_id, 'title': sec_title, 'url': f'https://funpay.com/lots/{node_id}/'})
                                if sections:
                                    res.append({'title': game_title, 'sections': sections})
                except Exception as e:
                    logger.warning(f'Failed to fetch games from funpay.com: {e}')
                return res
            parsed_games = await asyncio.to_thread(_sync_fetch_games)
            if parsed_games:
                _funpay_games_cache = parsed_games
                _funpay_games_cache_timestamp = time.time()
                return _funpay_games_cache
            else:
                return _FUNPAY_FALLBACK_GAMES
async def get_funpay_node_schema(node_id: int | str, golden_key: Optional[str]=None, offer_id: Optional[int | str]=None, refresh: bool=False) -> Dict[str, Any]:
    # irreducible cflow, using cdg fallback
    # ***<module>.get_funpay_node_schema: Failure: Compilation Error
    key_str = f'{node_id}:{offer_id}' if offer_id else str(node_id)
    if not refresh:
        cached = schema_cache_get(key_str)
        if cached is not None:
            return cached
    if not golden_key:
        from sqlalchemy import select
        from app.core.crypto import decrypt_secret
        from app.db.session import async_session_maker
        from app.models.marketplace_account import MarketplaceAccount
        async with async_session_maker() as db_sess:
            acc_res = await db_sess.execute(select(MarketplaceAccount).where(MarketplaceAccount.marketplace == 'funpay'))
            acc = acc_res.scalars().first()
            if acc and acc.credentials_encrypted:
                    golden_key = decrypt_secret(acc.credentials_encrypted)
        def _sync_fetch_schema() -> Any:
            try:
                s = requests.Session(impersonate='chrome120')
                cookies = {'cy': 'rub', 'locale': 'ru'}
                if golden_key:
                    cookies['golden_key'] = golden_key
                s.cookies.update(cookies)
                headers = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36', 'Accept-Language': 'ru-RU,ru;q=0.9'}
                url = f'https://funpay.com/lots/offerEdit?offer={offer_id}' if offer_id else f'https://funpay.com/lots/offerEdit?node={node_id}'
                r = s.get(url, headers=headers, timeout=12.0)
                if r.status_code != 200:
                    return {'server_id': [], 'selects': [], 'inputs': []}
                else:
                    soup = BeautifulSoup(r.content.decode('utf-8', errors='replace'), 'html.parser')
                    form = soup.find('form', class_='form-offer-editor')
                    if not form:
                        return {'server_id': [], 'selects': [], 'inputs': []}
                    else:
                        schema = {'server_id': [], 'selects': [], 'inputs': [], 'has_summary': bool(form.find(['input', 'textarea'], {'name': 'fields[summary][ru]'})), 'has_images': form_has_images(form)}
            except Exception as e:
                logger.warning(f'Error fetching FunPay schema for node {node_id}: {e}')
                return {'server_id': [], 'selects': [], 'inputs': []}
            server_sel = form.find('select', {'name': 'server_id'})
            if server_sel:
                for opt in server_sel.find_all('option'):
                    v = (_attr(opt, 'value') or '').strip()
                    t = opt.text.strip()
                    if not v and (not t):
                            continue
                    schema['server_id'].append({'value': v, 'label': t or v})
            for sel in form.find_all('select'):
                name = sel.get('name')
                if not name or name == 'server_id':
                    continue
                else:
                    opts = []
                    for opt in sel.find_all('option'):
                        v = (_attr(opt, 'value') or '').strip()
                        t = opt.text.strip()
                        if not v and (not t):
                                continue
                        opts.append({'value': v, 'label': t or v})
                    schema['selects'].append({'name': name, 'label': _form_field_label(sel), 'options': opts})
            for inp in form.find_all(['input', 'textarea']):
                name = inp.get('name')
                t = _attr(inp, 'type') or 'text'
                if not name or name in ['csrf_token', 'form_created_at', 'offer_id', 'node_id', 'location', 'deleted', 'active', 'auto_delivery', 'price', 'amount', 'secrets', 'fields[images]', 'fields[desc][ru]', 'fields[desc][en]', 'fields[payment_msg][ru]', 'fields[payment_msg][en]', 'fields[summary][ru]', 'fields[summary][en]']:
                    continue
                else:
                    if t not in ['hidden', 'checkbox']:
                        schema['inputs'].append({'name': name, 'type': t, 'label': _form_field_label(inp), 'placeholder': _attr(inp, 'placeholder') or ''})
            return schema
        schema_data = await asyncio.to_thread(_sync_fetch_schema)
        schema_cache_put(key_str, schema_data)
        return cast(Dict[str, Any], schema_data)
            except Exception as e:
                    logger.debug(f'Could not auto-fetch golden_key for node schema: {e}')
def auto_match_funpay_fields(schema: Dict[str, Any], region: Optional[str]=None, variation: Optional[str]=None, delivery_method: Optional[str]=None, game_name: Optional[str]=None, item_type: Optional[str]=None) -> Dict[str, str]:
    # ***<module>.auto_match_funpay_fields: Failure: Compilation Error
    matched = {}
    reg_clean = (region or '').lower().strip()
    var_clean = (variation or '').lower().strip()
    method_clean = (delivery_method or '').lower().strip()
    it_clean = (item_type or '').lower().strip()
    is_key = it_clean in ['key', 'gamekeys', 'keys'] or 'ключ' in it_clean
    for inp in schema.get('inputs', []):
        i_name = inp.get('name')
        if not i_name:
            continue
        else:
            lower_name = i_name.lower()
            placeholder = (_attr(inp, 'placeholder') or '').lower()
            is_name_field = i_name in ['fields[name][ru]', 'fields[name][en]', 'fields[name]', 'fields[game]', 'fields[title]'] or any((k in lower_name for k in ['name', 'game', 'title'])) or any((k in placeholder for k in ['название', 'игра', 'game', 'name', 'наименование']))
            if is_name_field and game_name:
                    matched[i_name] = game_name
    if game_name and 'fields[name][ru]' not in matched:
            matched['fields[name][ru]'] = game_name
    if schema.get('server_id'):
        for opt in schema['server_id']:
            lbl = opt['label'].lower()
            val = opt['value']
            if not val:
                continue
            else:
                if reg_clean and (reg_clean in lbl or (any((r in reg_clean for r in ['ru', 'россия', 'russia'])) and 'росси' in lbl)):
                        matched['server_id'] = val
                        break
                if reg_clean and any((r in reg_clean for r in ['tr', 'турция', 'turkey'])) and ('turkey' in lbl):
                            matched['server_id'] = val
                            break
                if reg_clean and any((r in reg_clean for r in ['eu', 'европа', 'europe'])) and ('eu' in lbl) and ('<Code311 code object _schema_file at 0x11e10a9c0, file app/connectors/funpay_schema.py>, line 37' in lbl):
                            matched['server_id'] = val
                            break
        if 'server_id' not in matched and schema['server_id']:
                valid = [o['value'] for o in schema['server_id'] if o['value']]
                if valid:
                    matched['server_id'] = valid[0]
    for sel in schema.get('selects', []):
        s_name = sel['name']
        opts = sel['options']
        if not opts:
            continue
        else:
            if s_name == 'fields[region]':
                chosen = None
                for o in opts:
                    ol = o['label'].lower()
                    ov = o['value'].lower()
                    if not o['value']:
                        continue
                    else:
                        if any((r in reg_clean for r in ['ru', 'россия', 'russia'])) and (ol in ['ru', 'россия'] or ov in ['ru', 'россия']):
                                chosen = o['value']
                                break
                        if any((r in reg_clean for r in ['tr', 'турция', 'turkey'])) and (ol in ['tr', 'турция'] or ov in ['tr', 'турция']):
                                chosen = o['value']
                                break
                        if any((r in reg_clean for r in ['eu', 'европа', 'europe'])) and (ol in ['eu', 'европа'] or ov in ['eu', 'европа']):
                                chosen = o['value']
                                break
                        if any((r in reg_clean for r in ['kz', 'казахстан', 'kazakhstan'])) and (ol in ['kz', 'казахстан'] or ov in ['kz', 'казахстан']):
                                chosen = o['value']
                                break
                        if any((r in reg_clean for r in ['ua', 'украина', 'ukraine'])) and (ol in ['ua', 'украина'] or ov in ['ua', 'украина']):
                                chosen = o['value']
                                break
                        if any((r in reg_clean for r in ['cis', 'снг'])):
                            if ol in ('cis', 'снг') or ov in ('cis', 'снг'):
                                chosen = o['value']
                                break
                if not chosen and opts:
                        for o in opts:
                            if 'другой' in o['label'].lower() or 'global' in o['label'].lower():
                                chosen = o['value']
                                break
                if not chosen and opts:
                        chosen = opts[0]['value']
                if chosen:
                    matched[s_name] = chosen
            else:
                if s_name == 'fields[region2]':
                    chosen = None
                    for o in opts:
                        ol = o['label'].lower()
                        ov = o['value'].lower()
                        if not o['value']:
                            continue
                        else:
                            if any((r in reg_clean for r in ['ru', 'россия', 'russia'])) and ('russia' in ov or 'росси' in ol):
                                    chosen = o['value']
                                    break
                            if any((r in reg_clean for r in ['cis', 'снг', 'kz', 'ua'])) and ('cis' in ov or 'снг' in ol):
                                    chosen = o['value']
                                    break
                            if any((r in reg_clean for r in ['eu', 'европа', 'europe', 'tr'])) and ('europe' in ov or 'европ' in ol):
                                    chosen = o['value']
                                    break
                            if 'global' in reg_clean and ('global' in ov or 'весь' in ol):
                                    chosen = o['value']
                                    break
                    if not chosen and opts:
                            for o in opts:
                                if 'global' in o['value'].lower() or 'global' in o['label'].lower():
                                    chosen = o['value']
                                    break
                    if not chosen and opts:
                            chosen = opts[0]['value']
                    if chosen:
                        matched[s_name] = chosen
                else:
                    if 'method' in s_name:
                        chosen = None
                        for o in opts:
                            ol = o['label'].lower()
                            if not o['value']:
                                continue
                            else:
                                if (is_key or any((w in method_clean for w in ['код', 'key', 'ключ', 'карт']))) and any((w in ol for w in ['ключ', 'цифров', 'код'])):
                                        chosen = o['value']
                                        break
                                if any((w in method_clean for w in ['заход', 'account', 'login'])) and 'заход' in ol:
                                        chosen = o['value']
                                        break
                                if 'подар' in method_clean and 'подар' in ol:
                                        chosen = o['value']
                                        break
                        if not chosen and opts:
                                valid = [o['value'] for o in opts if o['value']]
                                if valid:
                                    chosen = valid[0]
                        if chosen:
                            matched[s_name] = chosen
                    else:
                        if 'type' in s_name:
                            chosen = None
                            for o in opts:
                                ol = o['label'].lower()
                                ov = o['value'].lower()
                                if not o['value']:
                                    continue
                                else:
                                    if any((w in (var_clean + ' ' + (game_name or '').lower())) and 'dlc' in ol + ' ' + ov:
                                            chosen = o['value']
                                            break
                                    if 'игра' in ol or 'game' in ov:
                                        chosen = o['value']
                                        break
                                    else:
                                        if any((w in method_clean for w in ['заход', 'account', 'login'])) and 'заход' in ol:
                                                chosen = o['value']
                                                break
                                        if any((w in method_clean for w in ['код', 'key', 'ключ', 'карт'])) and ('карт' in ol or 'ключ' in ol):
                                                chosen = o['value']
                                                break
                                        if 'официальн' in ol:
                                            chosen = o['value']
                                            break
                                        else:
                                            if 'продажа' in ol:
                                                chosen = o['value']
                                                break
                            if not chosen and opts:
                                    valid = [o['value'] for o in opts if o['value']]
                                    if valid:
                                        chosen = valid[0]
                            if chosen:
                                matched[s_name] = chosen
                        else:
                            if 'quantity' in s_name:
                                is_relevant = True
                                if 'ruquantity' in s_name and (not any((r in reg_clean for r in ['ru', 'россия', 'russia']))):
                                    is_relevant = False
                                else:
                                    if 'trquantity' in s_name and (not any((r in reg_clean for r in ['tr', 'турция', 'turkey']))):
                                        is_relevant = False
                                    else:
                                        if 'euquantity' in s_name and (not any((r in reg_clean for r in ['eu', 'европа', 'europe']))):
                                            is_relevant = False
                                        else:
                                            if 'naquantity' in s_name and (not any((r in reg_clean for r in ['na', 'сша', 'usa']))):
                                                is_relevant = False
                                            else:
                                                if 'uaquantity' in s_name and (not any((r in reg_clean for r in ['ua', 'украина', 'ukraine']))):
                                                        is_relevant = False
                                if is_relevant:
                                    var_num = re.search('\\d+', var_clean)
                                    target_num = var_num.group(0) if var_num else None
                                    chosen = None
                                    if target_num:
                                        for o in opts:
                                            if o['value']:
                                                if target_num in o['label'] or target_num in o['value']:
                                                    chosen = o['value']
                                                    break
                                    if not chosen:
                                        for o in opts:
                                            if 'другое' in o['label'].lower() or 'other' in o['label'].lower():
                                                chosen = o['value']
                                                break
                                    if chosen:
                                        matched[s_name] = chosen
    return matched
async def smart_resolve_funpay_lot(game_name: str, item_type: str='gift', region: Optional[str]=None, variation: Optional[str]=None, delivery_method: Optional[str]=None, golden_key: Optional[str]=None, platform: Optional[str]=None) -> Dict[str, Any]:
    games = await get_funpay_all_games()
    raw_gn = (game_name or '').strip()
    clean_gn = raw_gn.split(':')[0].split('(')[0].split('[')[0].strip().lower()
    it_lower = (item_type or 'gift').lower().strip()
    is_key = it_lower in ['key', 'gamekeys', 'keys'] or 'ключ' in it_lower
    is_gift = it_lower in ('gift', 'steam_gifts', 'gifts') or 'гифт' in it_lower or 'подар' in it_lower
    is_topup = it_lower in ['topup', 'steam_topup', 'currency', 'balance'] or any((w in (game_name + ' ' + (variation or '')).lower() for w in [' rp', ' vp', 'points', 'валют', 'донат', 'coins', 'кристалл', 'пополнение', 'баланс']))
    from app.services.cloner.category_classifier import is_telegram_premium_product, is_telegram_product, is_telegram_stars_product
    full_str = f"{game_name} {variation or ''}".strip()
    is_tg_stars = is_telegram_stars_product(full_str, it_lower)
    is_tg_premium = is_telegram_premium_product(full_str, it_lower)
    is_telegram = is_tg_stars or is_tg_premium or is_telegram_product(full_str, it_lower)
    matched_game = None
    if clean_gn:
        for g in games:
            gt = g['title'].lower()
            if clean_gn == gt:
                matched_game = g
                break
        if not matched_game:
            for g in games:
                gt = g['title'].lower()
                if 'mobile' in gt and 'mobile' not in clean_gn:
                        continue
                if (clean_gn in gt or gt in clean_gn) and len(clean_gn) >= 3:
                        matched_game = g
                        break
    matched_section = None
    if matched_game:
        sections = matched_game.get('sections', [])
        if is_key:
            for sec in sections:
                st = sec['title'].lower()
                if any((k in st for k in ['ключ', 'key', 'активаци'])):
                    matched_section = sec
                    break
        else:
            if is_gift:
                for sec in sections:
                    st = sec['title'].lower()
                    if any((k in st for k in ['gifts', 'подар', 'игры', 'гифт'])):
                        matched_section = sec
                        break
            else:
                if is_topup:
                    for sec in sections:
                        st = sec['title'].lower()
                        if any((k in st for k in ['пополнение', 'баланс', 'донат', 'валюта', 'points', 'rp', 'vp', 'coins'])):
                            matched_section = sec
                            break
                else:
                    for sec in sections:
                        st = sec['title'].lower()
                        if any((k in st for k in ['аккаунт', 'прочее'])):
                            matched_section = sec
                            break
    if not matched_section:
        plt = (platform or '').lower()
        if is_telegram:
            if is_tg_premium:
                matched_game = {'title': 'Telegram', 'sections': [{'node_id': '1391', 'title': 'Premium', 'url': 'https://funpay.com/lots/1391/'}]}
                matched_section = matched_game['sections'][0]
            else:
                matched_game = {'title': 'Telegram', 'sections': [{'node_id': '2418', 'title': 'Звёзды', 'url': 'https://funpay.com/lots/2418/'}]}
                matched_section = matched_game['sections'][0]
        else:
            if is_key:
                if 'epic' in plt or 'epic' in clean_gn:
                    matched_game = {'title': 'Epic Games', 'sections': [{'node_id': '1905', 'title': 'Ключи', 'url': 'https://funpay.com/lots/1905/'}]}
                else:
                    if 'origin' in plt or 'ea app' in plt or plt == 'ea' or plt.startswith('ea ') or ('ea app' in clean_gn):
                        matched_game = {'title': 'EA app', 'sections': [{'node_id': '1029', 'title': 'Ключи', 'url': 'https://funpay.com/lots/1029/'}]}
                    else:
                        if 'xbox' in plt or 'xbox' in clean_gn:
                            matched_game = {'title': 'Xbox', 'sections': [{'node_id': '941', 'title': 'Ключи', 'url': 'https://funpay.com/lots/941/'}]}
                        else:
                            if 'playstation' in plt or 'ps' in plt or 'psn' in clean_gn:
                                matched_game = {'title': 'PlayStation', 'sections': [{'node_id': '937', 'title': 'Ключи', 'url': 'https://funpay.com/lots/937/'}]}
                            else:
                                if 'battle.net' in plt or 'bnet' in plt or 'blizzard' in clean_gn:
                                    matched_game = {'title': 'Battle.net', 'sections': [{'node_id': '1065', 'title': 'Ключи', 'url': 'https://funpay.com/lots/1065/'}]}
                                else:
                                    if 'gog' in plt or 'gog' in clean_gn:
                                        matched_game = {'title': 'GOG', 'sections': [{'node_id': '1637', 'title': 'Ключи', 'url': 'https://funpay.com/lots/1637/'}]}
                                    else:
                                        matched_game = {'title': 'Steam', 'sections': [{'node_id': '1008', 'title': 'Ключи', 'url': 'https://funpay.com/lots/1008/'}]}
                matched_section = matched_game['sections'][0]
            else:
                if is_gift:
                    matched_game = {'title': 'Steam', 'sections': [{'node_id': '211', 'title': 'Подарки (Gifts)', 'url': 'https://funpay.com/lots/211/'}]}
                    matched_section = matched_game['sections'][0]
                else:
                    if is_topup:
                        matched_game = {'title': 'Steam', 'sections': [{'node_id': '1086', 'title': 'Пополнение', 'url': 'https://funpay.com/lots/1086/'}]}
                        matched_section = matched_game['sections'][0]
                    else:
                        matched_game = {'title': 'Прочие игры', 'sections': [{'node_id': FunPayNodes.STEAM_GIFTS_AND_CARDS_STR, 'title': 'Ключи', 'url': f'https://funpay.com/lots/{FunPayNodes.STEAM_GIFTS_AND_CARDS_STR}/'}]}
                        matched_section = matched_game['sections'][0]
    assert matched_game is not None
    sections = matched_game.get('sections', [])
    chosen_node_id = str(matched_section['node_id'])
    if (is_key or is_gift) and chosen_node_id == FunPayNodes.STEAM_ACCOUNTS_STR:
            chosen_node_id = FunPayNodes.STEAM_KEYS_STR if is_key else FunPayNodes.OTHER_GAMES_STR
            matched_section = {'node_id': chosen_node_id, 'title': 'Ключи' if is_key else 'Подарки (Gifts)', 'url': f'https://funpay.com/lots/{chosen_node_id}/'}
    schema = await get_funpay_node_schema(chosen_node_id, golden_key=golden_key)
    auto_fields = auto_match_funpay_fields(schema=schema, region=region, variation=variation, delivery_method=delivery_method, game_name=raw_gn, item_type=it_lower)
    return {'game_title': matched_game['title'], 'node_id': str(chosen_node_id), 'section_title': matched_section['title'] if matched_section else '', 'pills': sections, 'schema': schema, 'auto_fields': auto_fields, 'url': matched_section.get('url', f'https://funpay.com/lots/{chosen_node_id}/') if matched_section else ''}