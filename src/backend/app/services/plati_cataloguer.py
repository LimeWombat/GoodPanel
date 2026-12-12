# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/plati_cataloguer.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import asyncio
import difflib
import json
import logging
import re
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple
from app.core.config import settings
from app.core.i18n import tr
from app.services import plati_catalogue_crawl as _crawl
logger = logging.getLogger(__name__)
CATALOGUE_VERSION = 2
ROOTS = {33177: 'games', 138515: 'gift_cards', 33111: 'services'}
ROOT_DEFAULT_NAMES: Dict[int, Tuple[str, str]] = {int(k): (v[0], v[1]) for k, v in json.loads(Path(__file__).with_name('plati_roots.json').read_text(encoding='utf-8')).items()}
GAMES_ROOT = 33177
PAGE_SIZE = 100
PAUSE_SECONDS = 0.3
PAGE_RETRIES = 3
RETRY_PAUSE_SECONDS = 2.0
ATTRS_TTL_SECONDS = 604800
FUZZY_MIN = 0.92
MIN_ROWS = 500
MAX_DEPTH = 10
MAX_REQUESTS = 2000
KIND_GIFT = 'gift'
KIND_KEY = 'key'
KIND_TOPUP = 'topup'
_TOPUP_BAD = re.compile('аккаунт|account|услуг|service|буст|boost|пропуск|pass\b|bp\b|подписк|subscription|предмет|item|скин|skin|герои|hero|персонаж|команд|design|дизайн|twitch|drops|исследован|cloud|акци|лиг|бойц|оружи|подароч|gift|набор материалов|bundle|апгрейд|upgrade', re.I)
_TOPUP_GOOD = 'игровая валюта|валюта|currency|алмаз|diamond|кристалл|crystal|гем|gem|монет|coin|робукс|robux|v-?bucks|пополнение|top.?up|звезд|star|золот|gold|очки|points|jade|нефрит|гемы|uc\b|bean|боб|кредит|credit|токен|token|донат|donat|баланс|balance|жетон|билет|ticket|энерги|energy|ключи|keys'
_TOPUP_OTHER = ('другое', 'разное', 'other', 'прочее', 'другое количество')
_EDITION_NOISE = {'edition', 'издание', 'digital', 'the'}
def _data_dir() -> Path:
    return Path(settings.DATA_DIR)
def catalogue_file() -> Path:
    return _data_dir() / 'plati_cataloguer.json'
def attrs_file(category_id: int) -> Path:
    return _data_dir() / 'plati_attrs' / f'{int(category_id)}.json'
def norm_game(name: Any) -> str:
    text = str(name or '').lower().replace('™', '').replace('®', '')
    text = re.sub('\\b(standard|deluxe|ultimate|gold|premium|complete|definitive)?\\s*edition\\b', '', text)
    return re.sub('[^0-9a-zа-яё]', '', text)
def _locale(names: Any, locale: str) -> str:
    for item in names or []:
        if isinstance(item, dict) and item.get('locale') == locale:
                return str(item.get('value') or '')
    return ''
def row_from_category(raw: Dict[str, Any], root_id: int, path_ru: Optional[List[str]]=None, path_en: Optional[List[str]]=None) -> Optional[Dict[str, Any]]:
    if raw.get('has_child_categories') or not raw.get('category_id'):
        return None
    else:
        row = {'category_id': int(raw['category_id']), 'name_ru': _locale(raw.get('name'), 'ru-RU'), 'name_en': _locale(raw.get('name'), 'en-US'), 'commission': raw.get('commission_percent'), 'root': root_id}
        if path_ru is not None:
            row['path_ru'] = path_ru
        if path_en is not None:
            row['path_en'] = path_en
        return row
async def crawl_root(client: Any, root_id: int, *, seen_pages: Optional[Set[int]]=None, all_roots: Optional[Set[int]]=None, budget: Optional[List[int]]=None) -> List[Dict[str, Any]]:
    return await _crawl.crawl_root_bfs(sys.modules[__name__], client, root_id, seen_pages=seen_pages, all_roots=all_roots, budget=budget)
async def refresh_catalogue(client: Any) -> int:
    rows = []
    seen_pages = set()
    all_roots = set(ROOTS)
    budget = [0]
    for root_id in ROOTS:
        rows.extend(await crawl_root(client, root_id, seen_pages=seen_pages, all_roots=all_roots, budget=budget))
    if len(rows) < MIN_ROWS:
        raise RuntimeError(f'cataloguer crawl returned only {len(rows)} pages')
    else:
        count = await asyncio.to_thread(store_catalogue, rows)
        logger.info(f'[PlatiCataloguer] {count} pages saved')
        return count
