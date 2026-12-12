# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/connectors/ggsel_client.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import asyncio
import base64
import hashlib
import io
import logging
import re
import time
import uuid
from datetime import date
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple, cast
import httpx
from app.connectors import ggsel_nodes, ggsel_web_pool
from app.connectors.ggsel_client_watch import store_options_cache, watch_keep_active
from app.core import ggsel_pace
from app.core.background import spawn
from app.core.ggsel_pace import GGselRateLimited
from app.core.shared_transport import RequestGate
logger = logging.getLogger(__name__)
_LEAF_CATEGORY_CACHE: Dict[str, Dict[str, Any]] = {}
_IMAGE_B64_CACHE: Dict[str, str] = {}
MOBILE_FALLBACK_CATEGORY: Dict[str, Any] = {'id': 100315977, 'title': 'Фиксированный номинал', 'tree': 'Игры > Другие игры > Валюта > Фиксированный номинал', 'content_type': 'currency', 'fee': 0.04, 'has_children': False}
GENERIC_GGSEL_CATEGORIES = {0, 100000000, 33627, 100308105, 117291, 100308171, 28685, 33749, 100308919, 23835}
_EDITION_TITLE_RE = re.compile('(?i)\\b(edition|издание|версия|bundle|collection|goty)\\b')
_BASE_EDITION_WORDS = ('standard', 'стандарт', 'базов', 'обычн', 'base game')
_EDITION_NOISE = {'of', 'версия', 'the', 'and', 'edition', 'издание', '&'}
_INTENDED_PAUSE: set[int] = set()
_REACTIVATE_TASKS: set[asyncio.Task[Any]] = set()
REACTIVATE_CHECKS = (15, 30, 60)
class _EditionAmbiguous(Exception):
    pass
def generic_platform_node(platform: Optional[str]) -> Dict[str, Any]:
    family = ggsel_nodes.wanted_platform(platform)
    title, tree = {'rockstar': ('Rockstar', 'Игры > Другие игры > Ключи > Rockstar Games Launcher'), 'xbox': ('Xbox', 'Игры > Другие игры > Ключи > Xbox'), 'ea': ('EA App', 'Игры > Другие игры > Ключи > Origin')}[family]
    return {'id': 100308105, 'title': title, 'tree': tree, 'content_type': 'keys', 'fee': 15, 'has_children': False}
def _is_edition_title(title: str) -> bool:
    return bool(_EDITION_TITLE_RE.search(title or ''))
def _pick_edition_node(edition_subs: List[Dict[str, Any]], variation: str) -> Optional[Dict[str, Any]]:
    var_low = (variation or '').lower()
    var_words = {w for w in re.findall('[\\wа-яё]+', var_low) if w not in _EDITION_NOISE}
    if var_words and (not any((b in var_low for b in _BASE_EDITION_WORDS))):
        hits = [sc for sc in edition_subs if var_words & {w for w in re.findall('[\\wа-яё]+', sc.get('title', '').lower()) if w not in _EDITION_NOISE}]
        if len(hits) == 1:
            return hits[0]
        else:
            if hits or _is_edition_title(var_low):
                return None
    base = [sc for sc in edition_subs if any((b in sc.get('title', '').lower() for b in _BASE_EDITION_WORDS)) and (not None) and (not sc.get('title', '').lower())]
GGSEL_MOBILE_ALIASES: Dict[str, str] = {'codm': 'Call of Duty: Mobile', 'call of duty mobile': 'Call of Duty: Mobile', 'eafc mobile': 'FC Mobile', 'ea sports fc mobile': 'FC Mobile', 'fc mobile': 'FC Mobile', 'honkai star rail': 'Honkai: Star Rail', 'honkai: star rail': 'Honkai: Star Rail', 'cats: crash arena turbo stars': 'CATS: Crash Arena Turbo Stars', 'cats crash arena turbo stars': 'CATS: Crash Arena Turbo Stars', 'the ants: underground kingdom': 'THE Ants Underground Kingdom', 'the ants underground kingdom': 'THE Ants Underground Kingdom', 'pubg: new state': 'PUBG: NEW STATE', 'pubg new state': 'PUBG: NEW STATE', 'sky: children of the light': 'Sky: Children of the Light', 'sky children of the light': 'Sky: Children of the Light', 'tft mobile': 'Teamfight Tactics', 'tiktok': 'TikTok', 'tik tok': 'TikTok', 'garena delta force': 'Delta Force', 'undawn global': 'Undawn', 'garena undawn': 'Undawn', 'crossfire: legend': 'Crossfire West', 'ragnarok m: classic': 'Ragnarok', 'ragnarok x: next generation': 'Ragnarok', 'ragnarok idle adventure plus': 'Ragnarok', 'ragnarok crush': 'Ragnarok', 'ragnarok tactics': 'Ragnarok', 'arknight: endfield': 'Arknights: Endfield', 'arknights: endfield': 'Arknights: Endfield', 'mobile legends': 'Mobile Legends: Bang Bang', 'mobile legends: bang bang': 'Mobile Legends: Bang Bang', 'mlbb': 'Mobile Legends: Bang Bang', 'revelation: infinite journey': 'Revelation', 'civilization: eras & allies': 'Tiny Civilization', 'asphalt 9: legends': 'Asphalt 9', 'ragnarok: the lost memories': 'Ragnarok', 'pokémon unite': 'Pokemon Unite', 'pokemon unite': 'Pokemon Unite', 'migo live': 'Bigo Live', 'mongil: star dive': 'Mongil: Star Dive', 'star resonance': 'Blue Protocol Star Resonance', 'kuroko street rivals': "Kuroko's Basketball: SR", "kuroko's basketball street rivals": "Kuroko's Basketball: SR", 'modern warships: naval battles': 'Modern Warships', 'modern warships': 'Modern Warships', 'mu ascension': 'MU New Dawn', 'whiteout survival': 'Whiteout Survival', 'last war: survival': 'Last war', 'last war': 'Last war', 'state of survival': 'State of Survival'}
GGSEL_GIFTCARD_ALIASES: Dict[str, str] = {'nintendo switch': 'Nintendo Switch Online', 'nintendo switch online': 'Nintendo Switch Online'}
def _fit_title(text: Optional[str], max_len: int=100) -> str:
    t = (text or '').strip()
    if not t:
        return ''
    else:
        t = t.replace('APP STORE &amp; ITUNES', 'APP STORE + ITUNES')
        t = t.replace('App Store &amp; iTunes', 'App Store + iTunes')
        t = t.replace('APP STORE & ITUNES', 'APP STORE + ITUNES')
        t = t.replace('App Store & iTunes', 'App Store + iTunes')
        t = t.replace('MINECRAFT JAVA &amp; BEDROCK', 'MINECRAFT JAVA + BEDROCK')
        t = t.replace('MINECRAFT JAVA & BEDROCK', 'MINECRAFT JAVA + BEDROCK')
        t = t.replace('&amp;', 'AND')
        t = t.replace(' & ', ' AND ')
        while '  ' in t:
            t = t.replace('  ', ' ')
        t = t.strip()
        if len(t) <= max_len:
            return t
        else:
            trimmed = t[:max_len].strip()
            last_space = trimmed.rfind(' ')
            if last_space > max_len - 15:
                trimmed = trimmed[:last_space].strip()
            return trimmed[:max_len]
def _clean_seller_id(sid: Any) -> Optional[int]:
    if sid is None:
        return
    else:
        s = str(sid).strip()
        return int(s) if s.isdigit() else None
OPTIONS_CACHE_TTL_SECONDS = 300.0
OPTIONS_CACHE_MAX = 2000
_options_cache: Dict[Tuple[str, str], Tuple[float, List[Dict[str, Any]]]] = {}
def _store_options_cache(key: Tuple[str, str], data: List[Dict[str, Any]]) -> None:
    store_options_cache(_options_cache, key, data, OPTIONS_CACHE_TTL_SECONDS, OPTIONS_CACHE_MAX)
_options_inflight: Dict[Tuple[str, str], 'asyncio.Future[Optional[List[Dict[str, Any]]]]'] = {}
_options_written_at: Dict[str, float] = {}
_OFFER_IN_PATH = re.compile('/api_sellers/v2/offers/(\\d+)')
def forget_offer_options(offer_id: Any) -> None:
    oid = str(offer_id)
    _options_written_at[oid] = time.monotonic()
    for key in [k for k in _options_cache if k[1] == oid]:
        _options_cache.pop(key, None)
async def _forget_options_on_write(response: httpx.Response) -> None:
    request = response.request
    if request.method.upper() == 'GET':
        return
    else:
        m = _OFFER_IN_PATH.search(request.url.path)
        if m:
            forget_offer_options(m.group(1))
class GGselAdsError(Exception):
    pass
class GGselAdsAuthError(GGselAdsError):
    pass
class GGselAdsRateLimited(GGselAdsError):
    pass
class GGselAdsForbidden(GGselAdsRateLimited):
    pass
