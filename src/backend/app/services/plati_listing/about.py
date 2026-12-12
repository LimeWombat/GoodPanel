# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/plati_listing/about.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import asyncio
import html
import json
import logging
import re
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple
import httpx
from app.core.config import settings
from app.services.funpay_listing.texts import ascii_en
from app.services.plati_listing.texts import pick
logger = logging.getLogger(__name__)
APPDETAILS = 'https://store.steampowered.com/api/appdetails'
CACHE_TTL_S = 2592000
FETCH_PAUSE_S = 0.4
SHORT_MAX = 320
GENRES_MAX = 3
_TAG = re.compile('<[^>]+>')
_URL = re.compile('(?i)\\b(?:https?://|www\\.)\\S+')
_BAD = re.compile('(?i)24/7|моментальн|100\\s*%|украин|\\b\\S+\\.(?:com|ru|net|gg|io)\\b')
_SENTENCE = re.compile('(?<=[.!?…])\\s+')
_HEAD = (('ℹ️ Об игре:', 'About the game:'), ('ℹ️ Коротко об игре:', 'In short:'), ('ℹ️ Что за игра:', 'The game:'))
def cache_dir() -> Path:
    return Path(settings.DATA_DIR) / 'steam_about'
_ANCHOR = re.compile('(?is)<a\\b.*?</a>')
_LINK_MARK = '\x00'
def clean(text: str, mark_links: bool=False) -> str:
    mark = f' {_LINK_MARK} ' if mark_links else ' '
    t = _ANCHOR.sub(mark, text or '')
    t = html.unescape(_TAG.sub(' ', t))
    t = _URL.sub(mark, t)
    return re.sub('\\s+', ' ', t).strip()
def safe_sentences(text: str, limit: int=SHORT_MAX) -> str:
    out = []
    sentences = [x for x in _SENTENCE.split(clean(text, mark_links=True)) if x and _LINK_MARK not in x]
    for sentence in sentences:
        if _BAD.search(sentence):
            continue
        else:
            if len(' '.join(out + [sentence])) > limit:
                break
            else:
                out.append(sentence)
    if not out:
        first = next((x for x in sentences if not _BAD.search(x)), '')
        if first:
            out = [first[:limit - 1].rsplit(' ', 1)[0].rstrip(',;:—- ') + '…']
    return ' '.join(out)
def _details(appid: str, lang: str) -> Optional[Dict[str, Any]]:
    # ***<module>._details: Failure: Compilation Error
    try:
        res = httpx.get(APPDETAILS, params={'appids': appid, 'l': lang}, timeout=10.0)
        body = res.json() if res.status_code == 200 else None
    except (httpx.HTTPError, ValueError) as e:
        logger.debug(f'[PlatiAbout] appdetails {appid} {lang}: {e}')
        return None
    item = (body or {}).get(str(appid)) or {}
    data = item.get('data') if item.get('success') else None
    if not isinstance(data, dict):
        return
    else:
        return {'name': data.get('name') or '', 'short': data.get('short_description') or '', 'genres': [g.get('description') for g in data.get('genres') or []], 'developers': [d for d in (data.get('release_date') or {}).get('date') or '').strip()}
def load_about(appid: Optional[str], fetch: Callable[[str, str], Optional[Dict[str, Any]]]=_details) -> Optional[Dict]:
    # irreducible cflow, using cdg fallback
    # ***<module>.load_about: Failure: Compilation Error
    if not appid or not str(appid).isdigit():
        return None
    else:
        path = cache_dir() / f'{appid}.json'
    cached = json.loads(path.read_text(encoding='utf-8'))
    if time.time() - float(cached.get('at') or 0) < CACHE_TTL_S:
        return cached.get('about')
                    ru = fetch(str(appid), 'russian')
                    en = fetch(str(appid), 'english')
                    about = {'ru': ru, 'en': en} if ru or en else None
                    try:
                        path.parent.mkdir(parents=True, exist_ok=True)
                        path.write_text(json.dumps({'at': time.time(), 'about': about}, ensure_ascii=False), encoding='utf-8')
                    except OSError as e:
                        logger.debug(f'[PlatiAbout] cache {path}: {e}')
                    return about
            except (OSError, ValueError):
                    pass
                    pass
def _block(head: str, short: str, d: Dict, labels: Sequence[str], plain: bool) -> List[str]:
    # ***<module>._block: Failure: Different control flow
    fix = ascii_en if plain else lambda x: x
    values = (', '.join((fix(clean(g)) for g in (d.get('genres') or [])[:GENRES_MAX])), ', '.join((fix(clean(x)) for x in (d.get('developers') or [])[:2])), fix(clean(d.get('release') or '')))
    facts = [f'{label}: {v}' for label, v in zip(labels, values, strict=True) if v.strip(' ,') and (not _BAD.search(v))]
    short = fix(short).strip()
    if short or facts:
        return [head, *([short] if short else []), *facts]
def about_lines(about: Optional[Dict], seed: str) -> Tuple[List[str], List[str]]:
    # ***<module>.about_lines: Failure: Compilation Error
    return ([], []) if not about else (about.get('ru') or {}, about.get('en') or {})
        head_ru, head_en = pick(seed, 'about_head', _HEAD)
        ru_lines = _block(head_ru, safe_sentences(ru.get('short') or ''), ru or en, ('Жанр', 'Разработчик', 'Дата выхода'), False)
        en_lines = _block(head_en, safe_sentences(en.get('short') or ''), en, ('Genre', 'Developer', 'Release date'), True)
        return (ru_lines, en_lines)
async def enrich(specs: Sequence[Any], log: Callable[[str], None]=lambda m: None) -> int:
    from app.services.plati_listing.covers import steam_appid
    from app.services.plati_listing.texts import with_about
    done = 0
    for spec in specs:
        if spec.category == 'mobile':
            continue
        else:
            cached_before = False
            try:
                appid = await asyncio.to_thread(steam_appid, spec)
                cached_before = bool(appid) and (cache_dir() / f'{appid}.json').is_file()
                about = await asyncio.to_thread(load_about, appid)
            except Exception as e:
                logger.warning(f'[PlatiAbout] {spec.key}: {e}')
                appid, about = (None, None)
            ru, en = about_lines(about, spec.key)
            if ru:
                spec.desc_ru = with_about(spec.desc_ru, ru)
                done += 1
            if en:
                spec.desc_en = with_about(spec.desc_en, en)
            spec.meta['steam_appid'] = appid
            if appid and (not cached_before):
                    await asyncio.sleep(FETCH_PAUSE_S)
    log(f'Блок «Об игре» из Steam: {done} из {len(specs)}')
    return done