def has_paths(rows: List[Dict[str, Any]]) -> bool:
    return bool(rows) and all((isinstance(r.get('path_ru'), list) and bool(r['path_ru']) for r in rows))
def store_catalogue(rows: List[Dict[str, Any]], fetched_at: Optional[float]=None, version: Optional[int]=None) -> int:
    if version is None:
        effective_version = CATALOGUE_VERSION if has_paths(rows) else 1
    else:
        effective_version = version if version < CATALOGUE_VERSION or has_paths(rows) else 1
    path = catalogue_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix('.tmp')
    payload = {'version': effective_version, 'fetched_at': fetched_at or time.time(), 'rows': rows}
    tmp.write_text(json.dumps(payload, ensure_ascii=False), encoding='utf-8')
    tmp.replace(path)
    _crawl.invalidate_cache()
    return len(rows)
def read_catalogue_meta() -> Tuple[Optional[float], int]:
    return _crawl.read_meta(catalogue_file())
def catalogue_fetched_at() -> Optional[float]:
    return read_catalogue_meta()[0]
def load_catalogue() -> List[Dict[str, Any]]:
    return list(_crawl.read_catalogue(catalogue_file())[0])
class GameIndex:
    def __init__(self, rows: List[Dict[str, Any]], root: int=GAMES_ROOT) -> None:
        self.by_norm = {}
        for row in rows:
            if row.get('root') != root:
                continue
            else:
                path = row.get('path_ru') or row.get('path_en')
                if isinstance(path, list) and len(path) > 1:
                        continue
                for key in {norm_game(row.get('name_ru')), norm_game(row.get('name_en'))}:
                    if not key:
                        continue
                    else:
                        ids = self.by_norm.setdefault(key, [])
                        if row['category_id'] not in ids:
                            ids.append(row['category_id'])
    def resolve(self, name: str) -> Tuple[Optional[int], str]:
        key = norm_game(name)
        if not key:
            return (None, 'empty name')
        else:
            exact = self.by_norm.get(key)
            if exact:
                if len(exact) == 1:
                    return (exact[0], 'exact')
                else:
                    return (None, f'ambiguous: {len(exact)} pages with this name')
            else:
                close = difflib.get_close_matches(key, list(self.by_norm), n=2, cutoff=FUZZY_MIN)
                if not close:
                    return (None, 'not on Plati')
                else:
                    ids = self.by_norm[close[0]]
                    if len(ids) != 1:
                        return (None, 'ambiguous fuzzy match')
                    else:
                        if len(close) > 1:
                            first = difflib.SequenceMatcher(None, key, close[0]).ratio()
                            second = difflib.SequenceMatcher(None, key, close[1]).ratio()
                            if first - second < 0.03:
                                return (None, 'ambiguous fuzzy match')
                        return (ids[0], 'fuzzy')
_EDITION_WORDS = 'edition|bundle|collection|collector\'?s|pack|upgrade|anthology|remastered|definitive|deluxe|ultimate|premium|gold|complete|year \\d+|season pass|dlc|expansion'
_EDITION_TAIL = re.compile(f'\\s*(?:[-–—:]\\s*|\\()(?P<ed>[^-–—:()]*(?:{_EDITION_WORDS})[^-–—:()]*)\\)?\\s*$', re.I)
_EDITION_SUFFIX = re.compile(f'\\s+(?P<ed>(?:[\\w\']+\\s+){{0,1}}(?:{_EDITION_WORDS}))\\s*$', re.I)
def split_edition(name: str) -> Tuple[str, str]:
    text = str(name or '').strip()
    for pattern in (_EDITION_TAIL, _EDITION_SUFFIX):
        match = pattern.search(text)
        if match and match.start() > 0:
                return (text[:match.start()].strip(), match.group('ed').strip())
    return (text, '')
def resolve_with_edition(index: 'GameIndex', name: str) -> Tuple[Optional[int], str, str]:
    cid, reason = index.resolve(name)
    if cid:
        return (cid, reason, '')
    else:
        base, edition = split_edition(name)
        if edition and base:
            cid, reason = index.resolve(base)
            if cid:
                return (cid, f'{reason} (without edition)', edition)
        return (None, reason, '')
