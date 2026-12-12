# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/marketplace_status.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

global _cache_lang
global _cache_at
global _cache
import asyncio
import time
from collections import deque
from datetime import datetime, timezone
from typing import Any, Deque, Dict, List, Optional, Tuple
import httpx
from app.core.i18n import effective_lang, tr, tr_key
CACHE_S = 60
TIMEOUT_S = 8.0
SLOW_MS = 2500
HISTORY = 30
TARGETS: List[Tuple[str, str, List[Tuple[str, str]]]] = [('funpay', 'FunPay', [(tr_key('Сайт'), 'https://funpay.com/')]), ('ggsel', 'GGSel', [(tr_key('Сайт'), 'https://ggsel.net/'), (tr_key('API продавца'), 'https://seller.ggsel.com/api_sellers/')]), ('plati', 'Plati', [(tr_key('Сайт'), 'https://plati.market/'), ('API', 'https://api.digiseller.ru/api/')])]
_cache: Optional[Dict[str, Any]] = None
_cache_at: Optional[float] = None
_cache_lang = ''
_lock = asyncio.Lock()
_history: Dict[str, Deque[Dict[str, Any]]] = {}
async def _probe(client: httpx.AsyncClient, label: str, url: str) -> Dict[str, Any]:
    # irreducible cflow, using cdg fallback
    # ***<module>._probe: Failure: Compilation Error
    started = time.monotonic()
        r = await client.get(url)
        ms = round((time.monotonic() - started) * 1000)
        up = r.status_code < 500
        return {'label': label, 'url': url, 'http': r.status_code, 'ms': ms, 'ok': up, 'error': None}
            except httpx.TimeoutException:
                return {'label': label, 'url': url, 'http': None, 'ms': None, 'ok': False, 'error': tr('не ответил за 8 с')}
                except httpx.HTTPError as e:
                        return {'label': label, 'url': url, 'http': None, 'ms': None, 'ok': False, 'error': type(e).__name__}
def _state(checks: List[Dict[str, Any]]) -> str:
    # ***<module>._state: Failure: Different control flow
    if not any((c['ok'] for c in checks)):
        return 'down'
    else:
        if all((c['ok'] for c in checks)) and any(((c['ms'] or 0) > SLOW_MS for c in checks)):
            return 'slow'
        else:
            return 'ok'
async def check(force: bool=False) -> Dict[str, Any]:
    # irreducible cflow, using cdg fallback
    global _cache_lang
    global _cache_at
    global _cache
    # ***<module>.check: Failure: Different control flow
    async with _lock:
        if _cache is not None and (not force) and (_cache_lang == effective_lang()) and (_cache_at is not None) and (time.monotonic() - _cache_at < CACHE_S):
            return _cache
            now = datetime.now(timezone.utc).isoformat()
            async with httpx.AsyncClient(timeout=TIMEOUT_S, follow_redirects=True, headers={'User-Agent': 'Mozilla/5.0 (Sellerist status)'}) as client:
                results = await asyncio.gather(*[asyncio.gather(*[_probe(client, tr(lbl), url) for lbl, url in eps]) for _, _, eps in TARGETS])
            tiles = []
            for (mp, title, _), checks in zip(TARGETS, results, strict=True):
                state = _state(list(checks))
                hist = _history.setdefault(mp, deque(maxlen=HISTORY))
                hist.append({'at': now, 'state': state})
                tiles.append({'marketplace': mp, 'title': title, 'state': state, 'checks': list(checks), 'history': list(hist)})
            _cache = {'checked_at': now, 'tiles': tiles}
            _cache_at = time.monotonic()
            _cache_lang = effective_lang()
            return _cache