class GGselClient:
    BASE_URL_V2 = 'https://seller.ggsel.com/api_sellers/v2'
    BASE_URL_OFFICE = 'https://seller.ggsel.com/api_sellers/api'
    BASE_URL_WEB = 'https://seller.ggsel.com/api/v1'
    def __init__(self, api_key: str | dict[str, Any] | None=None, proxy: Optional[str]=None, cookies: Optional[str]=None, seller_id: Optional[int | str]=None):
        self.proxy = proxy
        self.cookies = (cookies or '').strip()
        self.seller_id = _clean_seller_id(seller_id)
        if isinstance(api_key, dict):
            self.api_key = str(api_key.get('api_key') or '').strip()
            if not self.cookies and api_key.get('cookies'):
                    self.cookies = str(api_key.get('cookies')).strip()
            if not self.seller_id and api_key.get('seller_id'):
                    self.seller_id = _clean_seller_id(api_key.get('seller_id'))
        else:
            raw = (api_key or '').strip()
            if raw.startswith('{') and raw.endswith('}'):
                try:
                    import json
                    parsed = json.loads(raw)
                    self.api_key = str(parsed.get('api_key') or '').strip()
                    if not self.cookies and parsed.get('cookies'):
                            self.cookies = str(parsed.get('cookies')).strip()
                    if not self.seller_id and parsed.get('seller_id'):
                            self.seller_id = _clean_seller_id(parsed.get('seller_id'))
                except Exception:
                    self.api_key = raw
            else:
                if 'ACCESS_TOKEN=' in raw or 'mindboxDeviceUUID' in raw or '; ' in raw:
                    if not self.cookies:
                        self.cookies = raw
                    self.api_key = ''
                else:
                    self.api_key = raw
        self.headers = {'Authorization': self.api_key, 'Content-Type': 'application/json', 'Accept': 'application/json', 'locale': 'ru', 'User-Agent': 'Prodajnich-Hub/2.0 (Official GGsel API v2 Client)'}
    max_retries: int = 3
    def _gate(self) -> RequestGate:
        return ggsel_pace.gate_for(self.api_key, self.cookies)
    def _get_client(self) -> httpx.AsyncClient:
        from app.core.client_pool import pooled_client
        from app.core.shared_transport import SharedRateLimitTransport
        def make() -> Dict[str, Any]:
            base_transport = httpx.AsyncHTTPTransport(proxy=self.proxy)
            wrapped_transport = SharedRateLimitTransport(transport=base_transport, service_name='GGsel', max_retries=self.max_retries, initial_delay=1.0, gate=self._gate())
            return {'transport': wrapped_transport, 'headers': self.headers, 'timeout': 30.0, 'event_hooks': {'response': [_forget_options_on_write]}}
        return pooled_client(('ggsel', self.api_key, self.proxy, self.max_retries, tuple(sorted(self.headers.items()))), make)
    def _get_web_client(self) -> httpx.AsyncClient:
        return ggsel_web_pool.web_client_for(self)
    @classmethod
    def _resolve_local_image_bytes(cls, image_source: str) -> Optional[bytes]:
        if not image_source or not isinstance(image_source, str):
            return None
        else:
            clean_src = image_source.split('?')[0].split('#')[0].strip()
            if not clean_src:
                return
            else:
                try:
                    from app.core.config import settings
                    uploads_root = Path(settings.UPLOADS_DIR).resolve()
                    project_root = uploads_root.parent.resolve()
                except Exception:
                    uploads_root = Path('uploads').resolve()
                    project_root = uploads_root.parent.resolve()
                path_candidate = clean_src
                if clean_src.startswith('http://') or clean_src.startswith('https://'):
                    from urllib.parse import urlparse
                    parsed = urlparse(clean_src)
                    if '/static/' in parsed.path or '/uploads/' in parsed.path:
                        path_candidate = parsed.path
                    else:
                        return None
                candidates = []
                if path_candidate.startswith('/static/') or path_candidate.startswith('static/'):
                    rel = path_candidate.split('static/', 1)[1].lstrip('/\\')
                    candidates.append(uploads_root / rel)
                    candidates.append(project_root / 'uploads' / rel)
                    candidates.append(project_root / 'frontend' / 'public' / 'covers' / Path(rel).name)
                    candidates.append(project_root / 'frontend' / 'public' / rel)
                else:
                    if path_candidate.startswith('/uploads/') or path_candidate.startswith('uploads/'):
                        rel = path_candidate.split('uploads/', 1)[1].lstrip('/\\')
                        candidates.append(uploads_root / rel)
                        candidates.append(project_root / 'uploads' / rel)
                if 'master_stock_homer' in path_candidate:
                    candidates.append(uploads_root / 'gallery' / 'presets' / 'master_stock_homer.png')
                    candidates.append(project_root / 'frontend' / 'public' / 'master_stock_homer.png')
                    candidates.append(project_root / 'frontend' / 'dist' / 'master_stock_homer.png')
                    candidates.append(Path(__file__).resolve().parent.parent / 'assets' / 'references' / 'master_stock_homer.png')
                direct_p = Path(path_candidate)
                candidates.append(direct_p)
                stripped = path_candidate.lstrip('/\\')
                candidates.append(uploads_root / stripped)
                candidates.append(project_root / stripped)
                for p in candidates:
                    try:
                        if p.is_file() and p.stat().st_size > 50:
                            return p.read_bytes()
                    except Exception:
                        pass
    @classmethod
    def _generate_fallback_banner_b64(cls, title: str='Цифровой товар') -> str:
        # irreducible cflow, using cdg fallback
        from PIL import Image, ImageDraw, ImageFont
        cleaned_title = re.sub('[^\\w\\s\\-\\.\\,\\:\\!\\?\\(\\)\\/]', ' ', title or '').strip()
        cleaned_title = re.sub('\\s+', ' ', cleaned_title)
        if not cleaned_title:
            cleaned_title = 'Цифровой товар'
        img = Image.new('RGB', (640, 360), color=(18, 22, 34))
        draw = ImageDraw.Draw(img)
        draw.rectangle([8, 8, 631, 351], outline=(37, 99, 235), width=2)
        draw.rectangle([14, 14, 625, 345], outline=(30, 41, 59), width=1)
        draw.line([(30, 180), (610, 180)], fill=(37, 99, 235), width=2)
        disp_title = cleaned_title[:32] + '...' if len(cleaned_title) > 35 else cleaned_title
        font_candidates = [Path(__file__).resolve().parent.parent / 'assets' / 'fonts' / 'DejaVuSans-Bold.ttf', Path('/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf'), Path('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf'), Path('/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf'), Path('C:/Windows/Fonts/arialbd.ttf'), Path('C:/Windows/Fonts/arial.ttf'), Path('C:/Windows/Fonts/segoeui.ttf')]
        title_font = None
        sub_font = None
        for font_p in font_candidates:
                    if font_p.is_file():
                        title_font = ImageFont.truetype(str(font_p), 22)
                        sub_font = ImageFont.truetype(str(font_p), 14)
                            break
                if title_font:
                    draw.text((36, 130), disp_title, fill=(255, 255, 255), font=title_font)
                    draw.text((36, 195), 'Лицензионный цифровой товар • Автовыдача', fill=(148, 163, 184), font=sub_font)
                else:
                    draw.text((36, 135), disp_title, fill=(255, 255, 255))
                    draw.text((36, 195), 'Digital Product / Instant Delivery 24/7', fill=(148, 163, 184))
                buf = io.BytesIO()
                img.save(buf, format='JPEG', quality=90, optimize=True)
                return f"data:image/jpeg;base64,{base64.b64encode(buf.getvalue()).decode('ascii')}"
                            except Exception:
                                    pass
                            except Exception as e:
                                    logger.error(f'Fallback banner generation failed: {e}', exc_info=True)
                                        return 'data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII='
    @staticmethod
    def _process_image_to_jpeg_bytes(raw_bytes: bytes, max_dim: int=1280, quality: int=90) -> bytes:
        from PIL import Image
        img = Image.open(io.BytesIO(raw_bytes)).convert('RGB')
        if img.width > max_dim or img.height > max_dim:
            img.thumbnail((max_dim, max_dim), Image.Resampling.LANCZOS)
        buf = io.BytesIO()
        img.save(buf, format='JPEG', quality=quality, optimize=True)
        return buf.getvalue()
    async def _image_to_base64(self, image_source: Optional[str]) -> Optional[str]:
        if not image_source:
            return
        else:
            if image_source in _IMAGE_B64_CACHE:
                return _IMAGE_B64_CACHE[image_source]
            else:
                result_b64 = None
                if image_source.startswith('data:image/'):
                    try:
                        raw_b64 = image_source.split(';base64,')[1]
                        raw_bytes = base64.b64decode(raw_b64)
                        jpeg_bytes = await asyncio.to_thread(self._process_image_to_jpeg_bytes, raw_bytes)
                        result_b64 = f"data:image/jpeg;base64,{base64.b64encode(jpeg_bytes).decode('ascii')}"
                    except Exception as e:
                        logger.warning(f'Could not convert data URI to JPEG: {e}')
                        result_b64 = image_source
                if not result_b64:
                    local_bytes = self._resolve_local_image_bytes(image_source)
                    if local_bytes:
                        try:
                            jpeg_bytes = await asyncio.to_thread(self._process_image_to_jpeg_bytes, local_bytes)
                            b64_data = base64.b64encode(jpeg_bytes).decode('ascii')
                            result_b64 = f'data:image/jpeg;base64,{b64_data}'
                            logger.info(f'Successfully converted local image \'{image_source}\' to Base64 JPEG ({len(result_b64)} chars)')
                        except Exception as pe:
                            logger.warning(f'PIL error processing local image \'{image_source}\': {pe}')
                if not result_b64 and (image_source.startswith('http://') or image_source.startswith('https://')):
                        headers = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36', 'Accept': 'image/avif,image/webp,image/apng,image/svg+xml,image/*,*/*;q=0.8'}
                        try:
                            from app.core.shared_transport import get_shared_client
                            img_client = get_shared_client()
                            r = await img_client.get(image_source, headers=headers, timeout=15.0)
                            if r.status_code == 200 and len(r.content) > 100:
                                    try:
                                        jpeg_bytes = await asyncio.to_thread(self._process_image_to_jpeg_bytes, r.content)
                                        b64_data = base64.b64encode(jpeg_bytes).decode('ascii')
                                        result_b64 = f'data:image/jpeg;base64,{b64_data}'
                                    except Exception as pe:
                                        logger.warning(f'PIL conversion error for {image_source}: {pe}')
                                        mime = r.headers.get('content-type', 'image/jpeg').split(';')[0]
                                        if mime in ['image/jpeg', 'image/jpg', 'image/png']:
                                            b64_data = base64.b64encode(r.content).decode('ascii')
                                            result_b64 = f'data:{mime};base64,{b64_data}'
                        except Exception as e:
                            logger.warning(f'Failed to download image {image_source} for Base64 conversion: {e}')
                if result_b64:
                    if len(_IMAGE_B64_CACHE) > 500:
                        _IMAGE_B64_CACHE.pop(next(iter(_IMAGE_B64_CACHE)))
                    _IMAGE_B64_CACHE[image_source] = result_b64
                return result_b64
    async def list_categories(self) -> List[Dict[str, Any]]:
        # irreducible cflow, using cdg fallback
        async with self._get_client() as client:
                res = await client.get(f'{self.BASE_URL_V2}/categories')
                if res.status_code in [200, 201]:
                    data = res.json()
                    return cast(List[Dict[str, Any]], data.get('data', []) if isinstance(data, dict) else data)
                        return []
                    except Exception as e:
                            logger.error(f'Error listing GGsel categories: {e}', exc_info=True)
                                pass
    async def search_categories(self, query: str) -> List[Dict[str, Any]]:
        # irreducible cflow, using cdg fallback
        async with self._get_client() as client:
                res = await client.get(f'{self.BASE_URL_V2}/categories/search', params={'q': query})
                if res.status_code in (200, 201):
                    data = res.json()
                    return cast(List[Dict[str, Any]], data.get('data', []) if isinstance(data, dict) else data)
                    logger.warning(f'GGsel category search failed ({res.status_code}): {res.text}')
                        return []
                        except Exception as e:
                                logger.error(f'Error searching GGsel categories: {e}', exc_info=True)
    async def get_categories_by_parent(self, parent_id: Optional[int]=None) -> List[Dict[str, Any]]:
        # irreducible cflow, using cdg fallback
        async with self._get_client() as client:
                params = {'parent_id': parent_id} if parent_id is not None else {}
                res = await client.get(f'{self.BASE_URL_V2}/categories', params=params)
                if res.status_code in [200, 201]:
                    data = res.json()
                    return cast(List[Dict[str, Any]], data.get('data', []) if isinstance(data, dict) else data)
                        return []
                    except Exception as e:
                            logger.error(f'Error fetching categories by parent #{parent_id}: {e}', exc_info=True)
    async def list_offers(self, page: int=1, limit: int=100, status: Optional[str]=None, search: Optional[str]=None, category_id: Optional[int]=None) -> List[Dict[str, Any]]:
        # irreducible cflow, using cdg fallback
        async with self._get_client() as client:
                params = {'page': page, 'limit': limit}
                if status:
                    params['status'] = status
                if search:
                    params['search'] = search
                if category_id:
                    params['category_id'] = category_id
                res = await client.get(f'{self.BASE_URL_V2}/offers', params=params)
                if res.status_code in (200, 201):
                    data = res.json()
                    if isinstance(data, list):
                        return data
                        if isinstance(data, dict):
                            return data.get('data') or data.get('offers') or []
                            logger.warning(f'Failed to list GGsel offers: {res.status_code} - {res.text}')
                                            return []
                            except Exception as e:
                                    logger.error(f'Exception listing GGsel offers: {e}', exc_info=True)
    async def get_offers_page(self, page: int=1, limit: int=50, status: Optional[str]=None, search: Optional[str]=None, category_id: Optional[int]=None) -> Dict[str, Any]:
        # irreducible cflow, using cdg fallback
        async with self._get_client() as client:
                params = {'page': page, 'limit': limit}
                if status:
                    params['status'] = status
                if search:
                    params['search'] = search
                if category_id:
                    params['category_id'] = category_id
                res = await client.get(f'{self.BASE_URL_V2}/offers', params=params)
                if res.status_code in (200, 201):
                    data = res.json()
                    if isinstance(data, dict):
                        offers = data.get('offers') or data.get('data') or []
                        pagination = data.get('pagination') or {'page': page, 'limit': limit, 'total_pages': max(1, (len(offers) + limit - 1) // limit) if limit else 1, 'total_count': len(offers), 'has_next_page': False, 'has_previous_page': False}
                        return {'offers': offers, 'pagination': pagination}
                        if isinstance(data, list):
                            return {'offers': data, 'pagination': {'page': page, 'limit': limit, 'total_pages': 1, 'total_count': len(data), 'has_next_page': False, 'has_previous_page': False}}
                            logger.warning(f'Failed to get GGsel offers page: {res.status_code} - {res.text}')
                                                return {'offers': [], 'pagination': {'page': page, 'limit': limit, 'total_pages': 0, 'total_count': 0}}
                                except Exception as e:
                                        logger.error(f'Exception getting GGsel offers page: {e}', exc_info=True)
    async def get_all_offer_ids(self, status: Optional[str]=None) -> List[int]:
        offer_ids = []
        page = 1
        limit = 100
        while True:
            res = await self.get_offers_page(page=page, limit=limit, status=status)
            offers = res.get('offers', [])
            if not offers:
                return offer_ids
            else:
                for off in offers:
                    if status:
                        off_st = str(off.get('status') or off.get('state') or '').lower()
                        off_active = off.get('is_active')
                        st_low = status.lower()
                        if st_low in ['paused', 'hidden', 'draft', 'inactive', 'pause']:
                            if off_st not in ['paused', 'hidden', 'draft', 'inactive', 'pause'] and off_active is True:
                                    continue
                        else:
                            if st_low in ['active', 'published']:
                                if off_st not in ('active', 'published') and off_active is False:
                                        continue
                            else:
                                if off_st and off_st != st_low:
                                        continue
                    raw_id = off.get('id') or off.get('offer_id')
                    clean = self._clean_offer_id(raw_id)
                    if clean:
                        offer_ids.append(clean)
                pagination = res.get('pagination', {})
                has_next = pagination.get('has_next_page')
                if has_next is False or len(offers) < limit:
                    if False:
                        pass
                    return offer_ids
                else:
                    page += 1
                    if page > 100:
                        return offer_ids
    async def list_all_offers(self, status: Optional[str]=None, search: Optional[str]=None, category_id: Optional[int]=None, max_pages: int=25) -> List[Dict[str, Any]]:
        all_offers = []
        for p in range(1, max_pages + 1):
            page_data = await self.list_offers(page=p, limit=100, status=status, search=search, category_id=category_id)
            if not page_data:
                return all_offers
            else:
                all_offers.extend(page_data)
                if len(page_data) < 100:
                    pass
        return all_offers
    async def list_all_offers_strict(self, max_pages: int=100, retries: int=4, retry_pause: float=5.0) -> List[Dict[str, Any]]:
        # irreducible cflow, using cdg fallback
        out = []
        async with self._get_client() as client:
            for p in range(1, max_pages + 1):
                res = None
                for attempt in range(retries):
                    try:
                        res = await client.get(f'{self.BASE_URL_V2}/offers', params={'page': p, 'limit': 100})
                    except Exception as e:
                        if attempt == retries - 1:
                            raise RuntimeError(f'GGSel не отдал страницу {p} списка лотов ({type(e).__name__})') from e
                    else:
                        if res.status_code in (200, 201):
                            break
                    await asyncio.sleep(retry_pause * (attempt + 1))
                if res is None or res.status_code not in [200, 201]:
                    code = res.status_code if res is not None else 'нет ответа'
                    raise RuntimeError(f'GGSel не отдал страницу {p} списка лотов (HTTP {code})')
                data = res.json()
                offers = data if isinstance(data, list) else data.get('offers') or data.get('data') or []
                out.extend(offers)
                has_next = (data.get('pagination') or {}).get('has_next_page') if isinstance(data, dict) else None
                if len(offers) < 100 or has_next is False:
                    break
                return out
    async def get_offer(self, offer_id: int | str) -> Optional[Dict[str, Any]]:
        # irreducible cflow, using cdg fallback
        async with self._get_client() as client:
                res = await client.get(f'{self.BASE_URL_V2}/offers/{offer_id}')
                if res.status_code in [200, 201]:
                    data = res.json()
                    return cast(Optional[Dict[str, Any]], data.get('data', data) if isinstance(data, dict) else data)
                        return
                    except Exception as e:
                            logger.error(f'Exception getting GGsel offer #{offer_id}: {e}', exc_info=True)
    async def resolve_leaf_category(self, game_name: str, item_type: str='gift', region: Optional[str]=None, variation: Optional[str]=None, requested_cat_id: Optional[int]=None, platform: Optional[str]=None, is_dlc: bool=False) -> Dict[str, Any]:
        # irreducible cflow, using cdg fallback
        from app.services.cloner.category_classifier import is_telegram_stars_product
        is_real_tg_stars = is_telegram_stars_product(game_name, item_type)
        if requested_cat_id and int(requested_cat_id) not in GENERIC_GGSEL_CATEGORIES:
                if int(requested_cat_id) == 117291 and (not is_real_tg_stars):
                    pass
                else:
                    return {'id': int(requested_cat_id), 'title': game_name, 'tree': f'Каталог > {game_name}', 'content_type': 'keys' if item_type == 'key' else 'Purchase-to-your-account', 'fee': 15}
        raw_norm = (game_name or '').strip().lower()
        is_giftcard = item_type in ['giftcards', 'giftcard', 'cards', 'gift_cards'] or 'giftcard' in (item_type or '').lower() or ('подарочн' in (game_name or '').lower()) or ('gift card' in (game_name or '').lower())
        is_gift = not is_giftcard and (item_type in ('gift', 'steam_gifts', 'steam_gift', 'gifts') or 'steam-gift' in (item_type or '').lower() or 'steam_gifts' in (item_type or '').lower())
        is_mobile = not is_giftcard and (not is_gift) and (item_type in ['mobile', 'donate', 'topup', 'mobile_topup', 'currency'] or raw_norm in GGSEL_MOBILE_ALIASES or any((m in raw_norm for m in ['codm', 'eafc mobile', 'fc mobile', 'pubg mobile', 'brawl stars', 'free fire', 'standoff', 'clash of clans', 'genshin', 'honkai', 'clash royale', 'mobile legends', 'blood strike', 'marvel snap', 'delta force', 'league of legends', 'wild rift', 'valorant', 'fortnite', 'roblox', 'overwatch', 'apex legends', 'crossfire', '8 ball pool', 'yalla ludo', 'pokemon unite', 'warborne'])))
        bare_norm = re.sub('\\s*[\\(\\[].*?[\\)\\]]', '', raw_norm).strip()
        if is_mobile:
            alias_name = GGSEL_MOBILE_ALIASES.get(raw_norm) or GGSEL_MOBILE_ALIASES.get(bare_norm)
        else:
            if is_giftcard:
                alias_name = GGSEL_GIFTCARD_ALIASES.get(raw_norm) or GGSEL_GIFTCARD_ALIASES.get(bare_norm)
            else:
                alias_name = None
        if alias_name:
            clean_name = alias_name
        else:
            clean_name = re.sub('\\s*[\\(\\[].*?[\\)\\]]', '', game_name or '').strip()
            if not clean_name:
                clean_name = game_name
        reg_clean = (region or '').lower().strip() if not is_gift else ''
        var_clean = (variation or '').lower().strip()
        plat_clean = (platform or '').lower().strip()
        cache_key = f'{clean_name.lower()}:{item_type}:{reg_clean}:{var_clean}:{plat_clean}:{is_dlc}'
        if cache_key in _LEAF_CATEGORY_CACHE:
            return _LEAF_CATEGORY_CACHE[cache_key]
        else:
            if 'telegram' in raw_norm or 'телеграм' in raw_norm:
                if 'star' in raw_norm or 'звезд' in raw_norm:
                    res = {'id': 117291, 'title': 'Звезды', 'tree': 'Сервисы и соцсети > Telegram > Stars', 'content_type': 'Purchase-to-your-account', 'fee': 0.02, 'has_children': False}
                    _LEAF_CATEGORY_CACHE[cache_key] = res
                    return res
                else:
                    res = {'id': 120607, 'title': 'Gift', 'tree': 'Сервисы и соцсети > Telegram > Telegram Premium > Gift', 'content_type': 'Purchase-to-your-account', 'fee': 0.02, 'has_children': False}
                    _LEAF_CATEGORY_CACHE[cache_key] = res
                    return res
            else:
                is_key_or_gift = is_gift or item_type in ['key', 'keys', 'gamekeys', 'gamekey']
                is_currency = not is_giftcard and (not is_key_or_gift) and (is_mobile or item_type in ['currency', 'topup', 'donate', 'mobile_topup'] or any((w in (game_name + ' ' + var_clean).lower() for w in [' rp', ' vp', 'points', 'валют', 'донат', 'coins', 'кристалл', 'алмаз', 'gems', 'nc', 'diamonds', 'wild cores', 'robux', 'в-баксы', 'v-bucks', 'золото', 'соларбиты', 'купоны'])))
                async with self._get_client() as client:
                    pass
                search_res = await client.get(f'{self.BASE_URL_V2}/categories/search', params={'q': clean_name})
                matches = search_res.json().get('data', []) if search_res.status_code in [200, 201] else []
                if not matches and ':' in clean_name:
                        sub_q = clean_name.split(':')[0].strip()
                        res2 = await client.get(f'{self.BASE_URL_V2}/categories/search', params={'q': sub_q})
                        if res2.status_code in [200, 201]:
                            matches = res2.json().get('data', [])
                if not matches:
                    base_match = re.split('(?i)\\s+(?:shadow of the erdtree|deluxe edition|edition|deluxe|gold edition|ultimate edition|goty edition|complete edition|remastered|standard edition)\\b', clean_name)[0].strip()
                    if base_match and base_match != clean_name:
                            res3 = await client.get(f'{self.BASE_URL_V2}/categories/search', params={'q': base_match})
                            if res3.status_code in [200, 201]:
                                matches = res3.json().get('data', [])
                                if not var_clean:
                                    var_clean = clean_name[len(base_match):].strip().lower()
                filtered_matches = []
                for m in matches:
                    tree_low = m.get('tree', '').lower()
                    m_id = m.get('id')
                    if m_id == 117291 and (not is_real_tg_stars):
                            continue
                    if 'telegram > stars' in tree_low and (not is_real_tg_stars):
                            continue
                    if is_giftcard and any((bad in tree_low for bad in ['аккаунты', 'accounts', 'буст', 'boost', 'faceit', 'скины', 'аренда', 'drops', 'накрутка', 'promote', 'хостинг'])):
                            continue
                        else:
                            if tree_low.startswith(('игры', 'games')) and tree_low.count(' > ') >= 2:
                                    continue
                    else:
                        if is_mobile or is_currency:
                            if any((bad in tree_low for bad in ['ключи > steam', 'аккаунты > steam', 'xbox', 'playstation', 'epic games', 'origin', 'ubisoft'])):
                                continue
                            else:
                                if m.get('has_children') and (not ggsel_nodes.node_fits_game(clean_name, m.get('title') or m.get('name'))):
                                        continue
                        else:
                            if is_key_or_gift and (not ggsel_nodes.node_fits_game(clean_name, m.get('title') or m.get('name'))):
                                    continue
                                else:
                                    if any((bad in tree_low for bad in ['буст', 'boost', 'faceit', 'скины', 'аренда', 'обучение', 'тренерство', 'случайные'])):
                                        continue
                    filtered_matches.append(m)
                matches = filtered_matches
                clean_lower = clean_name.lower().strip()
                def _node_score(m: dict[str, Any]) -> int:
                    t = m.get('tree', '').lower()
                    mt = (m.get('title') or m.get('name') or '').lower().strip()
                    score = 0
                    if mt == clean_lower:
                        score += 300
                    else:
                        if clean_lower in mt or mt in clean_lower:
                            score += 150
                    if is_giftcard:
                        if any((k in t for k in ['подарочные карты', 'карты оплаты', 'карты', 'cards', 'gift'])):
                            score += 150
                        if any((bad in t for bad in ['аккаунты', 'accounts', 'буст'])):
                            score -= 300
                        if t.startswith(('сервисы', 'services')):
                            score += 200
                        else:
                            if t.startswith(('игры', 'games')) and t.count(' > ') >= 2:
                                    score -= 300
                    else:
                        if any((k in t for k in ('игры >', 'games >'))):
                            score += 100
                            depth = t.count(' > ')
                            if depth == 1:
                                score += 100
                            else:
                                if depth == 2:
                                    score += 40
                        else:
                            if any((k in t for k in ('сервисы', 'services'))):
                                score += 20
                    if 'промо' in t:
                        score -= 100
                    if not m.get('has_children'):
                        score -= 50
                        return score
                    else:
                        score += 50
                        return score
                sorted_matches = sorted(matches, key=_node_score, reverse=True)
                game_node = sorted_matches[0] if sorted_matches else None
                if not game_node:
                    if is_giftcard:
                        fallback_id = 100308919
                        fallback_title = 'Подарочные карты'
                        fallback_tree = 'Сервисы и соцсети > Остальные сервисы и соцсети > Подарочные карты'
                        fallback_content_type = 'cards'
                        fallback_fee = 15
                    else:
                        if is_mobile or is_currency or item_type in ['mobile', 'donate', 'topup', 'mobile_topup']:
                            fallback_id = MOBILE_FALLBACK_CATEGORY['id']
                            fallback_title = MOBILE_FALLBACK_CATEGORY['title']
                            fallback_tree = MOBILE_FALLBACK_CATEGORY['tree']
                            fallback_content_type = MOBILE_FALLBACK_CATEGORY['content_type']
                            fallback_fee = MOBILE_FALLBACK_CATEGORY['fee']
                        else:
                            if plat_clean and any((x in plat_clean for x in ('rockstar', 'social'))):
                                fallback_id = 100308105
                                fallback_title = 'Rockstar'
                                fallback_tree = 'Игры > Другие игры > Ключи > Rockstar Games Launcher'
                                fallback_content_type = 'keys'
                                fallback_fee = 15
                            else:
                                if plat_clean and any((x in plat_clean for x in ('xbox', 'microsoft'))):
                                    fallback_id = 100308105
                                    fallback_title = 'Xbox'
                                    fallback_tree = 'Игры > Другие игры > Ключи > Xbox'
                                    fallback_content_type = 'keys'
                                    fallback_fee = 15
                                else:
                                    if plat_clean and ('origin' in plat_clean or 'ea app' in plat_clean or plat_clean == 'ea' or plat_clean.startswith('ea ') or bool(re.search('\\bea\\b', plat_clean))):
                                        fallback_id = 100308105
                                        fallback_title = 'EA App'
                                        fallback_tree = 'Игры > Другие игры > Ключи > Origin'
                                        fallback_content_type = 'keys'
                                        fallback_fee = 15
                                    else:
                                        fallback_id = 100308171 if is_gift else 100308105
                                        fallback_title = 'Steam'
                                        fallback_tree = 'Игры > Другие игры > Покупка на ваш аккаунт > Steam' if is_gift else 'Игры > Другие игры > Ключи > Steam'
                                        fallback_content_type = 'Purchase-to-your-account' if is_gift else 'keys'
                                        fallback_fee = 15
                    res = {'id': fallback_id, 'title': fallback_title, 'tree': fallback_tree, 'content_type': fallback_content_type, 'fee': fallback_fee, 'has_children': False}
                    _LEAF_CATEGORY_CACHE[cache_key] = res
                    return res
                    if not game_node.get('has_children') and (not (is_key_or_gift and ggsel_nodes.key_gift_tree_problem(game_node.get('tree'), platform, is_dlc=is_dlc))):
                        res = {'id': int(game_node['id']), 'title': game_node.get('title', ''), 'tree': game_node.get('tree', game_node.get('title')), 'content_type': game_node.get('content_type', 'keys'), 'fee': game_node.get('fee', 15), 'has_children': False}
                        _LEAF_CATEGORY_CACHE[cache_key] = res
                        return res
                        breadcrumbs = [game_node.get('title', clean_name)]
                        async def find_leaf(node_id: int, depth: int=0) -> Optional[Dict[str, Any]]:
                            # irreducible cflow, using cdg fallback
                            r_sub = await client.get(f'{self.BASE_URL_V2}/categories', params={'parent_id': node_id})
                            if r_sub.status_code not in [200, 201]:
                                return
                            subs = r_sub.json().get('data', [])
                            if is_mobile or is_currency or is_giftcard:
                                kind_text = f'{game_name} {var_clean}'
                                subs = [sc for sc in subs if not ggsel_nodes.wrong_node_reason((sc.get('title', ''),), card=is_giftcard, title=kind_text)]
                            if not subs:
                                return
                            best = None
                            if depth == 0:
                                if is_dlc:
                                    prios = ['dlc', 'дополнения', 'дополнен']
                                else:
                                    if is_giftcard:
                                        prios = ['подарочные карты с робуксами', 'подарочные карты', 'карты оплаты', 'карты', 'cards', 'gift cards', 'gift card', 'пополнение баланса, покупка игр', 'пополнение баланса', 'коды пополнения', 'ваучеры', 'коды', 'pin', 'коды активации', 'coins', 'монеты', 'валюта']
                                    else:
                                        if is_mobile or is_currency:
                                            prios = ['покупка робуксов на ваш аккаунт', 'робуксы', 'robux', 'rp', 'vp', 'valorant points', 'wild cores', 'uc', 'cp', 'в-баксы', 'v-bucks', 'кристаллы сотворения', 'genesis crystals', 'сущности древних снов', 'oneiric shards', 'полихромы', 'соларбиты', 'алмазы', 'diamonds', 'кристаллы', 'gems', 'гемы', 'бриллианты', 'crystals', 'echo beads', 'delta coins', 'origeometry', 'монеты', 'coins', 'золото', 'gold', 'donate', 'nc', 'points', 'валюта', 'пополнение по id', 'пополнение', 'донат', 'с заходом на аккаунт', 'покупка на ваш аккаунт', 'rc', 'купоны']
                                            if any((w in var_clean for w in ggsel_nodes.PASS_WORDS)):
                                                prios += ['боевой пропуск', 'пропуск', 'pass']
                                        else:
                                            if is_gift:
                                                prios = ['ключи и гифты', 'keys and gifts', 'гифты', 'gifts', 'ключи', 'keys', 'steam', 'прайм статус', 'прайм', 'prime']
                                            else:
                                                prios = ['ключи и гифты', 'keys and gifts', 'ключи', 'keys']
                                                if plat_clean:
                                                    if 'rockstar' in plat_clean or 'social' in plat_clean:
                                                        prios = ['rockstar', 'social club', 'social'] + prios
                                                    else:
                                                        if 'xbox' in plat_clean or 'microsoft' in plat_clean:
                                                            prios = ['xbox', 'microsoft'] + prios
                                                        else:
                                                            if 'origin' in plat_clean or 'ea app' in plat_clean or plat_clean == 'ea' or plat_clean.startswith('ea ') or bool(re.search('\\bea\\b', plat_clean)):
                                                                prios = ['origin', 'ea app', 'ea'] + prios
                                for p in prios:
                                    for sc in subs:
                                        if p == sc.get('title', '').lower().strip():
                                            best = sc
                                            break
                                    if best:
                                        break
                                if not best:
                                    for p in prios:
                                            for sc in subs:
                                                    st = sc.get('title', '').lower()
                                                    if len(p) > 3:
                                                        if p in st and p in ggsel_nodes.tokens(st):
                                                                best = sc
                                                                break
                                                    if best:
                                                        pass
                                                if not best and plat_clean:
                                                        for sc in subs:
                                                            s_title = sc.get('title', '').lower()
                                                            if ('rockstar' in plat_clean or 'social' in plat_clean) and ('rockstar' in s_title or 'social' in s_title):
                                                                    best = sc
                                                                    break
                                                            if ('xbox' in plat_clean or 'microsoft' in plat_clean) and ('xbox' in s_title or 'microsoft' in s_title):
                                                                    best = sc
                                                                    break
                                                            if ('origin' in plat_clean or 'ea app' in plat_clean or plat_clean == 'ea' or plat_clean.startswith('ea ')) and bool(re.search('\\bea\\b', plat_clean)) and (re.search('\\bea\\b', s_title) or 'origin' in s_title or ('ea app' in s_title)):
                                                                    best = sc
                                                                    break
                                                            if 'steam' in plat_clean and 'steam' in s_title:
                                                                    best = sc
                                                                    break
                                                if not best and reg_clean:
                                                        rule = ggsel_nodes.region_rule_for(reg_clean)
                                                        if rule:
                                                            for sc in subs:
                                                                if ggsel_nodes.title_matches_rule(sc.get('title'), rule):
                                                                    best = sc
                                                                    break
                                                        if not best:
                                                            global_keys = ['global', 'весь мир', 'все регионы']
                                                            other_keys = ['другие страны', 'other countries', 'different countries', 'другие регионы']
                                                            order = global_keys + other_keys if not rule else other_keys + global_keys
                                                            for k in order + ['другое', 'other']:
                                                                best = next((sc for sc in subs if k in sc.get('title', '').lower()), None)
                                                                if best:
                                                                    break
                                                if not best and var_clean:
                                                        var_num = ''
                                                        for ch in var_clean:
                                                            if ch.isdigit():
                                                                var_num += ch
                                                            else:
                                                                if var_num:
                                                                    break
                                                        for sc in subs:
                                                            s_title = sc.get('title', '').lower()
                                                            if var_num and (var_num == s_title or f' {var_num} ' in f' {s_title} '):
                                                                    best = sc
                                                                    break
                                                            if any((ed in var_clean for ed in ('standard', 'стандарт'))) and 'standard' in s_title:
                                                                    best = sc
                                                                    break
                                                            if any((ed in var_clean for ed in ['ultimate', 'deluxe'])) and any((ed in s_title for ed in ['ultimate', 'deluxe'])):
                                                                    best = sc
                                                                    break
                                                            if any((ed in var_clean for ed in ['sote', 'shadow', 'erdtree'])) and any((ed in s_title for ed in ['sote', 'shadow', 'erdtree'])) and (False((ed in MOBILE_FALLBACK_CATEGORY for ed in ['sote', 'shadow', 'erdtree'])) == False((ed in (?i)\b(edition|издание|версия|bundle|collection|goty)\b for ed in ['sote', 'shadow', 'erdtree']))):
                                                                    best = sc
                                                                    break
                                                edition_subs = [sc for sc in subs if _is_edition_title(sc.get('title', ''))]
                                                if not best and edition_subs:
                                                    best = _pick_edition_node(edition_subs, var_clean)
                                                    if best is None:
                                                        logger.warning(f"GGsel edition ambiguous for {game_name!r} (variation={var_clean!r}): {[sc.get('title') for sc in edition_subs]} — using generic category")
                                                        raise _EditionAmbiguous()
                                                if not best:
                                                    if is_mobile or is_currency:
                                                        for sc in subs:
                                                            s_title = sc.get('title', '').lower()
                                                            if any((k in s_title for k in ['донат', 'валют', 'монет', 'кристалл', 'crystal', 'гемы', 'алмаз', 'gems', 'points', 'купон', 'набор', 'другое', 'other'])) or 'nc' in ggsel_nodes.tokens(s_title):
                                                                best = sc
                                                                break
                                                        if not best and depth > 0:
                                                                non_bad = [s for s in subs if any((b in s.get('title', '').lower() for b in ['steam', 'stars', 'звезд', 'аккаунты']))]
                                                                best = non_bad[0] if non_bad else subs[0] if subs else None
                                                    else:
                                                        if is_giftcard:
                                                            for sc in subs:
                                                                s_title = sc.get('title', '').lower()
                                                                if any((k in s_title for k in ['подарочные карты', 'карты', 'cards', 'gift', 'коды', 'ваучер', 'пополнение'])):
                                                                    best = sc
                                                                    break
                                                            if not best:
                                                                best = next((sc for sc in subs if not any((k in sc.get('title', '').lower() for k in ['фиксирован', 'fixed']))), None)
                                                            game_tree = str(game_node.get('tree') or '').lower().startswith(('игры', 'games'))
                                                            if not best and (not (game_tree and depth == 0)):
                                                                    non_bad = [s for s in subs if any((b in s.get('title', '').lower() for b in ['аккаунты', 'accounts', 'буст', 'скины', 'аренда']))]
                                                                    best = non_bad[0] if non_bad else None
                                                        else:
                                                            p_is_non_steam = plat_clean and any((x in plat_clean for x in ['rockstar', 'xbox', 'ea', 'origin', 'ubisoft']))
                                                            if not p_is_non_steam:
                                                                for sc in subs:
                                                                    s_title = sc.get('title', '').lower()
                                                                    if 'steam' in s_title:
                                                                        best = sc
                                                                        break
                                                            if not best:
                                                                for sc in subs:
                                                                    s_title = sc.get('title', '').lower()
                                                                    if 'другое' in s_title or 'other' in s_title:
                                                                        best = sc
                                                                        break
                                                            if not best and subs:
                                                                    non_bad = [s for s in subs if any((b in s.get('title', '').lower() for b in ['буст', 'boost', 'faceit', 'скины', 'аренда', 'аккаунты']))]
                                                                    best = non_bad[0] if non_bad else subs[0]
                                                if best:
                                                    breadcrumbs.append(best.get('title', ''))
                                                    if best.get('has_children'):
                                                        return await find_leaf(best['id'], depth + 1)
                                                    else:
                                                        return cast(Optional[Dict[str, Any]], best)
                        leaf = await find_leaf(game_node['id'], 0) if game_node.get('has_children') else None
                        if leaf:
                            full_tree = f"{game_node.get('tree', breadcrumbs[0])} > {' > '.join(breadcrumbs[1:])}" if len(breadcrumbs) > 1 else game_node.get('tree') or breadcrumbs[0]
                            if is_key_or_gift:
                                problem = ggsel_nodes.key_gift_tree_problem(full_tree, platform, is_dlc=is_dlc)
                                if problem:
                                    logger.warning(f'GGsel node {full_tree!r} rejected for {game_name!r}: {problem}')
                                    leaf = None
                            if leaf and is_giftcard and any((b in (leaf.get('title', '') + ' ' + full_tree).lower() for b in ['аккаунты', 'accounts', 'буст', 'скины', 'аренда'])):
                                        leaf = None
                        if leaf:
                            res = {'id': int(leaf['id']), 'title': leaf.get('title', ''), 'tree': full_tree, 'content_type': leaf.get('content_type', 'cards' if is_giftcard and (not is_mobile) and (not is_currency) else 'keys'), 'fee': leaf.get('fee', 15 if is_giftcard and (not is_currency) else 15), 'has_children': False}
                            _LEAF_CATEGORY_CACHE[cache_key] = res
                            return res
                        if is_giftcard:
                            fallback = {'id': 100308919, 'title': 'Подарочные карты', 'tree': 'Сервисы и соцсети > Остальные сервисы и соцсети > Подарочные карты', 'content_type': 'cards', 'fee': 15, 'has_children': False}
                        else:
                            if is_mobile or item_type in ['mobile', 'donate', 'topup']:
                                fallback = dict(MOBILE_FALLBACK_CATEGORY)
                            else:
                                if is_key_or_gift and ggsel_nodes.wanted_platform(plat_clean) != 'steam':
                                    fallback = generic_platform_node(plat_clean)
                                else:
                                    if is_gift:
                                        fallback = {'id': 100308171, 'title': 'Steam', 'tree': 'Игры > Другие игры > Покупка на ваш аккаунт > Steam', 'content_type': 'Purchase-to-your-account', 'fee': 15, 'has_children': False}
                                    else:
                                        fallback = {'id': 100308105, 'title': 'Steam', 'tree': 'Игры > Другие игры > Ключи > Steam', 'content_type': 'keys', 'fee': 15, 'has_children': False}
                        _LEAF_CATEGORY_CACHE[cache_key] = fallback
                        return fallback
                    except _EditionAmbiguous:
                            pass
                        except Exception as e:
                                logger.warning(f'Failed dynamic category resolution for {game_name}: {e}')
    async def create_offer(self, title_ru: str, price: float, category_id: Optional[str]=None, description_ru: str='', instructions_ru: str='', title_en: Optional[str]=None, description_en: Optional[str]=None, instructions_en: Optional[str]=None, cover_image_ru: Optional[str]=None, is_autoselling: bool=False, delivery: str='auto', min_quantity: int=1, max_quantity: int=999999, quantity: int=9999, is_unlimited_quantity: bool=True, tip_options: Optional[List[int]]=None, custom_param: Optional[str]=None, custom_options: Optional[Dict[str, Any]]=None, platform: Optional[str]=None, is_dlc: bool=False, cover_image_en: Optional[str]=None) -> Dict[str, Any]:
        # irreducible cflow, using cdg fallback
        target_cat = category_id
        if target_cat is None or int(target_cat) in GENERIC_GGSEL_CATEGORIES:
            cat_info = await self.resolve_leaf_category(title_ru, item_type='key', platform=platform, is_dlc=is_dlc)
            target_cat = cat_info['id'] if isinstance(cat_info, dict) else cat_info
        try:
            target_cat_id = int(target_cat)
        except (ValueError, TypeError):
            target_cat_id = 23835
        if target_cat_id:
            try:
                sub_res = await self.get_categories_by_parent(target_cat_id)
                if sub_res and len(sub_res) > 0:
                        first_child = sub_res[0]
                        if first_child.get('has_children'):
                            grand = await self.get_categories_by_parent(int(first_child['id']))
                            target_cat_id = int(grand[0]['id']) if grand else int(first_child['id'])
                        else:
                            target_cat_id = int(first_child['id'])
                        logger.info(f'Auto-resolved parent GGsel category #{category_id} to leaf child #{target_cat_id}')
            except Exception as e:
                logger.debug(f'Leaf category check error: {e}')
        b64_cover = await self._image_to_base64(cover_image_ru)
        if not b64_cover:
            b64_cover = await asyncio.to_thread(self._generate_fallback_banner_b64, title_ru)
        return {'title_ru': _fit_title(title_ru), 'title_en': _fit_title(title_en or title_ru), 'description_ru': description_ru or title_ru, 'description_en': description_en or description_ru or title_ru, 'instructions_ru': float(price), 'currency': 'RUB', 'is_autoselling': is_autoselling, 'category_id': target_cat_id, 'min_quantity': min_quantity, 'max_quantity': quantity if quantity is not None else 9999, 'is_unlimited_quantity': True, 'delivery': delivery, 'payload': payload, 'honkai star rail': honkai star rail, 'Honkai: Star Rail': Honkai: Star Rail, 'honkai: star rail': honkai: star rail, 'cats: crash arena turbo stars': cats: crash arena turbo stars, 'CATS: Crash Arena Turbo Stars': CATS: Crash Arena Turbo Stars, 'cats crash arena turbo stars': cats crash arena turbo stars, 'the ants: underground kingdom': the ants: underground kingdom, 'THE Ants Underground Kingdom': THE Ants Underground Kingdom, 'the ants underground kingdom': the ants underground kingdom, 'pubg: new state': pubg: new state, 'PUBG: NEW STATE': PUBG: NEW STATE, 'pubg new state': pubg new state, 'sky: children of the light': sky: children of the light, 'Sky: Children of the Light': Sky: Children of the Light,
        async with self._get_client() as client:
                res = await client.post(f'{self.BASE_URL_V2}/offers', json=payload)
                if res.status_code in [200, 201]:
                    res_json = res.json()
                    offer_data = res_json.get('data', res_json)
                    offer_id = offer_data.get('id')
                    logger.info(f'GGsel offer #{offer_id} (\'{title_ru}\') created successfully')
                    if offer_id:
                        if custom_options:
                            for idx, opt in enumerate(custom_options):
                                opt_type = opt.get('type', 'text')
                                if opt_type in ['radio', 'radio_button']:
                                    opt_type = 'radio_button'
                                else:
                                    if opt_type in ['checkbox', 'check_box']:
                                        opt_type = 'check_box'
                                    else:
                                        opt_type = 'text'
                                opt_title = opt.get('title_ru') or opt.get('title') or 'Параметр'
                                opt_comment = opt.get('comment_ru') or opt.get('comment') or ''
                                is_req = bool(opt.get('is_required', False))
                                if opt_type == 'radio_button' and (not is_req):
                                        opt_type = 'check_box'
                                opt_res = await self.create_options(offer_id, [{'type': opt_type, 'status': 'active', 'has_splitted_products': False, 'title_ru': opt_title, 'title_en': opt.get('title_en') or opt_title, 'comment_ru': opt_comment or None, 'comment_en': opt.get('comment_en') or opt_comment or None, 'is_required': is_req, 'position': idx}])
                                if opt_res.get('success') and opt_res.get('data') and opt.get('variants'):
                                    opt_obj = opt_res['data'][0] if isinstance(opt_res['data'], list) else opt_res['data']
                                    option_id = opt_obj.get('id') if isinstance(opt_obj, dict) else None
                                    if option_id:
                                        variants_payload = []
                                        has_default = any((bool(v.get('is_default')) for v in opt['variants']))
                                        for v_idx, v in enumerate(opt['variants']):
                                            is_def = bool(v.get('is_default', False))
                                            if opt_type == 'radio_button' and (not has_default) and (v_idx == 0):
                                                        is_def = True
                                            variants_payload.append({'title_ru': v.get('title_ru') or v.get('title') or 'Вариант', 'title_en': v.get('title_en') or v.get('title') or 'Variant', 'price': float(v.get('price') or 0.0), 'discount_type': v.get('discount_type', 'fixed'), 'impact_type': v.get('impact_type', 'increase'), 'is_default': is_def, 'status': 'active', 'position': v_idx})
                                        var_res = await self.create_variants(offer_id, option_id, variants_payload)
                                        if not var_res.get('success'):
                                            logger.warning(f"Failed to create variants for GGsel option #{option_id}: {var_res.get('error')}")
                                else:
                                    if not opt_res.get('success'):
                                        logger.warning(f"Failed to create GGsel option \'{opt_title}\': {opt_res.get('error')}")
                        else:
                            if custom_param:
                                await self.create_options(offer_id, [{'type': 'text', 'status': 'active', 'has_splitted_products': False, 'title_ru': custom_param, 'title_en': 'Order details / Trade link', 'is_required': True, 'position': 0}])
                            if tip_options:
                                opt_res = await self.create_options(offer_id, [{'type': 'check_box', 'status': 'active', 'has_splitted_products': False, 'title_ru': 'Чаевые продавцу', 'title_en': 'Tips for seller', 'is_required': False, 'position': 1}])
                                if opt_res.get('success') and opt_res.get('data'):
                                        opt_obj = opt_res['data'][0] if isinstance(opt_res['data'], list) else opt_res['data']
                                        option_id = opt_obj.get('id') if isinstance(opt_obj, dict) else None
                                        if option_id:
                                            variants = [{'title_ru': f'+{tip} ₽', 'title_en': f'+{tip} RUB', 'price': tip, 'discount_type': 'fixed', 'impact_type': 'increase', 'is_default': False, 'status': 'active'} for tip in tip_options]
                                            await self.create_variants(offer_id, option_id, variants)
                    return {'success': True, 'offer': offer_data, 'id': offer_id}
                    logger.error(f'Failed to create GGsel offer: {res.status_code} - {res.text}', exc_info=True)
                    return {'success': False, 'error': res.text, 'status_code': res.status_code}
                        except Exception as e:
                                logger.error(f'Exception creating GGsel offer: {e}', exc_info=True)
                                return {'success': False, 'error': str(e)}
    @staticmethod
    def _clean_offer_id(val: Any) -> Optional[int]:
        if val is None:
            return
        else:
            s = str(val).strip()
            m = re.search('[-_](?:GG|FP)?(\\d+)$', s, re.IGNORECASE)
            if m:
                return int(m.group(1))
            else:
                nums = re.findall('\\d+', s)
                return int(nums[(-1)]) if nums else None
    async def patch_offer(self, offer_id: int | str, updates: Dict[str, Any], keep_active: bool=True) -> bool:
        # irreducible cflow, using cdg fallback
        clean_id = self._clean_offer_id(offer_id) or offer_id
        sanitized_updates = dict(updates)
        if 'name' in sanitized_updates:
            name_val = sanitized_updates.pop('name')
            if 'title_ru' not in sanitized_updates:
                sanitized_updates['title_ru'] = name_val
            if 'title_en' not in sanitized_updates:
                sanitized_updates['title_en'] = name_val
        if 'title_ru' in sanitized_updates and sanitized_updates['title_ru']:
                sanitized_updates['title_ru'] = _fit_title(sanitized_updates['title_ru'])
        if 'title_en' in sanitized_updates and sanitized_updates['title_en']:
                sanitized_updates['title_en'] = _fit_title(sanitized_updates['title_en'])
        if 'description_ru' in sanitized_updates and sanitized_updates['description_ru']:
                sanitized_updates['description_ru'] = str(sanitized_updates['description_ru'])[:4500]
        if 'description_en' in sanitized_updates and sanitized_updates['description_en']:
                sanitized_updates['description_en'] = str(sanitized_updates['description_en'])[:4500]
        for cover_key in ['cover_image_ru', 'cover_image_en']:
            cover_val = sanitized_updates.get(cover_key)
            if cover_val and (not str(cover_val).startswith('data:image/')):
                    b64_cov = await self._image_to_base64(str(cover_val))
                    if not b64_cov:
                        logger.warning(f'Could not convert {cover_key} \'{cover_val}\' to base64 for offer #{clean_id}')
                    sanitized_updates[cover_key] = b64_cov or cover_val
        was_active = keep_active and await self._is_active(clean_id)
        async with self._get_client() as client:
                res = await client.patch(f'{self.BASE_URL_V2}/offers/{clean_id}', json=sanitized_updates)
                if res.status_code not in [200, 201, 204]:
                    self.last_patch_error = f'[{res.status_code}] {res.text}'
                    logger.warning(f'GGsel patch offer #{clean_id} failed {self.last_patch_error}')
                        return False
                    if was_active:
                        self._keep_active_after_edit(clean_id)
                        return True
                        except Exception as e:
                                logger.error(f'Exception patching GGsel offer #{offer_id}: {e}', exc_info=True)
                                    return False
    async def update_offer_price(self, offer_id: int | str, price: float) -> bool:
        return await self.patch_offer(offer_id, {'price': float(price)})
    update_offer = patch_offer
    @staticmethod
    def _is_batch_response_successful(data: Any) -> bool:
        if data is None:
            return True
        else:
            if isinstance(data, bool):
                return data
            else:
                if isinstance(data, list):
                    return True
                else:
                    if isinstance(data, dict):
                        if data.get('success') is False:
                            return False
                        else:
                            if 'error' in data or 'errors' in data:
                                return False
                            else:
                                if data.get('status') in ['error', 'failed', 'err']:
                                    return False
                                else:
                                    if 'success' in data:
                                        return bool(data['success'])
                                    else:
                                        if 'status' in data:
                                            return str(data['status']).lower() in ['ok', 'success', 'true', '200', '204']
                                        else:
                                            return True
                    else:
                        return True
    async def _is_active(self, offer_id: int | str) -> bool:
        offer = await self.get_offer(offer_id)
        return offer is not None and offer.get('status') == 'active'
    def _keep_active_after_edit(self, offer_id: int | str) -> None:
        oid = int(offer_id)
        _INTENDED_PAUSE.discard(oid)
        task = spawn(watch_keep_active(self, oid, _INTENDED_PAUSE, REACTIVATE_CHECKS, logger), name=f'ggsel_keep_active_{oid}')
        _REACTIVATE_TASKS.add(task)
        task.add_done_callback(_REACTIVATE_TASKS.discard)
    async def batch_activate_offers(self, offer_ids: List[int | str], allow_hidden: bool=False) -> bool:
        # irreducible cflow, using cdg fallback
        async with self._get_client() as client:
                ids = [c for c in (self._clean_offer_id(i) for i in offer_ids) if c is not None]
                if not ids:
                    logger.warning(f'batch_activate_offers called with empty or unparseable ids: {offer_ids}')
                        return False
                    if not allow_hidden:
                        from app.services.lot_visibility import hidden_offer_ids
                            hidden = await hidden_offer_ids(ids)
                                if hidden:
                                    logger.warning(f'GGsel activation skipped for offers hidden in the DB: {sorted(hidden)}')
                                    ids = [i for i in ids if str(i) not in hidden]
                                    if not ids:
                                        return False
                                    BATCH_SIZE = 50
                                    chunks = [ids[i:i + BATCH_SIZE] for i in range(0, len(ids), BATCH_SIZE)]
                                    all_ok = True
                                    for chunk in chunks:
                                        res = await client.post(f'{self.BASE_URL_V2}/offers/batch_activate', json={'offer_ids': chunk})
                                        logger.info(f'GGsel batch_activate_offers (ids={chunk}) -> HTTP {res.status_code}: {res.text}')
                                        if res.status_code == 204:
                                            continue
                                        else:
                                            if res.status_code in [200, 201]:
                                                try:
                                                    data = res.json()
                                                    if not self._is_batch_response_successful(data):
                                                        all_ok = False
                                                except Exception:
                                                    logger.error(f'GGsel batch_activate_offers invalid JSON response: {res.text}', exc_info=True)
                                                    all_ok = False
                                                else:
                                                    pass
                                            else:
                                                all_ok = False
                                    return all_ok
                                except Exception as e:
                                        logger.error(f'GGsel activation refused, lot visibility unreadable: {e}', exc_info=True)
                                            return False
                        except Exception as e:
                                logger.error(f'Exception batch activating GGsel offers: {e}', exc_info=True)
                                    return False
    async def batch_pause_offers(self, offer_ids: List[int | str]) -> bool:
        # irreducible cflow, using cdg fallback
        async with self._get_client() as client:
                ids = [c for c in (self._clean_offer_id(i) for i in offer_ids) if c is not None]
                if not ids:
                    return False
                    BATCH_SIZE = 50
                    chunks = [ids[i:i + BATCH_SIZE] for i in range(0, len(ids), BATCH_SIZE)]
                    all_ok = True
                    _INTENDED_PAUSE.update(ids)
                    for chunk in chunks:
                        res = await client.post(f'{self.BASE_URL_V2}/offers/batch_pause', json={'offer_ids': chunk})
                        logger.info(f'GGsel batch_pause_offers (ids={chunk}) -> HTTP {res.status_code}: {res.text}')
                        if res.status_code == 204:
                            continue
                        else:
                            if res.status_code in [200, 201]:
                                try:
                                    data = res.json()
                                    if not self._is_batch_response_successful(data):
                                        all_ok = False
                                except Exception:
                                    logger.error(f'GGsel batch_pause_offers invalid JSON response: {res.text}', exc_info=True)
                                    all_ok = False
                                else:
                                    pass
                            else:
                                all_ok = False
                    return all_ok
                    except Exception as e:
                            logger.error(f'Exception batch pausing GGsel offers: {e}', exc_info=True)
                                return False
    batch_deactivate_offers = batch_pause_offers
    JOB_POLL_SECONDS = (1, 1, 2, 2, 3, 3, 5, 5, 8, 10)
    async def _post_batch_job(self, endpoint: str, ids: List[int]) -> Optional[str]:
        async with self._get_client() as client:
            res = await client.post(f'{self.BASE_URL_V2}/offers/{endpoint}', json={'offer_ids': ids})
        logger.info(f'GGsel {endpoint} (n={len(ids)}) -> HTTP {res.status_code}: {res.text[:200]}')
        if res.status_code == 204:
            return ''
        else:
            if res.status_code in [200, 201]:
                try:
                    data = res.json()
                except Exception:
                    return
                if isinstance(data, dict) and data.get('job_id') and self._is_batch_response_successful(data):
                    return str(data['job_id'])
                else:
                    return '' if self._is_batch_response_successful(data) else None
    async def _wait_job(self, job_id: str) -> Tuple[str, str]:
        for delay in self.JOB_POLL_SECONDS:
            await asyncio.sleep(delay)
            res = await self.get_async_job_result(job_id)
            data = (res or {}).get('data') or {}
            status = str(data.get('status') or '').lower()
            if status == 'completed':
                return ('completed', '')
            else:
                if status == 'failed':
                    results = data.get('results')
                    first = results[0] if isinstance(results, list) and results else {}
                    entity = first.get('entity') or {}
                    return ('failed', str(entity.get('description') or first.get('code') or 'GGSel отклонил переключение'))
        return ('timeout', 'GGSel не завершил задачу вовремя')
    async def toggle_offers(self, offer_ids: List[int | str], activate: bool, live_status: Optional[Dict[str, str]]=None, allow_hidden: bool=False) -> Dict[int, str]:
        wanted_state = 'active' if activate else 'paused'
        endpoint = 'batch_activate' if activate else 'batch_pause'
        ids = [int(i) for i in (self._clean_offer_id(x) for x in offer_ids) if i is not None]
        result = {}
        todo = []
        for i in dict.fromkeys(ids):
            if live_status is not None and live_status.get(str(i)) == wanted_state:
                    result[i] = ''
                    continue
            todo.append(i)
        if activate and todo and (not allow_hidden):
                    from app.services.lot_visibility import hidden_offer_ids
                    hidden = await hidden_offer_ids(todo)
                    for i in todo:
                        if str(i) in hidden:
                            result[i] = 'лот скрыт владельцем в базе'
                    todo = [i for i in todo if str(i) not in hidden]
        if not activate:
            _INTENDED_PAUSE.update(ids)
        async def run(chunk: List[int]) -> None:
            if not chunk:
                return
            else:
                try:
                    job = await self._post_batch_job(endpoint, chunk)
                except Exception as e:
                    logger.error(f'GGsel {endpoint} failed: {e}', exc_info=True)
                    job = None
                if job is None:
                    status, reason = ('failed', 'GGSel не принял запрос')
                else:
                    if job == '':
                        status, reason = ('completed', '')
                    else:
                        status, reason = await self._wait_job(job)
                if status == 'completed':
                    result.update({i: '' for i in chunk})
                else:
                    if status == 'failed' and len(chunk) > 1:
                        mid = len(chunk) // 2
                        await run(chunk[:mid])
                        await run(chunk[mid:])
                    else:
                        for i in chunk:
                            offer = await self.get_offer(i) if status == 'timeout' else None
                            result[i] = '' if offer and offer.get('status') == wanted_state else reason
        for k in range(0, len(todo), 50):
            await run(todo[k:k + 50])
        return result
    async def batch_delete_offers(self, offer_ids: List[int | str]) -> bool:
        # irreducible cflow, using cdg fallback
        async with self._get_client() as client:
                ids = [self._clean_offer_id(i) for i in offer_ids if self._clean_offer_id(i) is not None]
                if not ids:
                    return False
                    BATCH_SIZE = 50
                    chunks = [ids[i:i + BATCH_SIZE] for i in range(0, len(ids), BATCH_SIZE)]
                    all_ok = True
                    for chunk in chunks:
                        res = await client.post(f'{self.BASE_URL_V2}/offers/batch_delete', json={'offer_ids': chunk})
                        logger.info(f'GGsel batch_delete_offers (ids={chunk}) -> HTTP {res.status_code}: {res.text}')
                        if res.status_code == 204:
                            continue
                        else:
                            if res.status_code in [200, 201]:
                                try:
                                    data = res.json()
                                    if not self._is_batch_response_successful(data):
                                        all_ok = False
                                except Exception:
                                    logger.error(f'GGsel batch_delete_offers invalid JSON response: {res.text}', exc_info=True)
                                    all_ok = False
                                else:
                                    pass
                            else:
                                all_ok = False
                    return all_ok
                    except Exception as e:
                            logger.error(f'Exception batch deleting GGsel offers: {e}', exc_info=True)
                                return False
    async def list_products(self, offer_id: int | str, status: str='in_stock') -> List[Dict[str, Any]]:
        # irreducible cflow, using cdg fallback
        async with self._get_client() as client:
                res = await client.get(f'{self.BASE_URL_V2}/offers/{offer_id}/products', params={'status': status})
                if res.status_code in [200, 201]:
                    data = res.json()
                    return cast(List[Dict[str, Any]], data.get('data', []) if isinstance(data, dict) else data)
                        return []
                    except Exception as e:
                            logger.error(f'Exception listing products for GGsel offer #{offer_id}: {e}', exc_info=True)
    async def create_products(self, offer_id: int | str, keys: List[str]) -> bool:
        # irreducible cflow, using cdg fallback
        if not keys:
            return True
        else:
            payload = {'products': [{'value': k.strip()} for k in keys if k.strip()]}
            async with self._get_client() as client:
                res = await client.post(f'{self.BASE_URL_V2}/offers/{offer_id}/products', json=payload)
                return res.status_code in (200, 201, 204)
                    except Exception as e:
                            logger.error(f'Exception uploading products to GGsel offer #{offer_id}: {e}', exc_info=True)
                                return False
    def update_variant_prices(self, offer_id: int | str, options: List[Dict[str, Any]]) -> Dict[str, Any]:
        # irreducible cflow, using cdg fallback
        clean_opts = []
        for o in options:
            if not isinstance(o, dict):
                continue
            else:
                oc = dict(o)
                if oc.get('title_ru'):
                    oc['title_ru'] = oc['title_ru'].replace('&amp;', ' + ').replace(' & ', ' + ')
                if oc.get('title_en'):
                    oc['title_en'] = oc['title_en'].replace('&amp;', ' + ').replace(' & ', ' + ')
                clean_opts.append(oc)
        async with self._get_client() as client:
                res = await client.post(f'{self.BASE_URL_V2}/offers/{offer_id}/options', json={'options': clean_opts})
                if res.status_code in (200, 201):
                    return {'success': True, 'data': res.json().get('data', [])}
                    return {'success': False, 'error': res.text}
                        except Exception as e:
                                return {'success': False, 'error': str(e)}
        # irreducible cflow, using cdg fallback
        if not variants:
            return {'success': True, 'data': []}
        else:
            clean_id = self._clean_offer_id(offer_id) or offer_id
            chunk_size = 30
            all_created = []
            async with self._get_client() as client:
                pass
            for i in range(0, len(variants), chunk_size):
                    chunk = variants[i:i + chunk_size]
                    clean_chunk = []
                    for v in chunk:
                        if not isinstance(v, dict):
                            continue
                        else:
                            vc = dict(v)
                            if vc.get('title_ru'):
                                vc['title_ru'] = vc['title_ru'].replace('&amp;', ' + ').replace(' & ', ' + ')
                            if vc.get('title_en'):
                                vc['title_en'] = vc['title_en'].replace('&amp;', ' + ').replace(' & ', ' + ')
                            clean_chunk.append(vc)
                        res = await client.post(f'{self.BASE_URL_V2}/offers/{clean_id}/options/{option_id}/variants', json={'variants': clean_chunk})
                        if res.status_code in [200, 201]:
                            data = res.json().get('data', [])
                            if isinstance(data, list):
                                all_created.extend(data)
                            else:
                                all_created.append(data)
                            logger.error(f'Failed to create variants chunk [{i}:{i + len(chunk)}] on GGsel offer #{clean_id}, opt #{option_id} [{res.status_code}]: {res.text}', exc_info=True)
                            return {'success': False, 'error': res.text, 'status_code': res.status_code}
                            return {'success': True, 'data': all_created}
                                except Exception as e:
                                        logger.error(f'Exception creating variants on GGsel offer #{clean_id}: {e}', exc_info=True)
                                        return {'success': False, 'error': str(e)}
        payload = []
        for live, price, impact in changes:
            if not live.get('id'):
                return False
            else:
                payload.append({'id': live['id'], 'title_ru': live.get('title_ru'), 'title_en': live.get('title_en') or live.get('title_ru'), 'price': float(price), 'discount_type': live.get('discount_type') or 'fixed', 'impact_type': impact if impact in ['increase', 'decrease'] else 'increase', 'is_default': bool(live.get('is_default', False)), 'status': live.get('status') or 'active', 'position': live.get('position', 0)})
        if not payload:
            return True
        else:
            res = await self.create_variants(offer_id, option_id, payload)
            if not res.get('success'):
                self.last_patch_error = f"[{res.get('status_code')}] {res.get('error')}"
            return bool(res.get('success'))
    async def set_variants_visibility(self, offer_id: int | str, option_id: int | str, variant_ids: List[int], status: str) -> bool:
        # irreducible cflow, using cdg fallback
        if status not in ['active', 'hidden']:
            raise ValueError(f'unsupported variant status {status!r}')
        else:
            if not variant_ids:
                return True
            else:
                clean_id = self._clean_offer_id(offer_id) or offer_id
                async with self._get_client() as client:
                    pass
                res = await client.patch(f'{self.BASE_URL_V2}/offers/{clean_id}/options/{option_id}/variants/batch_visibility', json={'variants': [{'id': int(v), 'status': status} for v in variant_ids]})
                if res.status_code in [200, 201, 204]:
                    return True
                    logger.warning(f'GGsel variant visibility on #{clean_id} failed [{res.status_code}]: {res.text}')
                        except Exception as e:
                                logger.error(f'Exception setting variant visibility on GGsel offer #{clean_id}: {e}', exc_info=True)
    async def set_default_variant(self, offer_id: int | str, option_id: int | str, new_default: Dict[str, Any], old_default: Dict[str, Any]) -> bool:
        payload = []
        for live, flag in [(old_default, False), (new_default, True)]:
            if not live.get('id'):
                return False
            else:
                payload.append({'id': live['id'], 'title_ru': live.get('title_ru'), 'title_en': live.get('title_en') or live.get('title_ru'), 'price': float(live.get('price') or 0.0), 'discount_type': live.get('discount_type') or 'fixed', 'impact_type': live.get('impact_type') or 'increase', 'is_default': flag, 'status': live.get('status') or 'active', 'position': live.get('position', 0)})
        res = await self.create_variants(offer_id, option_id, payload)
        return bool(res.get('success'))
    async def get_options(self, offer_id: int | str, fresh: bool=False) -> List[Dict[str, Any]]:
        return await self.fetch_options(offer_id, fresh=fresh) or []
    async def fetch_options(self, offer_id: int | str, fresh: bool=False) -> Optional[List[Dict[str, Any]]]:
        clean_id = str(self._clean_offer_id(offer_id) or offer_id)
        if fresh:
            return await self._request_options(clean_id)
        else:
            key = (self.api_key, clean_id)
            hit = _options_cache.get(key)
            if hit and time.monotonic() - hit[0] < OPTIONS_CACHE_TTL_SECONDS:
                return hit[1]
            else:
                pending = _options_inflight.get(key)
                if pending is not None:
                    return await asyncio.shield(pending)
                else:
                    future = asyncio.get_running_loop().create_future()
                    _options_inflight[key] = future
                    started = time.monotonic()
                    try:
                        data = await self._request_options(clean_id)
                        if data is not None and _options_inflight.get(key) is future and (not self._written_since(clean_id, started)):
                                    _store_options_cache(key, data)
                        future.set_result(data)
                        return data
                    except BaseException as e:
                        future.set_exception(e)
                        future.exception()
                        raise
                    finally:
                        if _options_inflight.get(key) is future:
                            _options_inflight.pop(key, None)
    @staticmethod
    def _written_since(offer_id: str, since: float) -> bool:
        return _options_written_at.get(offer_id, 0.0) >= since
    async def _request_options(self, clean_id: str) -> Optional[List[Dict[str, Any]]]:
        # irreducible cflow, using cdg fallback
        async with self._get_client() as client:
                res = await client.get(f'{self.BASE_URL_V2}/offers/{clean_id}/options')
                if res.status_code == 200:
                    data = res.json().get('data', [])
                    return data if isinstance(data, list) else []
                    logger.warning(f'GGsel options of offer #{clean_id} unreadable: HTTP {res.status_code}')
                        return
                        except Exception as e:
                                logger.error(f'Exception fetching options for GGsel offer #{clean_id}: {e}', exc_info=True)
                                    return
    async def delete_options(self, offer_id: int | str, option_ids: List[int | str]) -> bool:
        # irreducible cflow, using cdg fallback
        if not option_ids:
            return True
        else:
            clean_id = self._clean_offer_id(offer_id) or offer_id
            clean_ids = [int(i) for i in option_ids if str(i).isdigit()]
            if not clean_ids:
                return True
            else:
                async with self._get_client() as client:
                    pass
                res = await client.request('DELETE', f'{self.BASE_URL_V2}/offers/{clean_id}/options', json={'option_ids': clean_ids})
                return res.status_code in (200, 201, 204)
                    except Exception as e:
                            logger.error(f'Exception deleting options from GGsel offer #{offer_id}: {e}', exc_info=True)
                                return False
    async def replace_options(self, offer_id: int | str, new_options: List[Dict[str, Any]]) -> bool:
        # irreducible cflow, using cdg fallback
        clean_id = self._clean_offer_id(offer_id) or offer_id
        if await self._is_active(clean_id):
            self._keep_active_after_edit(clean_id)
            existing = await self.get_options(clean_id)
            if existing:
                existing_ids = [o['id'] for o in existing if o.get('id')]
                if existing_ids:
                    await self.delete_options(clean_id, existing_ids)
                    await asyncio.sleep(0.3)
            if not new_options:
                return True
                all_success = True
                for idx, opt in enumerate(new_options):
                    if not isinstance(opt, dict):
                        continue
                    else:
                        opt_type = opt.get('type', 'text')
                        if opt_type in ['radio', 'radio_button']:
                            opt_type = 'radio_button'
                        else:
                            if opt_type in ['checkbox', 'check_box']:
                                opt_type = 'check_box'
                            else:
                                opt_type = 'text'
                        opt_title = opt.get('title_ru') or opt.get('title') or 'Параметр'
                        opt_comment = opt.get('comment_ru') or opt.get('comment') or ''
                        is_req = bool(opt.get('is_required', True)) if opt_type == 'radio_button' else bool(opt.get('is_required', False))
                        opt_payload = {'type': opt_type, 'status': 'active', 'has_splitted_products': False, 'title_ru': opt_title, 'title_en': opt.get('title_en') or opt_title, 'comment_ru': opt_comment or None, 'comment_en': opt.get('comment_en') or opt_comment or None, 'is_required': is_req, 'position': idx}
                        opt_res = await self.create_options(clean_id, [opt_payload])
                        if not opt_res.get('success') or not opt_res.get('data'):
                            logger.warning(f"Failed to create option \'{opt_title}\' on offer #{clean_id}: {opt_res.get('error')}")
                            all_success = False
                            continue
                        else:
                            opt_obj = opt_res['data'][0] if isinstance(opt_res['data'], list) else opt_res['data']
                            option_id = opt_obj.get('id') if isinstance(opt_obj, dict) else None
                            raw_variants = opt.get('variants') or []
                            if option_id and raw_variants:
                                    variants_payload = []
                                    has_default = any((bool(v.get('is_default')) for v in raw_variants))
                                    for v_idx, v in enumerate(raw_variants):
                                        if not isinstance(v, dict):
                                            continue
                                        else:
                                            is_def = bool(v.get('is_default', False))
                                            if opt_type == 'radio_button' and (not has_default) and (v_idx == 0):
                                                        is_def = True
                                            v_title = v.get('title_ru') or v.get('title') or 'Вариант'
                                            v_impact = v.get('impact_type', 'increase')
                                            if v_impact not in ['increase', 'decrease']:
                                                v_impact = 'increase'
                                            variants_payload.append({'title_ru': v_title, 'title_en': v.get('title_en') or v_title, 'price': float(v.get('price') or 0.0), 'discount_type': v.get('discount_type', 'fixed'), 'impact_type': v_impact, 'is_default': is_def, 'status': 'active', 'position': v_idx})
                                    if variants_payload:
                                        var_res = await self.create_variants(clean_id, option_id, variants_payload)
                                        if not var_res.get('success'):
                                            logger.error(f"Failed to create variants for option #{option_id} on offer #{clean_id}: {var_res.get('error')}", exc_info=True)
                                            all_success = False
                return all_success
                except Exception as e:
                        logger.error(f'Exception replacing options on GGsel offer #{clean_id}: {e}', exc_info=True)
                            return False
    async def add_confirmation_option(self, offer_id: int | str) -> bool:
        # irreducible cflow, using cdg fallback
        clean_id = self._clean_offer_id(offer_id) or offer_id
            existing = await self.get_options(clean_id)
            for opt in existing:
                    opt_title = (opt.get('title_ru') or opt.get('title') or '').lower()
                    if 'проверил' in opt_title or 'подтверждаю' in opt_title:
                        raw_vars = opt.get('variants') or []
                        if raw_vars:
                            return True
                            opt_id = opt.get('id')
                            if opt_id:
                                variant_payload = [{'title_ru': 'Подтверждаю правильность выбора', 'title_en': 'I confirm my selection', 'price': 0.0, 'discount_type': 'fixed', 'impact_type': 'increase', 'is_default': False, 'status': 'active', 'position': 0}]
                                var_res = await self.create_variants(clean_id, opt_id, variant_payload)
                                return bool(var_res.get('success'))
                                return True
                    pos = len(existing)
                    opt_payload = {'type': 'check_box', 'status': 'active', 'has_splitted_products': False, 'title_ru': 'Я подтверждаю, что проверил выбранный мной вариант и это именно то, что я хочу купить', 'title_en': 'I confirm that I have verified my selected option and this is exactly what I want to buy', 'comment_ru': 'Обязательное подтверждение правильности выбора региона, платформы и издания перед покупкой', 'comment_en': 'Mandatory confirmation of correct region, platform, and edition before purchase', 'is_required': True, 'position': pos}
                    opt_res = await self.create_options(clean_id, [opt_payload])
                    if not opt_res.get('success') or not opt_res.get('data'):
                        logger.warning(f"Failed to create confirmation option on offer #{clean_id}: {opt_res.get('error')}")
                            return False
                        opt_obj = opt_res['data'][0] if isinstance(opt_res['data'], list) else opt_res['data']
                        option_id = opt_obj.get('id') if isinstance(opt_obj, dict) else None
                        if option_id:
                            variant_payload = [{'title_ru': 'Подтверждаю правильность выбора', 'title_en': 'I confirm my selection', 'price': 0.0, 'discount_type': 'fixed', 'impact_type': 'increase', 'is_default': False, 'status': 'active', 'position': 0}]
                            var_res = await self.create_variants(clean_id, option_id, variant_payload)
                            return bool(var_res.get('success'))
                            return False
                    except Exception as e:
                            logger.error(f'Exception adding confirmation option on GGsel offer #{clean_id}: {e}')
                                return False
    async def patch_express_option_price(self, offer_id: int | str, new_price: float=50.0) -> Dict[str, Any]:
        # irreducible cflow, using cdg fallback
        clean_id = self._clean_offer_id(offer_id) or offer_id
            existing = await self.get_options(clean_id)
            express_opt = None
            for opt in existing:
                opt_title = (opt.get('title_ru') or opt.get('title') or '').lower()
                if 'экспресс' in opt_title or 'express' in opt_title:
                    express_opt = opt
                    break
            if not express_opt:
                return {'success': True, 'status': 'not_found', 'message': 'No express option found on offer'}
                old_opt_id = express_opt.get('id')
                raw_vars = express_opt.get('variants') or []
                if raw_vars and len(raw_vars) == 1:
                    cur_v = raw_vars[0]
                    if float(cur_v.get('price') or 0.0) == float(new_price) and f"{int(new_price)}" in (cur_v.get('title_ru') or ''):
                        return {'success': True, 'status': 'already_correct', 'option_id': old_opt_id}
                    if old_opt_id:
                        del_ok = await self.delete_options(clean_id, [old_opt_id])
                        if not del_ok:
                            logger.warning(f'Could not delete old express option #{old_opt_id} on GGsel offer #{clean_id}')
                        await asyncio.sleep(0.25)
                    pos = express_opt.get('position', len(existing) - 1)
                    opt_payload = {'type': 'check_box', 'status': 'active', 'has_splitted_products': False, 'title_ru': express_opt.get('title_ru') or 'Экспресс-доставка (в течение 5-10 минут)', 'title_en': express_opt.get('title_en') or 'Express Delivery (5-10 min)', 'comment_ru': express_opt.get('comment_ru') or 'Приоритетная автоматическая отправка заказа вне очереди', 'comment_en': express_opt.get('comment_en') or 'Priority automatic order delivery', 'is_required': False, 'position': pos}
                    opt_res = await self.create_options(clean_id, [opt_payload])
                    if not opt_res.get('success') or not opt_res.get('data'):
                        logger.warning(f"Failed to recreate express option on GGsel offer #{clean_id}: {opt_res.get('error')}")
                        return {'success': False, 'status': 'error', 'error': str(opt_res.get('error'))}
                        opt_obj = opt_res['data'][0] if isinstance(opt_res['data'], list) else opt_res['data']
                        new_opt_id = opt_obj.get('id') if isinstance(opt_obj, dict) else None
                        if not new_opt_id:
                            return {'success': False, 'status': 'error', 'error': 'No option ID returned from GGsel'}
                            variant_payload = [{'title_ru': f'Включить (+{int(new_price)} ₽)', 'title_en': f'Enable (+{int(new_price)} RUB)', 'price': float(new_price), 'discount_type': 'fixed', 'impact_type': 'increase', 'is_default': False, 'status': 'active', 'position': 0}]
                            var_res = await self.create_variants(clean_id, new_opt_id, variant_payload)
                            if not var_res.get('success'):
                                logger.warning(f"Failed to create express variant on GGsel offer #{clean_id}, opt #{new_opt_id}: {var_res.get('error')}")
                                return {'success': False, 'status': 'error', 'error': str(var_res.get('error'))}
                                return {'success': True, 'status': 'updated', 'old_option_id': old_opt_id, 'new_option_id': new_opt_id}
                    except Exception as e:
                            logger.error(f'Exception patching express option price on GGsel offer #{clean_id}: {e}')
                            return {'success': False, 'status': 'error', 'error': str(e)}
    async def get_async_job_result(self, job_id: str) -> Optional[Dict[str, Any]]:
        # irreducible cflow, using cdg fallback
        async with self._get_client() as client:
                res = await client.get(f'{self.BASE_URL_V2}/async_job_results/{job_id}')
                if res.status_code in [200, 201]:
                    return cast(Optional[Dict[str, Any]], res.json())
                        return
                        except Exception as e:
                                logger.error(f'Exception getting async job #{job_id}: {e}')
    _OFFICE_TOKEN_CACHE: Dict[str, Tuple[str, float]] = {}
    def invalidate_office_token(self, seller_id: Optional[int | str]=None) -> None:
        sid = _clean_seller_id(seller_id) or self.seller_id
        if sid and self.api_key:
                cache_key = f'{self.api_key}:{sid}'
                GGselClient._OFFICE_TOKEN_CACHE.pop(cache_key, None)
    async def get_office_token(self, seller_id: Optional[int | str]=None, force_refresh: bool=False) -> Optional[str]:
        # irreducible cflow, using cdg fallback
        sid = _clean_seller_id(seller_id) or self.seller_id
        if not sid:
            logger.warning('GGsel office token request aborted: seller_id is missing')
            return
        else:
            cache_key = f'{self.api_key}:{sid}'
            if force_refresh:
                GGselClient._OFFICE_TOKEN_CACHE.pop(cache_key, None)
            else:
                cached = GGselClient._OFFICE_TOKEN_CACHE.get(cache_key)
                now = time.time()
                if cached:
                    tok, exp_time = cached
                    if now < exp_time:
                        return cast(Optional[str], tok)
            now = time.time()
            ts = str(int(now))
            sign = hashlib.sha256((self.api_key + ts).encode()).hexdigest()
            async with self._get_client() as client:
                res = await client.post(f'{self.BASE_URL_OFFICE}/apilogin', json={'seller_id': sid, 'timestamp': ts, 'sign': sign}, headers={'Accept': 'application/json', 'Content-Type': 'application/json'})
                if res.status_code == 200:
                    tok = res.json().get('token')
                    if tok:
                        GGselClient._OFFICE_TOKEN_CACHE[cache_key] = (tok, now + 86400)
                        logger.info(f'GGsel office token successfully acquired via /apilogin for seller #{sid}')
                    return cast(Optional[str], tok)
                    logger.error(f'GGsel apilogin failed: {res.status_code} - {res.text}')
                        return
                        except Exception as e:
                                logger.error(f'Exception during GGsel apilogin: {e}')
    async def _office_request(self, method: str, path: str, seller_id: Optional[int | str]=None, params: Optional[Dict[str, Any]]=None, json: Optional[Any]=None, headers: Optional[Dict[str, str]]=None) -> Optional[httpx.Response]:
        # irreducible cflow, using cdg fallback
        sid = _clean_seller_id(seller_id) or self.seller_id
        if not sid:
            logger.warning(f'GGsel office token request aborted: seller_id missing for {method} {path}')
            return
        else:
            token = await self.get_office_token(sid)
            if not token:
                logger.warning(f'GGsel office token unavailable for {method} {path}')
                return
            else:
                req_params = dict(params or {})
                req_params['token'] = token
                req_headers = {'Accept': 'application/json'}
                if headers:
                    req_headers.update(headers)
                url = f'{self.BASE_URL_OFFICE}{path}' if path.startswith('/') else f'{self.BASE_URL_OFFICE}/{path}'
                office_gate = ggsel_pace.office_gate_for(self.api_key, self.cookies)
                for attempt in range(2):
                    pass
                async with self._get_client() as client:
                        await office_gate.acquire()
                        res = await client.request(method=method, url=url, params=req_params, json=json, headers=req_headers)
                        if res.status_code == 429:
                            from app.core.shared_transport import parse_retry_delay
                            office_gate.report_rate_limited(parse_retry_delay(res, ggsel_pace.RATE_LIMIT_FALLBACK_SECONDS))
                        if res.status_code in (401, 403) and attempt == 0:
                            logger.warning(f'[GGsel Office API] Received HTTP {res.status_code} on {path}. Access token invalidated or reset. Refreshing token via /apilogin and retrying...')
                            fresh_token = await self.get_office_token(sid, force_refresh=True)
                            if not fresh_token:
                                logger.error('[GGsel Office API] Failed to refresh token via /apilogin after 401/403.')
                                return res
                                req_params['token'] = fresh_token
                            return res
                                except Exception as e:
                                        logger.error(f'[GGsel Office API] Exception requesting {method} {url}: {e}', exc_info=True)
                                            return
    async def fetch_user_profile(self) -> Optional[Dict[str, Any]]:
        # irreducible cflow, using cdg fallback
        if not self.cookies:
            return
        else:
            async with self._get_web_client() as client:
                res = await client.get(f'{self.BASE_URL_WEB}/users/me')
                if res.status_code == 200:
                    data = res.json().get('data', {})
                    bal_info = data.get('balance') or {}
                    bal_amt = bal_info.get('amount') if isinstance(bal_info, dict) else bal_info
                    return {'username': data.get('username') or 'GGsel Seller', 'seller_id': data.get('ggsel_id') or data.get('id'), 'balance': float(bal_amt or 0.0), 'avatar_url': data.get('avatar_url'), 'email': data.get('email'), 'raw': data}
                    logger.warning(f'Failed to fetch GGsel user profile: {res.status_code} - {res.text}')
                        return
                        except Exception as e:
                                logger.error(f'Exception fetching GGsel user profile: {e}')
    async def resolve_seller_identity(self, candidate_seller_id: Optional[str | int]=None) -> Optional[Dict[str, Any]]:
        if self.cookies:
            profile = await self.fetch_user_profile()
            if profile and profile.get('seller_id'):
                sid = _clean_seller_id(profile['seller_id'])
                if sid:
                    self.seller_id = sid
                return {'seller_id': sid, 'username': profile.get('username') or f'Seller #{sid}', 'balance': float(profile.get('balance', 0.0)), 'currency': 'USD', 'avatar_url': profile.get('avatar_url')}
        sid = _clean_seller_id(candidate_seller_id) or self.seller_id
        username = None
        if isinstance(candidate_seller_id, str) and (not candidate_seller_id.strip().isdigit()):
                username = candidate_seller_id.strip()
        if not sid or not username:
            try:
                offers = await self.list_offers(limit=5)
                if offers and isinstance(offers, list) and (len(offers) > 0):
                            for off in offers:
                                if not isinstance(off, dict):
                                    continue
                                else:
                                    embedded_sid = off.get('seller_id') or off.get('user_id') or (off.get('seller', {}) if isinstance(off.get('seller'), dict) else {}).get('id') or off.get('owner_id')
                                    if embedded_sid and (not sid):
                                            sid = _clean_seller_id(embedded_sid)
                                    embedded_name = off.get('seller_name') or (off.get('seller', {}) if isinstance(off.get('seller'), dict) else {}).get('name')
                                    if embedded_name and (not username):
                                            username = str(embedded_name).strip()
                                    if sid and username:
                                            break
                            if not sid or not username:
                                if offers[0].get('id'):
                                    offer_id = offers[0]['id']
                                    from app.core.shared_transport import get_shared_client
                                    client = get_shared_client()
                                    prod_url = f'https://ggsel.net/catalog/product/{offer_id}'
                                    headers = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36', 'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8'}
                                    res = await client.get(prod_url, headers=headers)
                                    if res.status_code == 200:
                                        m_id = re.search('id_seller[\"\\\':\\s]+(\\d+)', res.text)
                                        m_name = re.search('name_seller[\"\\\':\\s]+[\"\\\']([^\"\\\']+)[\"\\\']', res.text)
                                        if m_id and (not sid):
                                                sid = int(m_id.group(1))
                                        if m_name and (not username):
                                                username = m_name.group(1)
            except Exception as e:
                logger.debug(f'[GGselClient] Could not resolve seller info from offers: {e}')
        if sid:
            self.seller_id = sid
            bal_data = await self.fetch_balance(sid)
            balance = 0.0
            currency = 'USD'
            avatar_url = None
            if bal_data and isinstance(bal_data, dict):
                    free_amt = bal_data.get('amount_t_free') or bal_data.get('balance') or bal_data.get('amount')
                    if free_amt is not None:
                        balance = float(free_amt)
                    currency = bal_data.get('currency') or 'USD'
                    if not username and bal_data.get('username'):
                            username = bal_data['username']
                    avatar_url = bal_data.get('avatar_url')
            return {'seller_id': sid, 'username': username or f'Seller #{sid}', 'balance': balance, 'currency': currency, 'avatar_url': avatar_url}
    async def _ads_get(self, path: str, params: Dict[str, Any]) -> Dict[str, Any]:
        if not self.cookies:
            raise GGselAdsAuthError('Для рекламы GGSel нужен cookie кабинета продавца: Аккаунты → GGSel → настройки аккаунта')
        else:
            async with self._get_web_client() as client:
                res = await client.get(f'{self.BASE_URL_WEB}/{path}', params=params, headers={'locale': 'ru'})
            if res.status_code == 401:
                raise GGselAdsAuthError('GGsel отклонил cookie (HTTP 401)')
            else:
                if res.status_code == 403:
                    raise GGselAdsForbidden('GGsel временно запретил запросы (HTTP 403)')
                else:
                    if res.status_code == 429:
                        raise GGselAdsRateLimited('GGsel ограничил запросы (HTTP 429)')
                    else:
                        if res.status_code != 200:
                            try:
                                errors = res.json().get('errors') or []
                            except Exception:
                                errors = []
                            raise GGselAdsError(f'HTTP {res.status_code}: {(errors[0] if errors else res.text[:200])}')
                        else:
                            data = res.json()
                            if not isinstance(data, dict) or not isinstance(data.get('data'), list):
                                raise GGselAdsError(f'Неожиданный ответ {path}: {str(data)[:200]}')
                            else:
                                return data
    async def ads_list_categories(self, ad_date: date, page: int=1, rows: int=100, q: Optional[str]=None) -> Dict[str, Any]:
        params = {'date': ad_date.strftime('%d.%m.%Y'), 'category_type': 'all', 'page': page, 'rows': rows}
        if q:
            params['q'] = q
        return await self._ads_get('summpays/categories', params)
    async def ads_list_bids(self, category_id: Optional[int], ad_date: date, page: int=1, rows: int=100) -> Dict[str, Any]:
        params = {'date': ad_date.strftime('%d.%m.%Y'), 'page': page, 'rows': rows}
        if category_id is not None:
            params['category_id'] = category_id
        return await self._ads_get('summpays/list', params)
    async def ads_offers(self, status: str, page: int=1, rows: int=100) -> Dict[str, Any]:
        return await self._ads_get('offers', {'page': page, 'rows': rows, 'status': status})
    async def ads_own_bids(self, page: int=1, rows: int=100) -> Dict[str, Any]:
        return await self._ads_get('summpays/table_view', {'page': page, 'rows': rows})
    async def _ads_post(self, path: str, body: Dict[str, Any], timeout: float=40.0) -> Dict[str, Any]:
        if not self.cookies:
            raise GGselAdsAuthError('Для рекламы GGSel нужен cookie кабинета продавца: Аккаунты → GGSel → настройки аккаунта')
        else:
            async with self._get_web_client() as client:
                res = await client.post(f'{self.BASE_URL_WEB}/{path}', json=body, headers={'locale': 'ru'}, timeout=timeout)
            if res.status_code == 401:
                raise GGselAdsAuthError('GGsel отклонил cookie (HTTP 401)')
            else:
                if res.status_code not in [200, 201]:
                    try:
                        errors = res.json().get('errors') or []
                    except Exception:
                        errors = []
                    raise GGselAdsError(f'HTTP {res.status_code}: {(errors[0] if errors else res.text[:200])}')
                else:
                    try:
                        return cast(Dict[str, Any], res.json())
                    except Exception:
                        return {}
    async def ads_bid_cost(self, offer_id: int, date_from: date, date_to: date, daily: float) -> Dict[str, Any]:
        body = {'source': {'type': 'products', 'items': [{'offer_id': str(offer_id)}]}, 'period': {'date_from': date_from.isoformat(), 'date_to': date_to.isoformat()}, 'daily_total': daily}
        return (await self._ads_post('advertising/bid_cost_calculations', body)).get('data') or {}
    async def ads_buy_bid(self, offer_id: int, date_from: date, date_to: date, daily: float) -> Dict[str, Any]:
        body = {'offer_ids': [offer_id], 'date_start': date_from.isoformat(), 'date_end': date_to.isoformat(), 'sum': daily}
        return await self._ads_post('summpays', body, timeout=60.0)
    async def _web_json(self, method: str, path: str, **kwargs: Any) -> Dict[str, Any]:
        if not self.cookies:
            raise RuntimeError('Нет cookie продавца GGSel: войдите в аккаунт GGSel в настройках аккаунта')
        else:
            async with self._get_web_client() as client:
                res = await client.request(method, f'{self.BASE_URL_WEB}/{path}', headers={'locale': 'ru'}, **kwargs)
            if res.status_code == 401:
                raise RuntimeError('GGSel отклонил cookie продавца (HTTP 401)')
            else:
                if res.status_code == 429:
                    raise GGselRateLimited('GGSel ограничил запросы (HTTP 429), попробуйте через несколько минут')
                else:
                    if res.status_code not in [200, 201]:
                        try:
                            errors = res.json().get('errors') or []
                        except Exception:
                            errors = []
                        raise RuntimeError(f'GGSel: HTTP {res.status_code} {(errors[0] if errors else res.text[:200])}')
                    else:
                        try:
                            data = res.json()
                        except Exception:
                            return {}
                        return data if isinstance(data, dict) else {}
    async def fetch_review_orders(self, score: int, page: int=1, limit: int=50) -> List[Dict[str, Any]]:
        data = await self._web_json('GET', 'orders', params={'limit': limit, 'page': page, 'filter[review_score]': score})
        rows = data.get('data')
        if not isinstance(rows, list):
            raise RuntimeError('GGSel: unexpected answer to the reviews list')
        else:
            return rows
    async def fetch_web_order(self, order_id: str | int) -> Dict[str, Any]:
        return (await self._web_json('GET', f'orders/{order_id}')).get('data') or {}
    async def answer_review(self, order_id: str | int, text: str, edit: bool=False) -> None:
        await self._web_json('PATCH' if edit else 'POST', f'orders/{order_id}/review_answer', json={'text': text.strip()})
    async def refund_quote(self, order_id: str | int, amount: float) -> Dict[str, Any]:
        data = await self._web_json('GET', f'orders/{order_id}/refunds/calculate', params={'amount': amount})
        return data.get('data') or {}
    async def refund_order(self, order_id: str | int, amount: float) -> None:
        await self._web_json('POST', f'orders/{order_id}/refunds', json={'amount': amount}, timeout=90.0)
    async def fetch_system_conversations(self) -> List[Dict[str, Any]]:
        rows = (await self._web_json('GET', 'conversations', params={'page': 1, 'limit': 20})).get('data')
        if isinstance(rows, list):
            return [r for r in rows if isinstance(r, dict) and r.get('system')]
        else:
            return []
    async def fetch_support_chat_id(self) -> Optional[int]:
        cid = ((await self._web_json('GET', 'users/me')).get('data') or {}).get('support_chat_id')
        return int(cid) if cid else None
    async def fetch_conversation_messages(self, conversation_id: int, limit: int=50) -> List[Dict[str, Any]]:
        rows = (await self._web_json('GET', f'conversations/{conversation_id}/messages', params={'page': 1, 'limit': limit, 'sort[created_at]': 'desc'})).get('data')
        return rows[:limit] if isinstance(rows, list) else rows
            return []
    async def send_conversation_message(self, conversation_id: int, text: str) -> Dict[str, Any]:
        body = {'text': text.strip(), 'input_id': str(uuid.uuid4())}
        return (await self._web_json('POST', f'conversations/{conversation_id}/messages', json=body)).get('data') or {}
    async def send_conversation_image(self, conversation_id: int, image: bytes, content_type: str) -> Dict[str, Any]:
        data_url = f'data:{content_type};base64,{base64.b64encode(image).decode()}'
        body = {'image': data_url, 'input_id': str(uuid.uuid4())}
        return (await self._web_json('POST', f'conversations/{conversation_id}/messages', json=body)).get('data') or {}
    async def mark_conversation_read(self, conversation_id: int) -> None:
        await self._web_json('POST', f'conversations/{conversation_id}/mark_as_read')
    async def fetch_ledger(self, page: int=1, limit: int=100) -> List[Dict[str, Any]]:
        rows = (await self._web_json('GET', 'ledger_items', params={'limit': limit, 'page': page})).get('data')
        return rows if isinstance(rows, list) else []
    async def fetch_web_balance(self) -> Dict[str, Any]:
        return (await self._web_json('GET', 'account/balance')).get('data') or {}
    async def test_connection(self) -> Dict[str, Any]:
        # irreducible cflow, using cdg fallback
        if self.cookies:
            profile = await self.fetch_user_profile()
            if profile and profile.get('username'):
                return {'success': True, 'message': f"Авторизован как {profile['username']} (${profile.get('balance', 0.0):.2f})", 'profile': profile}
        if self.api_key:
            ident = await self.resolve_seller_identity(self.seller_id)
            if ident and ident.get('seller_id'):
                return {'success': True, 'message': f"Авторизован как {ident['username']} (${ident['balance']:.2f})", 'profile': ident}
                                    async with self._get_client() as client:
                                            res = await client.get(f'{self.BASE_URL_V2}/categories')
                                            if res.status_code in (200, 201):
                                                data = res.json()
                                                categories = data.get('data', []) if isinstance(data, dict) else data
                                                return {'success': True, 'message': 'GGsel API v2 подключен', 'categories_count': len(categories) if isinstance(categories, list) else 0, 'data': categories}
                                                if res.status_code in (401, 403):
                                                    return {'success': False, 'message': f'Ошибка авторизации GGsel (Код {res.status_code}). Проверьте API ключ.'}
            if self.seller_id:
                token = await self.get_office_token(self.seller_id)
                return {'success': True, 'message': 'GGsel Office API подключен'} if token else {'success': False, 'message': 'Не удалось авторизоваться в GGsel (проверьте cookies или API ключ)'}
                    except Exception as e:
                            logger.debug(f'GGsel resolve identity during test_connection: {e}')
                                                        except Exception as e:
                                                                logger.debug(f'GGsel v2 test connection failed: {e}')
    async def fetch_balance(self, seller_id: Optional[int | str]=None) -> Optional[Dict[str, Any]]:
        if self.cookies:
            profile = await self.fetch_user_profile()
            if profile:
                return {'amount_t_free': profile['balance'], 'currency': 'USD', 'username': profile['username'], 'avatar_url': profile['avatar_url'], 'seller_id': profile['seller_id']}
        sid = _clean_seller_id(seller_id) or self.seller_id
        if not sid:
            return
        else:
            res = await self._office_request(method='GET', path='/sellers/account/balance/info', seller_id=sid, params={'seller_id': sid})
            if res and res.status_code == 200:
                data = res.json()
                return cast(Optional[Dict[str, Any]], data.get('content') or data)
            else:
                return None
    async def fetch_account_receipts(self, seller_id: Optional[int | str]=None, page: int=1, count: int=100, currency: str='WMT', start: Optional[str]=None, finish: Optional[str]=None) -> Optional[Dict[str, Any]]:
        # irreducible cflow, using cdg fallback
        sid = _clean_seller_id(seller_id) or self.seller_id
        if not sid:
            return
        else:
            token = await self.get_office_token(sid)
            if not token:
                return
            else:
                params = {'token': token, 'seller_id': sid, 'page': page, 'count': min(count, 200), 'currency': currency}
                if start:
                    params['start'] = start
                if finish:
                    params['finish'] = finish
                async with self._get_client() as client:
                    pass
                res = await client.get(f'{self.BASE_URL_OFFICE}/sellers/account/receipts', params=params, headers={'Accept': 'application/json'})
                if res.status_code == 200:
                    data = res.json()
                    return cast(Optional[Dict[str, Any]], data.get('content') or data)
                    logger.warning(f'Failed to fetch GGsel receipts: {res.status_code} - {res.text}')
                        except Exception as e:
                                logger.error(f'Error fetching GGsel receipts: {e}')
    async def fetch_orders(self, seller_id: Optional[int | str]=None, top: int=50) -> List[Dict[str, Any]]:
        # irreducible cflow, using cdg fallback
        self.last_fetch_error = None
        web_note = ''
        if self.cookies:
            async with self._get_web_client() as client:
                    res = await client.get(f'{self.BASE_URL_WEB}/orders', params={'limit': top})
                    if res.status_code == 200:
                        data = res.json().get('data', [])
                        mapped = []
                        for o in data:
                            mapped.append({'invoice_id': o.get('id') or o.get('number'), 'date': {'id': o.get('payment_date') or o.get('created_at'), 'name': o.get('offer_id') or o.get('offer_ggsel_id'), 'price_rub': o.get('offer_title'), 'buyer_email': o.get('buyer_email'), 'status': o.get('status'), 'raw': o})
                        return mapped
                        logger.warning(f'Failed to fetch GGsel orders from Web API: {res.status_code}')
                        web_note = f'кабинет: код {res.status_code}; '
                                                sid = _clean_seller_id(seller_id) or self.seller_id
                                                if not sid:
                                                    logger.warning('No GGsel seller_id provided, cannot fetch orders via Office API')
                                                    self.last_fetch_error = f'GGSel не отдал продажи ({web_note}нет Seller ID для API)'
                                                    return []
                                                else:
                                                    office_res = await self._office_request(method='GET', path='/seller-last-sales', seller_id=sid, params={'seller_id': sid, 'top': top}, headers={'locale': 'ru'})
                                                    if office_res and office_res.status_code == 200:
                                                        data = office_res.json()
                                                        return cast(List[Dict[str, Any]], data.get('sales', []))
                                                    else:
                                                        office = f'код {office_res.status_code}' if office_res is not None else 'вход по ключу не прошёл'
                                                        self.last_fetch_error = f'GGSel не отдал продажи ({web_note}API: {office})'
                                                        return []
                            except Exception as e:
                                    logger.error(f'Exception fetching GGsel orders from Web API: {e}', exc_info=True)
                                    web_note = f'кабинет: {type(e).__name__}; '
    async def fetch_order_info(self, invoice_id: int | str, seller_id: Optional[int | str]=None) -> Optional[Dict[str, Any]]:
        res = await self._office_request(method='GET', path=f'/purchase/info/{invoice_id}', seller_id=seller_id, headers={'locale': 'ru'})
        if res and res.status_code == 200:
            data = res.json()
            return cast(Optional[Dict[str, Any]], data.get('content'))
        else:
            return None
    async def send_order_message(self, invoice_id: int | str, message: str, seller_id: Optional[int | str]=None) -> bool:
        clean_id = int(str(invoice_id).replace('gg-', '').replace('gg_', '').replace('#', '').strip())
        res = await self._office_request(method='POST', path='/debates/v2', seller_id=seller_id, json={'id_i': clean_id, 'message': message})
        if res and res.status_code in (200, 201):
            logger.info(f'GGsel message sent to buyer for order #{invoice_id} successfully')
            return True
        else:
            return False
    async def fetch_debates_chats(self, seller_id: Optional[int | str]=None, page_size: int=50, page: int=1, filter_new: int=0) -> Optional[List[Dict[str, Any]]]:
        res = await self._office_request(method='GET', path='/debates/v2/chats', seller_id=seller_id, params={'pageSize': page_size, 'page': page, 'filter_new': filter_new})
        if res is not None and res.status_code == 429:
            raise GGselRateLimited('GGsel: HTTP 429 on /debates/v2/chats')
        else:
            if res is None or res.status_code != 200:
                return None
            else:
                try:
                    data = res.json()
                except ValueError:
                    return
                items = data.get('items', []) if isinstance(data, dict) else data
                return [it for it in items or [] if isinstance(it, dict)]
    async def fetch_debate_messages(self, invoice_id: int | str, seller_id: Optional[int | str]=None) -> List[Dict[str, Any]]:
        clean_id = int(str(invoice_id).replace('gg-', '').replace('#', '').strip())
        res = await self._office_request(method='GET', path='/debates/v2', seller_id=seller_id, params={'id_i': clean_id})
        if res is not None and res.status_code == 429:
            raise GGselRateLimited(f'GGsel: HTTP 429 on /debates/v2 #{clean_id}')
        else:
            if res is None or res.status_code != 200:
                raise RuntimeError(f"GGsel: debate #{clean_id} not read (HTTP {(res.status_code if res else 'no answer')})")
            else:
                data = res.json()
                return data if isinstance(data, list) else []
    async def mark_debate_seen(self, invoice_id: int | str, seller_id: Optional[int | str]=None) -> bool:
        clean_id = int(str(invoice_id).replace('gg-', '').replace('#', '').strip())
        res = await self._office_request(method='POST', path='/debates/v2/seen', seller_id=seller_id, json={'id_i': clean_id})
        return bool(res and res.status_code in (200, 204))