async def game_attributes(client: Any, category_id: int) -> Optional[List[Dict[str, Any]]]:
    # irreducible cflow, using cdg fallback
    # ***<module>.game_attributes: Failure: Compilation Error
    path = attrs_file(category_id)
        if time.time() - path.stat().st_mtime < ATTRS_TTL_SECONDS:
            cached = json.loads(path.read_text(encoding='utf-8'))
            if isinstance(cached, list):
                return cached
                                attrs = await client.cataloguer_attributes(category_id)
                                if not isinstance(attrs, list):
                                    return
                                else:
                                    path.parent.mkdir(parents=True, exist_ok=True)
                                    path.write_text(json.dumps(attrs, ensure_ascii=False), encoding='utf-8')
                                    return attrs
                    except (OSError, ValueError):
                            pass
def _ed_norm(text: str) -> str:
    words = re.findall('[0-9a-zа-яё]+', (text or '').lower())
    return ' '.join((w for w in words if w not in _EDITION_NOISE))
def _value_names(value: Dict[str, Any]) -> List[str]:
    return [n.lower() for n in [_locale(value.get('name'), 'ru-RU'), _locale(value.get('name'), 'en-US')] if n]
def _find_value(values: List[Dict[str, Any]], predicate: Any) -> Optional[Dict[str, Any]]:
    for value in values:
        if any((predicate(n) for n in _value_names(value))):
            return value
    return
def pick_topup_content(values: List[Dict[str, Any]], hints: str='') -> Optional[Dict[str, Any]]:
    # ***<module>.pick_topup_content: Failure: Different control flow
    prefixes = {w[:5] for w in re.findall('[a-zа-яё]{3,}', (hints or '').lower())}
    best, best_score = (None, 0)
    for value in values:
        names = _value_names(value)
        if names and any((_TOPUP_BAD.search(n) for n in names)):
            continue
        else:
            score = 0
            for n in names:
                if re.search(_TOPUP_GOOD, n):
                    score = max(score, 1)
                if prefixes & {w[:5] for w in re.findall('[a-zа-яё]{3,}', n)}:
                    score = max(score, 2)
            if score > best_score:
                best, best_score = (value, score)
    if best:
        return best
    else:
        for value in values:
            if any((n in _TOPUP_OTHER for n in _value_names(value))):
                return value
def pick_attributes(attrs: List[Dict[str, Any]], kind: str, platform: str='Steam', edition: str='', hints: str='', is_dlc: bool=False) -> Tuple[Optional[List[Dict[str, int]]], str]:
    # ***<module>.pick_attributes: Failure detected at line number 215 and instruction offset 304: Different bytecode
    want_edition = 'dlc' if is_dlc else _ed_norm(edition)
    special = kind != KIND_TOPUP and want_edition not in ('', 'standard')
    edition_found = False
    chosen = []
    for attr in attrs:
        values = attr.get('values') or []
        name = (_locale(attr.get('name'), 'ru-RU') or _locale(attr.get('name'), 'en-US')).lower()
        required = bool(attr.get('is_necessary'))
        value = None
        if ('тип контента' in name or 'content type' in name) and kind == KIND_TOPUP:
            value = pick_topup_content(values, hints)
        else:
            if 'тип контента' in name or 'content type' in name:
                words = ('гифт', 'gift') if kind == KIND_GIFT else ('ключ', 'key', 'код')
                candidates = [v for v in values if any((w in n for n in _value_names(v) for w in words))]
                steam = [v for v in candidates if any(('steam' in n for n in _value_names(v)))]
                value = steam or candidates or [None][0]
            else:
                if kind == KIND_TOPUP:
                    value = None
                else:
                    if 'платформа' in name or 'platform' in name:
                        value = _find_value(values, lambda n: n == platform.lower())
                    else:
                        if 'издание' in name or 'edition' in name:
                            if special:
                                value = _find_value(values, lambda n: _ed_norm(n) == want_edition)
                                if value is None:
                                    return (None, tr('на странице нет издания «{value}»', value='DLC' if is_dlc else edition))
                                else:
                                    edition_found = True
                            else:
                                value = _find_value(values, lambda n: n in ['standard', 'стандартное', 'стандарт', 'игра'])
        if value is None:
            if required:
                return (None, f'required attribute «{name}» has no matching value')
            else:
                continue
        else:
            chosen.append({'attribute_id': int(attr['attribute_id']), 'attribute_value_id': int(value['attribute_value_id'])})
    if special and (not edition_found):
        return (None, tr('у страницы нет поля «Издание» для «{value}»', value='DLC' if is_dlc else edition))
    else:
        if not chosen:
            return (None, 'no attributes matched')
        else:
            return (chosen, '')