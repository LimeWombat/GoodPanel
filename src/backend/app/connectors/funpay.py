# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/connectors/funpay.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import asyncio
import json
import logging
import re
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple, cast
from urllib.parse import urlencode
import httpx
from curl_cffi import requests
from app.connectors import funpay_auth_classifier as _fp_auth
from app.connectors import funpay_chat_parse, funpay_html_helpers, funpay_lot_scan, funpay_orders_parse, funpay_profile
from app.connectors.base import BaseMarketplaceConnector
from app.connectors.funpay_dates import _EN_DATE_RE
from app.connectors.funpay_dates import _EN_DATE_WORDS
from app.connectors.funpay_dates import _FUNPAY_DEFAULT_SENTINEL
from app.connectors.funpay_dates import _FUNPAY_NOTICE
from app.connectors.funpay_dates import _NOTICE_WORDS
from app.connectors.funpay_dates import MONTHS_RU
from app.connectors.funpay_dates import is_funpay_notice
from app.connectors.funpay_dates import parse_funpay_date
from app.connectors.funpay_parsers import _attr
from app.connectors.funpay_parsers import _attr_req
from app.connectors.funpay_parsers import _never_deactivate
from app.connectors.funpay_parsers import fast_soup
from app.connectors.funpay_parsers import form_values
from app.connectors.funpay_parsers import format_price
from app.connectors.funpay_parsers import parse_my_offer_ids
from app.connectors.funpay_parsers import parse_my_offers
from app.connectors.funpay_parsers import parse_offer_form
from app.connectors.funpay_parsers import parse_order_chat
from app.connectors.funpay_parsers import parse_order_page
from app.connectors.funpay_parsers import parse_reviews
from app.connectors.funpay_parsers import parse_transactions
from app.connectors.funpay_raise_state import write_raise_state
from app.connectors.funpay_schema import FUNPAY_SCHEMA_TTL_SECONDS
from app.connectors.funpay_schema import _funpay_node_schema_cache
from app.connectors.funpay_schema import auto_match_funpay_fields
from app.connectors.funpay_schema import get_funpay_all_games
from app.connectors.funpay_schema import get_funpay_node_schema
from app.connectors.funpay_schema import schema_cache_clear
from app.connectors.funpay_schema import schema_cache_get
from app.connectors.funpay_schema import schema_cache_put
from app.connectors.funpay_schema import smart_resolve_funpay_lot
from app.constants import FunPayNodes
from app.core.bounded_cache import set_bounded
logger = logging.getLogger(__name__)
OWN_LOT_PAYMENT_MSG_EN = 'Thank you for your purchase! The product is sent to this order chat. If the lot needs your details (ID, server, nickname), write them here. If anything is unclear, ask in this chat and the seller will answer as soon as possible.'
FUNPAY_SECRET_MAX_LEN = 140
AUTO_DELIVERY_PLACEHOLDER = 'Заказ принят. Бот пришлёт товар в этот чат, а если нужны ваши данные (ID, сервер), сначала спросит их. Продавец тоже отвечает здесь.'
import os
from app.services.cloner.regions import CYRILLIC_TO_LATIN, sanitize_funpay_en_text
DEFAULT_FUNPAY_MONITORED_NODES: List[str] = [FunPayNodes.OTHER_GAMES_STR, FunPayNodes.STEAM_KEYS_STR, '89', FunPayNodes.STEAM_ACCOUNTS_STR, '147', FunPayNodes.TELEGRAM_STARS_STR, FunPayNodes.TELEGRAM_PREMIUM_STR, FunPayNodes.STEAM_GIFTS_AND_CARDS_STR, '892', '451', '1905', '893', '1029', '941', '1991', '937', '1990', '1065', '889', '1637', '3478', '1037', '1587', '1001', '1047', '1058', '923', '1774', '1095', '1081', '870', '461', '323', '249', '23', '693', '746', '908', '1479', '2776', '1080']
from app.core.config import settings as _settings
_FUNPAY_NODES_CACHE_FILE = os.path.join(_settings.CACHE_DIR, 'funpay_nodes.json')
def get_persisted_funpay_nodes() -> set[str]:
    # irreducible cflow, using cdg fallback
    # ***<module>.get_persisted_funpay_nodes: Failure: Compilation Error
    if os.path.exists(_FUNPAY_NODES_CACHE_FILE):
        with open(_FUNPAY_NODES_CACHE_FILE, 'r', encoding='utf-8') as f:
            data = json.load(f)
            if isinstance(data, list):
                return {str(x).strip() for x in data if str(x).strip().isdigit()}
                    return set()
        return set()
                    except Exception as e:
                            logger.debug(f'Error loading persisted funpay nodes: {e}')
def save_persisted_funpay_nodes(nodes: set[str]) -> None:
    # irreducible cflow, using cdg fallback
    # ***<module>.save_persisted_funpay_nodes: Failure: Compilation Error
    existing = get_persisted_funpay_nodes()
    combined = sorted(list(existing | {str(x).strip() for x in nodes if str(x).strip().isdigit()}), key=int)
    os.makedirs(os.path.dirname(_FUNPAY_NODES_CACHE_FILE), exist_ok=True)
    with open(_FUNPAY_NODES_CACHE_FILE, 'w', encoding='utf-8') as f:
        json.dump(combined, f, indent=2)
                except Exception as e:
                        logger.debug(f'Error saving persisted funpay nodes: {e}')
                                pass
_DEFAULT_NODES_SCAN_FILE = os.path.join(_settings.CACHE_DIR, 'funpay_default_nodes_scan.json')
DEFAULT_NODES_SCAN_INTERVAL_SECONDS = 86400
def _default_nodes_due(user_id: Optional[str]) -> bool:
    try:
        with open(_DEFAULT_NODES_SCAN_FILE, 'r', encoding='utf-8') as f:
            data = json.load(f)
        last = float(data.get(str(user_id), 0.0))
    except Exception:
        return True
    return time.time() - last >= DEFAULT_NODES_SCAN_INTERVAL_SECONDS
def _mark_default_nodes_scanned(user_id: Optional[str]) -> None:
    # irreducible cflow, using cdg fallback
    # ***<module>._mark_default_nodes_scanned: Failure: Compilation Error
    try:
        with open(_DEFAULT_NODES_SCAN_FILE, 'r', encoding='utf-8') as f:
            data = json.load(f)
    except Exception:
        data = {}
    data[str(user_id)] = time.time()
    os.makedirs(os.path.dirname(_DEFAULT_NODES_SCAN_FILE), exist_ok=True)
    with open(_DEFAULT_NODES_SCAN_FILE, 'w', encoding='utf-8') as f:
        json.dump(data, f)
                except Exception as e:
                        logger.debug(f'Error saving funpay default scan time: {e}')
async def get_db_candidate_funpay_nodes() -> set[str]:
    # irreducible cflow, using cdg fallback
    # ***<module>.get_db_candidate_funpay_nodes: Failure: Compilation Error
    nodes = set()
        from sqlalchemy import distinct, select
        from app.db.session import async_session_maker
        from app.models.cloned_lot import ClonedLot
        from app.models.order import Order
        async with async_session_maker() as session:
            c_res = await session.execute(select(distinct(ClonedLot.custom_options)).where(ClonedLot.custom_options.isnot(None)))
            for raw_opt in c_res.scalars():
                if raw_opt:
                    try:
                        opts = json.loads(raw_opt) if isinstance(raw_opt, str) else raw_opt
                        if isinstance(opts, dict) and opts.get('funpay_node_id'):
                                nodes.add(str(opts['funpay_node_id']))
                    except Exception:
                        pass
                    else:
                        pass
            o_res = await session.execute(select(distinct(Order.subcategory)).where(Order.marketplace == 'funpay'))
            subcats = [s for s in o_res.scalars() if s and ',' in s]
            if subcats:
                games = await get_funpay_all_games()
                for sc in subcats:
                    parts = [p.strip() for p in sc.split(',', 1)]
                    if len(parts) == 2:
                        g_title, s_title = parts
                        for g in games:
                            if g['title'].lower() == g_title.lower():
                                for s in g.get('sections', []):
                                    if s['title'].lower() in s_title.lower() or s_title.lower() in s['title'].lower():
                                        nodes.add(str(s['node_id']))
                    return nodes
                        return nodes
            except Exception as e:
                    logger.debug(f'Error resolving DB candidate FunPay nodes: {e}')
RAISE_PAUSE_SECONDS = 3.0
RAISE_DEFAULT_COOLDOWN_SECONDS = 14400
RAISE_UNKNOWN_GAME_COOLDOWN_SECONDS = 3600
RAISE_STATE_FILE = 'funpay_raise_state.json'
class FunPayRaiseRateLimited(Exception):
    pass
class FunPayUnavailable(Exception):
    def __init__(self, message: str, rate_limited: bool=False):
        super().__init__(message)
        self.rate_limited = rate_limited
class FunPayThrottle:
    MIN_INTERVAL = 0.25
    BLOCK_SECONDS = 45.0
    _next_slot: Dict[str, float] = {}
    _blocked_until: Dict[str, float] = {}
    @staticmethod
    def key(proxy: Optional[str]) -> str:
        return proxy or 'direct'
    @classmethod
    async def pace(cls, key: str) -> None:
        now = time.monotonic()
        slot = max(now, cls._next_slot.get(key, 0.0))
        cls._next_slot[key] = slot + cls.MIN_INTERVAL
        if slot > now:
            await asyncio.sleep(slot - now)
    @classmethod
    def note_429(cls, key: str, retry_after: Optional[float]=None) -> None:
        wait = min(max(retry_after or cls.BLOCK_SECONDS, 5.0), 900.0)
        cls._blocked_until[key] = max(cls._blocked_until.get(key, 0.0), time.time() + wait)
    @classmethod
    def blocked_for(cls, key: str) -> float:
        return max(0.0, cls._blocked_until.get(key, 0.0) - time.time())
    @classmethod
    def blocked_until(cls, key: str) -> Optional[float]:
        until = cls._blocked_until.get(key, 0.0)
        return until if until > time.time() else None
    @classmethod
    def reset(cls) -> None:
        cls._next_slot.clear()
        cls._blocked_until.clear()
class _PacedSession:
    def __init__(self, inner: Any, key: str):
        self._inner = inner
        self._key = key
    async def _send(self, method: str, *args: Any, **kwargs: Any) -> Any:
        await FunPayThrottle.pace(self._key)
        res = await getattr(self._inner, method)(*args, **kwargs)
        if getattr(res, 'status_code', None) == 429:
            retry_after = None
            try:
                retry_after = float(res.headers.get('Retry-After'))
            except (TypeError, ValueError, AttributeError):
                retry_after = None
            FunPayThrottle.note_429(self._key, retry_after)
        return res
    async def get(self, *args: Any, **kwargs: Any) -> Any:
        return await self._send('get', *args, **kwargs)
    async def post(self, *args: Any, **kwargs: Any) -> Any:
        return await self._send('post', *args, **kwargs)
    def __getattr__(self, name: str) -> Any:
        return getattr(self._inner, name)
_WAIT_UNITS = ((('секунд', 'сек'), 1), (('минут', 'мин'), 60), (('час',), 3600))
def parse_raise_wait_seconds(msg: str) -> Optional[int]:
    import re as _re
    text = (msg or '').lower()
    if 'подожд' not in text:
        return
    else:
        m = _re.search('(\\d+)\\s*([а-я]+)', text)
        if m:
            num, unit = (int(m.group(1)), m.group(2))
        else:
            m = _re.search('подождите\\s+([а-я]+)', text)
            if not m:
                return
            else:
                num, unit = (1, m.group(1))
        for prefixes, mult in _WAIT_UNITS:
            if unit.startswith(prefixes):
                return num * mult
        return
class FunPayConnector(BaseMarketplaceConnector):
    # ***<module>.FunPayConnector: Failure: Different bytecode
    BASE_URL = 'https://funpay.com'
    def __init__(self, golden_key: str, proxy: Optional[str]=None, user_agent: Optional[str]=None):
        self.golden_key = golden_key.strip()
        self.proxy = proxy
        self.user_agent = user_agent or 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36'
        self.session = None
        self.user_id = None
        self.username = None
        self.csrf_token = None
        self.balance = 0.0
        self.currency = 'RUB'
        self.avatar_url = None
        self.active_sales_count = 0
        self.active_purchases_count = 0
        self.categories_map = {}
        self._is_running = False
    @property
    def _http(self) -> Any:
        if self.session is not None:
            return self.session
        else:
            return self._init_session()
    def _init_session(self) -> Any:
        if self.session is not None:
            return self.session
        else:
            cookies = {'golden_key': self.golden_key, 'cookie_prefs': '1', 'locale': 'ru', 'cy': 'rub'}
            headers = {'User-Agent': self.user_agent, 'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8', 'Accept-Language': 'ru-RU,ru;q=0.9,en-US;q=0.8,en;q=0.7', 'Referer': 'https://funpay.com/'}
            proxies = {'http': self.proxy, 'https': self.proxy} if self.proxy else None
            self.session = _PacedSession(requests.AsyncSession(cookies=cookies, headers=headers, proxies=proxies, impersonate='chrome120', timeout=25), FunPayThrottle.key(self.proxy))
            return self.session
    async def close(self) -> None:
        if self.session is not None:
            try:
                await self.session.close()
            except Exception as e:
                logger.debug(f'Error closing FunPayConnector AsyncSession: {e}')
            finally:
                self.session = None
    async def __aenter__(self) -> FunPayConnector:
        if not self.session:
            self._init_session()
        return self
    async def __aexit__(self, exc_type: Any, exc_val: Any, exc_tb: Any) -> None:
        await self.close()
    async def check_connection(self) -> Tuple[bool, str]:
        profile = await self.get_profile_and_balance()
        if profile.get('authenticated'):
            return (True, f"Авторизован как {profile.get('username')} (Баланс: {profile.get('balance')} {profile.get('currency')})")
        else:
            return (False, profile.get('error', 'Ошибка авторизации FunPay'))
    async def deliver_payload(self, external_order_id: str, payload_text: str) -> bool:
        return await self.deliver_order(external_order_id, payload_text)
    async def authenticate(self) -> bool:
        profile = await self.get_profile_and_balance()
        return bool(profile.get('authenticated', False))
    async def get_profile_and_balance(self) -> Dict[str, Any]:
        # irreducible cflow, using cdg fallback
        # ***<module>.FunPayConnector.get_profile_and_balance: Failure: Compilation Error
        if not self.session:
            self._init_session()
            res = None
            for attempt in range(2):
                        res = await self._http.get(self.BASE_URL, timeout=8.0)
                        if res.status_code == 200:
                            break
                            if res.status_code == 429:
                                logger.warning(f'FunPay 429 on homepage, backoff attempt {attempt + 1}/2...')
                                await asyncio.sleep(2.0 * (attempt + 1))
                                break
                    if not res or res.status_code != 200:
                        logger.error(f"FunPay profile request returned status {(res.status_code if res else 'None')}", exc_info=True)
                        return {'authenticated': False, 'auth': 'unknown', 'error': f"HTTP {(res.status_code if res else 'None')}"}
                        home = await asyncio.to_thread(funpay_profile.parse_home, res.text)
                        if (unauth := _fp_auth.profile_unauth_result(res, home)):
                            return unauth
                            if 'app_user_id' in home:
                                self.user_id = home['app_user_id']
                                self.csrf_token = home['app_csrf'] or self.csrf_token
                            if 'link_name' in home:
                                self.username = home['link_name']
                                if not self.user_id or self.user_id == '0':
                                    href = home['link_href']
                                    if '/users/' in href:
                                        self.user_id = href.rstrip('/').split('/')[(-1)]
                            if 'meta_csrf' in home:
                                self.csrf_token = home['meta_csrf']
                            if 'currency' in home:
                                self.currency = home['currency']
                            if 'balance' in home:
                                self.balance = home['balance']
                            if 'active_sales_count' in home:
                                self.active_sales_count = home['active_sales_count']
                            if 'avatar_url' in home:
                                self.avatar_url = home['avatar_url']
                            if self.user_id and self.user_id != '0' and (self.user_id != 'unknown'):
                                        try:
                                            prof_res = await self._http.get(f'{self.BASE_URL}/users/{self.user_id}/')
                                            if prof_res.status_code == 200:
                                                prof = await asyncio.to_thread(funpay_profile.parse_public_profile, prof_res.text)
                                                self.username = prof.get('username') or self.username
                                                self.avatar_url = prof.get('avatar_url') or self.avatar_url
                                        except Exception as e:
                                            logger.debug(f'Could not scrape public profile: {e}')
                            if self.avatar_url:
                                if self.avatar_url.startswith('//'):
                                    self.avatar_url = 'https:' + self.avatar_url
                                else:
                                    if self.avatar_url.startswith('/'):
                                        self.avatar_url = 'https://funpay.com' + self.avatar_url
                            logger.info(f'FunPay authenticated as \'{self.username}\' (ID: {self.user_id}) | Balance: {self.balance} {self.currency} | Avatar: {self.avatar_url}')
                            return {'authenticated': True, 'auth': 'logged_in', 'username': self.username or f'User_{self.user_id}', 'user_id': self.user_id, 'balance': self.balance, 'currency': self.currency, 'active_orders_count': self.active_sales_count, 'avatar_url': self.avatar_url, 'csrf_token': self.csrf_token}
                                except Exception as req_err:
                                        logger.warning(f'FunPay profile request attempt {attempt + 1} note: {req_err}')
                                        if attempt == 0:
                                            await asyncio.sleep(1.0)
                        except Exception as e:
                                logger.error(f'Error extracting FunPay profile: {e}', exc_info=True)
                                return {'authenticated': False, 'auth': 'unknown', 'error': str(e)}
    async def fetch_all_orders(self, max_pages: int=10, limit: int=500) -> List[Dict[str, Any]]:
        # irreducible cflow, using cdg fallback
        # ***<module>.FunPayConnector.fetch_all_orders: Failure: Compilation Error
        if not self.session:
            self._init_session()
        all_orders = []
        seen_order_ids = set()
        next_order_continue = None
        page = 1
        while page <= max_pages and len(all_orders) < limit:
                headers = {}
                if next_order_continue:
                    headers['Content-Type'] = 'application/x-www-form-urlencoded'
                    payload = {'continue': next_order_continue}
                    res = await self._http.post(f'{self.BASE_URL}/orders/trade', data=payload, headers=headers)
                else:
                    res = await self._http.get(f'{self.BASE_URL}/orders/trade')
                if res.status_code != 200:
                    logger.warning(f'Failed to fetch trade orders page {page}: HTTP {res.status_code}')
                    if page == 1:
                        raise FunPayUnavailable(f'FunPay orders page: HTTP {res.status_code}', rate_limited=res.status_code == 429)
                        break
                    page_orders, next_val, has_rows = await asyncio.to_thread(funpay_orders_parse.parse_orders_page, res.text, self.currency)
                    if not has_rows:
                        break
                        page_new_orders = 0
                        for order in page_orders:
                            if order['id'] in seen_order_ids:
                                continue
                            else:
                                seen_order_ids.add(order['id'])
                                page_new_orders += 1
                                all_orders.append(order)
                        if not next_val or page_new_orders == 0 or next_val == next_order_continue:
                                break
                                next_order_continue = next_val
                                page += 1
                                await asyncio.sleep(0.3)
                logger.info(f'Fetched {len(all_orders)} FunPay orders across {page} pages')
                return all_orders
                    except FunPayUnavailable:
                        raise
                        except Exception as e:
                                logger.error(f'Error fetching FunPay orders page {page}: {e}', exc_info=True)
                                if page == 1:
                                    raise FunPayUnavailable(f'FunPay orders page: {e}') from e
    async def fetch_order_details(self, order_id: str) -> Dict[str, Any]:
        # irreducible cflow, using cdg fallback
        # ***<module>.FunPayConnector.fetch_order_details: Failure: Compilation Error
        if not self.session:
            self._init_session()
        clean_id = str(order_id).strip().lstrip('#')
            res = await self._http.get(f'{self.BASE_URL}/orders/{clean_id}/')
            if res.status_code != 200:
                return {}
                return await asyncio.to_thread(funpay_html_helpers.parse_order_details_html, res.text, clean_id, self.currency or 'RUB')
                    except Exception as e:
                            logger.error(f'Error fetching FunPay order details for #{order_id}: {e}', exc_info=True)
                            return {}
    async def fetch_chats_list(self) -> List[Dict[str, Any]]:
        # irreducible cflow, using cdg fallback
        # ***<module>.FunPayConnector.fetch_chats_list: Failure: Compilation Error
        if not self.session:
            self._init_session()
            res = await self._http.get(f'{self.BASE_URL}/chat/')
            if res.status_code != 200:
                logger.warning(f'Failed to fetch FunPay chat list: HTTP {res.status_code}')
                return []
                uname, uid, chats = await asyncio.to_thread(funpay_chat_parse.parse_chats_list_html, res.text, self.BASE_URL)
                if not self.username and uname:
                        self.username = uname
                if not self.user_id and uid:
                        self.user_id = uid
                return chats
                    except Exception as e:
                            logger.error(f'Error fetching FunPay chats list: {e}', exc_info=True)
                            return []
    async def fetch_chat_history(self, node_id: str | int) -> List[Dict[str, Any]]:
        # irreducible cflow, using cdg fallback
        # ***<module>.FunPayConnector.fetch_chat_history: Failure: Compilation Error
        if not self.session:
            self._init_session()
        clean_node = str(node_id).strip()
            headers = {'Accept': 'application/json, text/javascript, */*; q=0.01', 'X-Requested-With': 'XMLHttpRequest'}
            res = await self._http.get(f'{self.BASE_URL}/chat/history?node={clean_node}&last_message=9999999999', headers=headers)
            if res.status_code == 200:
                data = res.json()
                raw_messages = data.get('chat', {}).get('messages', [])
                if raw_messages:
                    return await asyncio.to_thread(funpay_chat_parse.parse_chat_history_json_items, raw_messages, (self.username or '').lower(), str(self.user_id) if self.user_id else '')
                                    if FunPayThrottle.blocked_for(FunPayThrottle.key(self.proxy)) > 0:
                                        return []
                                        res = await self._http.get(f'{self.BASE_URL}/chat/?node={clean_node}')
                                        if res.status_code != 200:
                                            logger.warning(f'Failed to fetch FunPay chat history for node #{clean_node}: HTTP {res.status_code}')
                                            return []
                                            return await asyncio.to_thread(funpay_chat_parse.parse_chat_history_html, res.text, (self.username or '').lower())
                    except Exception as api_err:
                            logger.debug(f'[FunPay] chat/history JSON failed for #{clean_node}: {api_err}, trying HTML fallback')
                                                except Exception as e:
                                                        logger.error(f'Error fetching FunPay chat history for #{clean_node}: {e}', exc_info=True)
                                                        return []
    async def _load_chat_page_meta(self, node_id: str | int) -> bool:
        # irreducible cflow, using cdg fallback
        # ***<module>.FunPayConnector._load_chat_page_meta: Failure: Compilation Error
        if not self.session:
            self._init_session()
        clean_node = str(node_id).strip()
            res = await self._http.get(f'{self.BASE_URL}/chat/?node={clean_node}')
            if res.status_code != 200:
                logger.warning(f'FunPay chat page HTTP {res.status_code} for node #{clean_node}')
                    return False
                node_name, node_tag, app_data = await asyncio.to_thread(funpay_chat_parse.parse_chat_page_meta_html, res.text)
                if node_name or node_tag:
                    if not hasattr(self, '_chat_nodes_meta'):
                        self._chat_nodes_meta = {}
                    self._chat_nodes_meta[clean_node] = {'name': node_name, 'tag': node_tag}
                if app_data.get('csrf-token'):
                    self.csrf_token = app_data.get('csrf-token')
                if app_data.get('userId'):
                    self.user_id = app_data.get('userId')
                    return True
                    except Exception as e:
                            logger.warning(f'Failed to load FunPay chat page for node #{clean_node}: {e}')
                                return False
    async def mark_chat_read(self, node_id: str | int) -> bool:
        return await self._load_chat_page_meta(node_id)
    async def send_chat_message(self, node_id: str | int, content: str, image_id: Optional[int]=None) -> bool:
        # irreducible cflow, using cdg fallback
        # ***<module>.FunPayConnector.send_chat_message: Failure: Compilation Error
        if not self.session:
            self._init_session()
        clean_node = str(node_id).strip()
        node_meta = getattr(self, '_chat_nodes_meta', {}).get(clean_node, {})
        node_name = node_meta.get('name')
        node_tag = node_meta.get('tag')
        csrf = self.csrf_token
        if not node_name or not csrf:
            await self._load_chat_page_meta(clean_node)
            node_meta = getattr(self, '_chat_nodes_meta', {}).get(clean_node, {})
            node_name = node_meta.get('name')
            node_tag = node_meta.get('tag')
            csrf = self.csrf_token
        if not node_name:
            node_name = clean_node
        headers = {'Accept': 'application/json, text/javascript, */*; q=0.01', 'Content-Type': 'application/x-www-form-urlencoded; charset=UTF-8', 'X-Requested-With': 'XMLHttpRequest'}
        req_obj = {'action': 'chat_message', 'data': {'node': node_name, 'last_message': 0, 'content': content}}
        if image_id is not None:
            req_obj['data']['image_id'] = str(image_id)
        post_data = {'objects': json.dumps([{'type': 'chat_node', 'id': node_name, 'tag': node_tag or '00000000', 'data': False}]), 'request': json.dumps(req_obj), 'csrf_token': csrf or self.csrf_token or ''}
            r = await self._http.post(f'{self.BASE_URL}/runner/', data=post_data, headers=headers)
            if r.status_code == 200:
                resp_json = r.json()
                resp = resp_json.get('response') or {}
                if isinstance(resp, dict) and resp.get('error'):
                    logger.warning(f"FunPay runner error sending to #{clean_node}: {resp.get('error')}")
                        return False
                    logger.info(f'FunPay message sent to node #{clean_node} ({node_name}) successfully')
                        return True
                logger.warning(f'FunPay runner returned status {r.status_code}: {r.text[:200]}')
                    return False
                    except Exception as e:
                            logger.error(f'Error sending FunPay message to node #{clean_node}: {e}', exc_info=True)
                                return False
    async def poll_runner(self, objects: Optional[List[Dict[str, Any]]]=None, timeout: int=25) -> Dict[str, Any]:
        # irreducible cflow, using cdg fallback
        # ***<module>.FunPayConnector.poll_runner: Failure: Compilation Error
        if not self.session:
            self._init_session()
        if not self.csrf_token:
            await self._load_chat_page_meta(0)
        if objects is None:
            objects = [{'type': 'chat_bookmarks', 'id': self.user_id or '0', 'data': False}, {'type': 'orders_counters', 'id': self.user_id or '0', 'data': False}]
        headers = {'Accept': 'application/json, text/javascript, */*; q=0.01', 'Content-Type': 'application/x-www-form-urlencoded; charset=UTF-8', 'X-Requested-With': 'XMLHttpRequest'}
        post_data = {'objects': json.dumps(objects), 'request': 'false', 'csrf_token': self.csrf_token or ''}
            r = await self._http.post(f'{self.BASE_URL}/runner/', data=post_data, headers=headers, timeout=timeout)
            if r.status_code == 200:
                data = r.json() if callable(r.json) else r.json
                if asyncio.iscoroutine(data):
                    data = await data
                return data if isinstance(data, dict) else {'objects': []}
                if r.status_code in (401, 403):
                    return _fp_auth.runner_auth_error_result(r)
                    if r.status_code == 429:
                        logger.warning('FunPay runner rate limited (HTTP 429)')
                        return {'error': 'rate_limited', 'status_code': 429, 'objects': []}
                        logger.debug(f'FunPay runner HTTP {r.status_code}')
                        return {'error': 'http', 'status_code': r.status_code, 'objects': []}
                        except Exception as e:
                                logger.debug(f'FunPay runner poll note: {e}')
                                return {'error': 'connection', 'detail': str(e)[:200], 'objects': []}
    async def fetch_buyer_looking(self, buyer_user_id: str | int) -> Optional[Dict[str, str]]:
        resp = await self.poll_runner(objects=[{'type': 'c-p-u', 'id': str(buyer_user_id), 'tag': '00000000', 'data': False}], timeout=10)
        for obj in resp.get('objects') or []:
            if obj.get('type') != 'c-p-u' or not isinstance(obj.get('data'), dict):
                continue
            else:
                markup = (obj['data'].get('html') or {}).get('desktop') or ''
                hit = await asyncio.to_thread(funpay_chat_parse.parse_buyer_looking_html, markup)
                if hit:
                    return hit
    async def fetch_node_trade_lots(self, node_id: str | int, strict: bool=False) -> List[Dict[str, Any]]:
        return await funpay_lot_scan.fetch_trade_page(self, node_id, strict)
    async def fetch_my_lots(self, node_ids: Optional[List[str | int]]=None, include_inactive: bool=True) -> List[Dict[str, Any]]:
        if not self.user_id or self.user_id in ('unknown', '0'):
            await self.get_profile_and_balance()
        if not self.session:
            self._init_session()
        profile_lots = []
        discovered_nodes = set()
        throttle_key = FunPayThrottle.key(self.proxy)
        user_known = bool(self.user_id and self.user_id not in ('unknown', '0'))
        if not node_ids and (not user_known):
            raise FunPayUnavailable('FunPay: профиль не прочитан', rate_limited=FunPayThrottle.blocked_for(throttle_key) > 0)
        else:
            if user_known and (not node_ids):
                    profile_lots, discovered_nodes = await funpay_lot_scan.read_profile(self)
            if not include_inactive and (not node_ids):
                return profile_lots
            else:
                if node_ids:
                    candidate_nodes = {str(nid).strip() for nid in node_ids if str(nid).strip().isdigit()}
                    profile_lots = [p for p in profile_lots if str(p.get('node_id') or '') in candidate_nodes]
                else:
                    candidate_nodes = await funpay_lot_scan.candidate_nodes(self, discovered_nodes)
                sem = asyncio.Semaphore(3)
                async def _fetch_node(nid: str) -> List[Dict[str, Any]]:
                    # irreducible cflow, using cdg fallback
                    async with sem:
                        if FunPayThrottle.blocked_for(throttle_key) > 0:
                            raise FunPayUnavailable('FunPay ограничил запросы', rate_limited=True)
                        else:
                            return await self.fetch_node_trade_lots(nid)
                ordered_nodes = sorted(candidate_nodes, key=lambda n: (n not in discovered_nodes, n))
                trade_results = await asyncio.gather(*(_fetch_node(nid) for nid in ordered_nodes), return_exceptions=True)
                failed = [r for r in trade_results if isinstance(r, FunPayUnavailable)]
                if failed:
                    raise FunPayUnavailable(str(failed[0]), rate_limited=any((f.rate_limited for f in failed)))
                else:
                    pages = [r for r in trade_results if isinstance(r, list)]
                    funpay_lot_scan.remember_sections(pages)
                    if not node_ids and candidate_nodes >= set(DEFAULT_FUNPAY_MONITORED_NODES):
                            _mark_default_nodes_scanned(self.user_id)
                    merged_lots = funpay_lot_scan.merge_lots(profile_lots, pages)
                    logger.info(f"FunPay lot scan complete: {len(merged_lots)} total lots found across {len(candidate_nodes)} checked nodes ({sum((1 for l in merged_lots if l.get('is_active')))} active, {sum((1 for l in merged_lots if not l.get('is_active')))} paused)")
                    return merged_lots
    _raise_game_ids: Dict[str, str] = {}
    _raise_blocked_until: Dict[str, float] = {}
    _raise_state_loaded: bool = False
    @classmethod
    def _raise_state_path(cls) -> Path:
        from app.core.config import settings
        return Path(settings.DATA_DIR) / RAISE_STATE_FILE
    @classmethod
    def _load_raise_state(cls) -> None:
        if cls._raise_state_loaded:
            return
        else:
            cls._raise_state_loaded = True
            try:
                raw = json.loads(cls._raise_state_path().read_text(encoding='utf-8'))
            except FileNotFoundError:
                return
            except (OSError, ValueError) as e:
                logger.warning(f'FunPay raise state unreadable, starting fresh: {e}')
                return None
            now = time.time()
            for nid, gid in (raw.get('game_ids') or {}).items():
                cls._raise_game_ids.setdefault(str(nid), str(gid))
            for nid, until in (raw.get('blocked_until') or {}).items():
                if float(until) > now:
                    cls._raise_blocked_until[str(nid)] = max(float(until), cls._raise_blocked_until.get(str(nid), 0.0))
    @classmethod
    async def _save_raise_state(cls) -> None:
        now = time.time()
        state = {'game_ids': dict(cls._raise_game_ids), 'blocked_until': {n: u for n, u in cls._raise_blocked_until.items() if u > now}}
        await asyncio.to_thread(write_raise_state, cls._raise_state_path(), state)
    async def resolve_raise_game_id(self, node_id: str) -> Optional[str]:
        FunPayConnector._load_raise_state()
        cached = FunPayConnector._raise_game_ids.get(str(node_id))
        if cached:
            return cached
        else:
            if not self.session:
                self._init_session()
            res = await self._http.get(f'{self.BASE_URL}/lots/{node_id}/trade')
            if res.status_code == 429:
                raise FunPayRaiseRateLimited(f'FunPay trade page {node_id}: HTTP 429')
            else:
                if res.status_code != 200:
                    logger.warning(f'FunPay trade page {node_id}: HTTP {res.status_code}')
                    return
                else:
                    html_text = res.text or ''
                    m = re.search('<[^>]*js-lot-raise[^>]*>', html_text)
                    g = re.search('data-game=\"(\\d+)\"', m.group(0)) if m else None
                    if not g:
                        g = re.search('data-game=\"(\\d+)\"', html_text)
                    if not g:
                        return
                    else:
                        FunPayConnector._raise_game_ids[str(node_id)] = g.group(1)
                        await FunPayConnector._save_raise_state()
                        return g.group(1)
    async def raise_node(self, category_id: str, node_ids: Optional[List[str]]=None) -> Dict[str, Any]:
        # irreducible cflow, using cdg fallback
        # ***<module>.FunPayConnector.raise_node: Failure: Compilation Error
        if not self.session:
            self._init_session()
        nodes = [str(n) for n in node_ids or [category_id]]
            headers = {'Accept': '*/*', 'Content-Type': 'application/x-www-form-urlencoded; charset=UTF-8', 'X-Requested-With': 'XMLHttpRequest'}
            if self.csrf_token:
                headers['X-CSRF-Token'] = self.csrf_token
            game_id = await self.resolve_raise_game_id(str(category_id))
            if not game_id:
                return {'ok': False, 'msg': 'не найден id игры для раздела', 'wait_seconds': None}
                body = urlencode([('game_id', game_id), ('node_id', str(category_id))] + [('node_ids[]', n) for n in nodes])
                res = await self._http.post(f'{self.BASE_URL}/lots/raise', data=body, headers=headers)
                if res.status_code != 200:
                    logger.warning(f'FunPay raise failed: HTTP {res.status_code}')
                    return {'ok': False, 'msg': 'FunPay: слишком много запросов (429)' if res.status_code == 429 else f'HTTP {res.status_code}', 'wait_seconds': None, 'rate_limited': res.status_code == 429}
                    try:
                        payload = res.json()
                    except Exception:
                        payload = {}
                    if not isinstance(payload, dict):
                        payload = {}
                    msg = str(payload.get('msg') or '').strip()
                    if payload.get('modal'):
                        found = re.findall('<input[^>]*type=\"checkbox\"[^>]*value=\"(\\d+)\"', str(payload['modal']))
                        logger.info(f'FunPay raise of game {game_id} asks for its sections: {found}')
                        return {'ok': False, 'msg': 'FunPay просит выбрать разделы', 'wait_seconds': None, 'modal_nodes': found}
                        if payload.get('error'):
                            wait = parse_raise_wait_seconds(msg)
                            logger.info(f"FunPay raise rejected for game {game_id} sections {nodes}: {msg or payload.get('error')}")
                            return {'ok': False, 'msg': msg or 'FunPay отклонил поднятие', 'wait_seconds': wait}
                            try:
                                next_in = int(payload.get('wait') or 0) or RAISE_DEFAULT_COOLDOWN_SECONDS
                            except (TypeError, ValueError):
                                next_in = RAISE_DEFAULT_COOLDOWN_SECONDS
                            logger.info(f'FunPay lots raised for game {game_id} sections {nodes}')
                            return {'ok': True, 'msg': msg, 'wait_seconds': None, 'next_in': next_in}
                    except FunPayRaiseRateLimited:
                        return {'ok': False, 'msg': 'FunPay: слишком много запросов (429)', 'wait_seconds': None, 'rate_limited': True}
                        except Exception as e:
                                logger.error(f'Error raising FunPay lots: {e}', exc_info=True)
                                return {'ok': False, 'msg': str(e), 'wait_seconds': None}
    async def raise_lots(self, category_id: str) -> bool:
        return bool((await self.raise_node(category_id))['ok'])
    async def raise_all_lots(self) -> Dict[str, Any]:
        # irreducible cflow, using cdg fallback
        # ***<module>.FunPayConnector.raise_all_lots: Failure: Compilation Error
        FunPayConnector._load_raise_state()
            lots = await self.fetch_my_lots(include_inactive=False)
                node_ids = sorted({str(l['node_id']) for l in lots if l.get('node_id') and l.get('is_active', True)})
                success_count = 0
                errors = []
                waits = []
                rate_limited = False
                blocked = FunPayConnector._raise_blocked_until
                now = time.time()
                waiting = [nid for nid in node_ids if blocked.get(nid, 0) > now]
                for nid in waiting:
                    waits.append(int(blocked[nid] - now))
                to_raise = [nid for nid in node_ids if nid not in waiting]
                groups = {}
                looked_up = 0
                for nid in to_raise:
                        if nid not in FunPayConnector._raise_game_ids:
                            if looked_up:
                                await asyncio.sleep(RAISE_PAUSE_SECONDS)
                            looked_up += 1
                            gid = await self.resolve_raise_game_id(nid)
                                if not gid:
                                    errors.append(f'{nid}: не найден id игры для раздела')
                                    blocked[nid] = time.time() + RAISE_UNKNOWN_GAME_COOLDOWN_SECONDS
                                else:
                                    groups.setdefault(gid, []).append(nid)
                        called = 0
                        for nodes in groups.values():
                            if called:
                                await asyncio.sleep(RAISE_PAUSE_SECONDS)
                            called += 1
                            r = await self.raise_node(nodes[0], node_ids=nodes)
                            if r.get('modal_nodes'):
                                nodes = sorted(set(nodes) | set(r['modal_nodes']))
                                await asyncio.sleep(RAISE_PAUSE_SECONDS)
                                r = await self.raise_node(nodes[0], node_ids=nodes)
                            ours = [n for n in nodes if n in to_raise]
                            if r['ok']:
                                success_count += len(ours)
                                until = time.time() + int(r.get('next_in') or RAISE_DEFAULT_COOLDOWN_SECONDS)
                                for n in nodes:
                                    blocked[n] = until
                            else:
                                if r.get('msg'):
                                    errors.append(f"{','.join(nodes)}: {r['msg']}")
                                if r.get('wait_seconds'):
                                    waits.append(int(r['wait_seconds']))
                                    until = time.time() + int(r['wait_seconds'])
                                    for n in nodes:
                                        blocked[n] = until
                                if r.get('rate_limited'):
                                    rate_limited = True
                                    break
                        await FunPayConnector._save_raise_state()
                        return {'total_categories': len(node_ids), 'skipped_waiting': len(waiting), 'raised': success_count, 'errors': errors[:10], 'wait_seconds': min(waits) if waits else None, 'rate_limited': rate_limited}
                except FunPayUnavailable as e:
                        logger.warning(f'FunPay raise: {e}')
                        return {'total_categories': 0, 'skipped_waiting': 0, 'raised': 0, 'errors': [str(e)], 'wait_seconds': None, 'rate_limited': True}
                                except FunPayRaiseRateLimited as e:
                                        logger.warning(f'{e}; the remaining sections wait for the next run')
                                        errors.append('FunPay: слишком много запросов (429)')
                                        await FunPayConnector._save_raise_state()
                                        return {'total_categories': len(node_ids), 'skipped_waiting': len(waiting), 'raised': 0, 'errors': errors[:10], 'wait_seconds': min(waits) if waits else None, 'rate_limited': True}
    async def order_chat_node(self, order_id: str) -> Optional[str]:
        if not self.session:
            self._init_session()
        clean_id = str(order_id).strip().lstrip('#')
        try:
            res = await self._http.get(f'{self.BASE_URL}/orders/{clean_id}/')
        except Exception as e:
            logger.warning(f'FunPay order page #{clean_id} failed: {e}')
            return
        if res.status_code != 200:
            logger.warning(f'FunPay order page HTTP {res.status_code} for #{clean_id}')
            return
        else:
            chat = await asyncio.to_thread(parse_order_chat, res.text)
            if not chat:
                logger.warning(f'FunPay order page #{clean_id} has no chat block')
                return
            else:
                if not hasattr(self, '_chat_nodes_meta'):
                    self._chat_nodes_meta = {}
                self._chat_nodes_meta[chat['id']] = {'name': chat['name'], 'tag': chat['tag']}
                return chat['id']
    async def deliver_order(self, order_id: str, payload_message: str) -> bool:
        for attempt in range(3):
            node = await self.order_chat_node(order_id)
            if node and await self.send_chat_message(node_id=node, content=payload_message):
                return True
            else:
                if attempt < 2:
                    await asyncio.sleep(1.5 * (attempt + 1))
        return False
    async def fetch_reviews_page(self, continue_token: Optional[str]=None) -> Tuple[List[Dict[str, Any]], Optional[str]]:
        prof = await self.get_profile_and_balance() if not self.user_id or self.user_id in ('unknown', '0') else {}
        if not self.user_id or self.user_id in ('unknown', '0'):
            raise _fp_auth.reviews_user_id_error(prof)
        else:
            if not self.session:
                self._init_session()
            for attempt in range(3):
                if continue_token:
                    res = await self._http.post(f'{self.BASE_URL}/users/reviews', data=cast(Dict[str, str], {'user_id': self.user_id, 'continue': continue_token, 'filter': ''}), headers={'Accept': '*/*', 'Content-Type': 'application/x-www-form-urlencoded; charset=UTF-8', 'X-Requested-With': 'XMLHttpRequest'})
                else:
                    res = await self._http.get(f'{self.BASE_URL}/users/{self.user_id}/')
                if res.status_code != 429:
                    break
                else:
                    await asyncio.sleep(2.0 * (attempt + 1))
            if res.status_code == 429:
                raise RuntimeError('FunPay просит подождать (слишком много запросов) — отзывы прочитаются при следующем обновлении')
            else:
                if res.status_code != 200:
                    raise RuntimeError(f'FunPay не отдал отзывы (код {res.status_code})')
                else:
                    html = res.text
                    if html.lstrip().startswith('{'):
                        try:
                            html = res.json().get('content') or ''
                        except Exception:
                            pass
                    return await asyncio.to_thread(parse_reviews, html)
    async def fetch_transactions_page(self, continue_token: Optional[str]=None) -> Dict[str, Any]:
        if not self.session:
            self._init_session()
        if continue_token and (not self.user_id or self.user_id in ('unknown', '0')):
                await self.get_profile_and_balance()
        for attempt in range(3):
            if continue_token:
                res = await self._http.post(f'{self.BASE_URL}/users/transactions', data=cast(Dict[str, str], {'user_id': self.user_id, 'continue': continue_token, 'filter': ''}), headers={'Accept': '*/*', 'Content-Type': 'application/x-www-form-urlencoded; charset=UTF-8', 'X-Requested-With': 'XMLHttpRequest'})
            else:
                res = await self._http.get(f'{self.BASE_URL}/account/balance')
            if res.status_code != 429:
                break
            else:
                await asyncio.sleep(2.0 * (attempt + 1))
        if res.status_code != 200:
            raise RuntimeError(f'FunPay финансы: HTTP {res.status_code}')
        else:
            if not continue_token and 'tc-finance' not in res.text:
                raise _fp_auth.transactions_page_error(res)
            else:
                page = await asyncio.to_thread(parse_transactions, res.text)
                if not continue_token:
                    m = re.search('name=\"user_id\" value=\"(\\d+)\"', res.text)
                    if m:
                        self.user_id = m.group(1)
                return page
    async def _review_post(self, path: str, data: Dict[str, Any]) -> Dict[str, Any]:
        if not self.csrf_token or not self.user_id or self.user_id in ('unknown', '0'):
            await self.get_profile_and_balance()
        if not self.session:
            self._init_session()
        payload = {**data, 'authorId': self.user_id, 'csrf_token': self.csrf_token or ''}
        res = await self._http.post(f'{self.BASE_URL}{path}', data=payload, headers={'Accept': 'application/json, text/javascript, */*; q=0.01', 'Content-Type': 'application/x-www-form-urlencoded; charset=UTF-8', 'X-Requested-With': 'XMLHttpRequest'})
        if res.status_code != 200:
            raise RuntimeError(f'FunPay: HTTP {res.status_code}')
        else:
            body = res.json()
            if body.get('error'):
                raise RuntimeError(f"FunPay: {body.get('msg') or 'ошибка'}")
            else:
                return cast(Dict[str, Any], body)
    async def answer_review(self, order_id: str, text: str) -> Optional[str]:
        body = await self._review_post('/orders/review', {'orderId': order_id, 'text': text.strip(), 'rating': ''})
        reviews, _ = await asyncio.to_thread(parse_reviews, body.get('content') or '')
        return reviews[0].get('answer') if reviews else None
    async def delete_review_answer(self, order_id: str) -> None:
        await self._review_post('/orders/reviewDelete', {'orderId': order_id})
    async def refund_order(self, order_id: str) -> None:
        if not self.csrf_token:
            await self.get_profile_and_balance()
        if not self.session:
            self._init_session()
        res = await self._http.post(f'{self.BASE_URL}/orders/refund', data={'csrf_token': self.csrf_token or '', 'id': order_id}, headers={'Accept': 'application/json, text/javascript, */*; q=0.01', 'Content-Type': 'application/x-www-form-urlencoded; charset=UTF-8', 'X-Requested-With': 'XMLHttpRequest'})
        if res.status_code != 200:
            raise RuntimeError(f'FunPay: HTTP {res.status_code}')
        else:
            try:
                body = res.json()
            except Exception:
                body = {}
            if isinstance(body, dict) and body.get('error'):
                    raise RuntimeError(f"FunPay: {body.get('msg') or 'возврат не выполнен'}")
    _funpay_image_upload_cache: Dict[str, str] = {}
    _IMAGE_CACHE_MAX = 500
    @staticmethod
    def _remember_uploaded_image(key: str, file_id: str) -> None:
        set_bounded(FunPayConnector._funpay_image_upload_cache, key, file_id, FunPayConnector._IMAGE_CACHE_MAX)
    def _upload_image_sync(self, image_source: str, endpoint: str='addOfferImage') -> Optional[str]:
        # irreducible cflow, using cdg fallback
        # ***<module>.FunPayConnector._upload_image_sync: Failure: Compilation Error
        if not image_source or not str(image_source).strip():
            return None
        else:
            src = str(image_source).strip()
            if f'{endpoint}:{src}' in FunPayConnector._funpay_image_upload_cache:
                cached_id = FunPayConnector._funpay_image_upload_cache[f'{endpoint}:{src}']
                logger.info(f'Using cached FunPay image fileId: {cached_id}')
                return cached_id
            else:
                img_bytes = None
                content_type, filename = ('image/jpeg', 'image.jpg')
        if '/static/' in src or src.startswith('/static/'):
            from app.core.config import settings
            clean_rel = src.split('/static/')[(-1)]
            local_candidate = os.path.join(settings.UPLOADS_DIR, clean_rel)
            if os.path.exists(local_candidate):
                src = local_candidate
        if src.startswith('data:image'):
            import base64
            header, b64data = src.split(',', 1) if ',' in src else ('', src)
            if 'image/png' in header:
                content_type = 'image/png'
                filename = 'cover.png'
            else:
                if 'image/webp' in header:
                    content_type = 'image/webp'
                    filename = 'cover.webp'
            img_bytes = base64.b64decode(b64data)
        else:
            if os.path.exists(src):
                ext = os.path.splitext(src)[1].lower()
                if ext == '.png':
                    content_type = 'image/png'
                    filename = 'image.png'
                else:
                    if ext in ['.webp', '.webm']:
                        content_type = 'image/webp'
                        filename = 'image.webp'
                    else:
                        content_type = 'image/jpeg'
                        filename = 'image.jpg'
                with open(src, 'rb') as f:
                    img_bytes = f.read()
            else:
                if src.startswith('http://') or src.startswith('https://'):
                    with httpx.Client(timeout=10.0, follow_redirects=True, proxy=self.proxy or None) as dl_client:
                        r = dl_client.get(src)
                        if r.status_code == 200 and r.content:
                                img_bytes = r.content
                                ct = r.headers.get('content-type', '').lower()
                                if 'png' in ct:
                                    content_type = 'image/png'
                                    filename = 'cover.png'
                                else:
                                    if 'webp' in ct:
                                        content_type = 'image/webp'
                                        filename = 'cover.webp'
        if not img_bytes:
            logger.warning(f'Could not retrieve image bytes from source: {src[:80]}')
            return
        else:
            cookies = {'golden_key': self.golden_key, 'cy': 'rub', 'locale': 'ru'}
            headers = {'User-Agent': self.user_agent, 'X-Requested-With': 'XMLHttpRequest', 'Accept': 'application/json, text/javascript, */*; q=0.01'}
            files = {'file': (filename, img_bytes, content_type)}
            with httpx.Client(cookies=cookies, headers=headers, timeout=15.0, proxy=self.proxy or None) as up_client:
                pass
            up_resp = up_client.post(f'{self.BASE_URL}/file/{endpoint}', files=files)
            if up_resp.status_code == 200:
                data = up_resp.json()
                file_id = data.get('fileId')
                if file_id:
                    fid_str = str(file_id)
                    FunPayConnector._remember_uploaded_image(f'{endpoint}:{image_source.strip()}', fid_str)
                    logger.info(f'Successfully uploaded image to FunPay: fileId={fid_str}')
                    return fid_str
                    logger.warning(f'FunPay {endpoint} returned 200 without fileId: {data}')
                logger.warning(f'FunPay {endpoint} failed: HTTP {up_resp.status_code} - {up_resp.text[:200]}')
                            except Exception as ex:
                                    logger.error(f'Error uploading image to FunPay: {ex}', exc_info=True)
    async def upload_offer_image(self, image_source: str) -> Optional[str]:
        return await asyncio.to_thread(self._upload_image_sync, image_source)
    async def upload_chat_image(self, image_source: str) -> Optional[str]:
        return await asyncio.to_thread(self._upload_image_sync, image_source, 'addChatImage')
    async def create_or_update_offer(self, node_id: int | str, price: float, summary_ru: str, desc_ru: str='', payment_msg_ru: str='', summary_en: Optional[str]=None, desc_en: Optional[str]=None, payment_msg_en: Optional[str]=None, offer_id: int | str=0, server_id: Optional[str]=None, fields_type: Optional[str]='Продажа', amount: int=9999, active: bool=True, deleted: bool=False, auto_delivery: bool=False, secrets: Optional[str]=None, extra_fields: Optional[Dict[str, Any]]=None, game_name: Optional[str]=None, image_url: Optional[str]=None, own_lot: bool=False) -> Dict[str, Any]:
        # ***<module>.FunPayConnector.create_or_update_offer: Failure: Different bytecode
        if not self.session:
            self._init_session()
        def _sync_edit() -> Any:
            # ***<module>.FunPayConnector.create_or_update_offer._sync_edit: Failure: Compilation Error
            s = requests.Session(impersonate='chrome120')
            s.cookies.update({'golden_key': self.golden_key, 'cy': 'rub', 'locale': 'ru'})
            headers = {'User-Agent': self.user_agent, 'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8', 'Accept-Language': 'ru-RU,ru;q=0.9'}
            clean_offer_id = '0'
            if offer_id:
                nums = re.findall('\\d+', str(offer_id))
                clean_offer_id = nums[(-1)] if nums else str(offer_id)
            if clean_offer_id and clean_offer_id != '0':
                url = f'{self.BASE_URL}/lots/offerEdit?offer={clean_offer_id}'
            else:
                url = f'{self.BASE_URL}/lots/offerEdit?node={node_id}'
            r = None
            for get_att in range(5):
                r = s.get(url, headers=headers, timeout=15.0)
                if r.status_code == 429:
                    backoff = 2.0 * (get_att + 1)
                    logger.warning(f'[FunPay] HTTP 429 on GET {url}, retrying in {backoff:.1f}s (attempt {get_att + 1}/5)...')
                    time.sleep(backoff)
                else:
                    break
            if not r or r.status_code != 200:
                sc = r.status_code if r else 'No Response'
                return {'success': False, 'error': f'Failed to fetch offerEdit page: HTTP {sc}'}
            else:
                soup = fast_soup(r.content.decode('utf-8', errors='replace'))
                form = soup.find('form', class_='form-offer-editor')
                if not form:
                    limit_msg = ''
                    for alert in soup.find_all(class_=lambda c: c and ('alert' in c or 'warning' in c or 'error' in c)):
                        t = alert.get_text(' ', strip=True)
                        if 'Много предложений' in t or 'лимит' in t.lower():
                            limit_msg = t
                            break
                    if not limit_msg:
                        body_text = soup.get_text(' ', strip=True)
                        if 'Много предложений' in body_text:
                            for part in body_text.split('!'):
                                if 'Много предложений' in part:
                                    limit_msg = part.strip() + '!'
                                    break
                    return {'success': False, 'error': f'Достигнут лимит предложений в разделе #{node_id} на FunPay: {limit_msg}', 'is_limit_reached': True, 'node_id': node_id} if limit_msg else {'success': False, 'error': 'Offer editor form not found on FunPay page'}
                else:
                    csrf = form.find('input', {'name': 'csrf_token'})
                    form_time = form.find('input', {'name': 'form_created_at'})
                    csrf_token = _attr(csrf, 'value') if csrf else ''
                    form_created_at = _attr(form_time, 'value') if form_time else ''
                    node_inp = form.find('input', {'name': 'node_id'})
                    form_node_id = _attr(node_inp, 'value') if node_inp else ''
                    effective_node_id = str(node_id) if node_id and str(node_id) not in ('0', '') else form_node_id or '0'
                    selected_server = server_id or ''
                    if not selected_server:
                        server_select = form.find('select', {'name': 'server_id'})
                        if server_select:
                            opts = server_select.find_all('option')
                            for opt in opts:
                                val = (_attr(opt, 'value') or '').strip()
                                txt = opt.text.strip().lower()
                                if val and ('pc' in txt or 'steam' in txt):
                                        selected_server = val
                                        break
                            if not selected_server and len(opts) > 1:
                                    selected_server = _attr(opts[1], 'value') or ''
                    selected_type = (extra_fields.get('fields[type]') if extra_fields else None) or fields_type or 'Продажа'
                    type_select = form.find('select', {'name': 'fields[type]'})
                    if type_select:
                        type_values = [_attr(o, 'value') for o in type_select.find_all('option') if _attr(o, 'value')]
                        if selected_type not in type_values and type_values:
                                selected_type = type_values[0]
                    raw_desc = desc_ru or summary_ru
                    clean_desc_ru = raw_desc or ''
                    if raw_desc:
                        desc_lines = [l.rstrip() for l in raw_desc.splitlines()]
                        if len(desc_lines) > 28:
                            compacted = []
                            prev_empty = False
                            for l in desc_lines:
                                is_empty = not l.strip()
                                if not is_empty or not prev_empty:
                                    compacted.append(l)
                                    prev_empty = is_empty
                            clean_desc_ru = '\n'.join(compacted[:28])
                        else:
                            clean_desc_ru = '\n'.join(desc_lines)
                    clean_summary_en = sanitize_funpay_en_text(summary_en or '')
                    if not clean_summary_en or len(clean_summary_en) < 5:
                        raw_label = game_name or summary_ru or 'Digital License'
                        clean_label = sanitize_funpay_en_text(raw_label)
                        for noise in ['klyuch', 'gift', 'podarok', 'avtovydacha', 'avto', 'momentalnaya', 'dostavka']:
                            clean_label = re.sub(f'\\b{noise}\\b', '', clean_label, flags=re.IGNORECASE)
                        clean_label = re.sub('\\s+', ' ', clean_label).strip() or 'Digital Product'
                        clean_summary_en = clean_label if own_lot and len(clean_label) >= 5 else f'{clean_label} | Auto delivery'
                    clean_desc_en = sanitize_funpay_en_text(desc_en or '')
                    ru_len = len(clean_desc_ru)
                    min_en_len = max(int(ru_len * 0.85), 800)
                    if len(clean_desc_en) < min_en_len:
                        from app.services.listing_templates import pad_english
                        if not clean_desc_en:
                            clean_desc_en = f'{clean_summary_en}.\n\nHow to receive:\n1. Pay for the order.\n2. Follow the instructions sent to the order chat.\n3. Activate the product or accept the gift on your account.'
                        clean_desc_en = pad_english(clean_desc_en, min_en_len)
                    if clean_desc_en:
                        desc_en_lines = [l.rstrip() for l in clean_desc_en.splitlines()]
                        if len(desc_en_lines) > 28:
                            compacted_en = []
                            prev_empty_en = False
                            for l in desc_en_lines:
                                is_empty = not l.strip()
                                if not is_empty or not prev_empty_en:
                                    compacted_en.append(l)
                                    prev_empty_en = is_empty
                            clean_desc_en = '\n'.join(compacted_en[:28])
                        else:
                            clean_desc_en = '\n'.join(desc_en_lines)
                    clean_msg_en = sanitize_funpay_en_text(payment_msg_en or '')
                    if own_lot and (not clean_msg_en or len(clean_msg_en) < 200):
                        clean_msg_en = OWN_LOT_PAYMENT_MSG_EN
                    else:
                        if not clean_msg_en or len(clean_msg_en) < 200:
                            clean_msg_en = 'Thank you for your purchase! Your order is processed automatically.\n\n💳 Quick Activation Instructions:\n1. For digital license keys: launch your Steam client, click \'Games\' -> \'Activate a Product on Steam\', paste your key and confirm.\n2. For digital gifts: accept our automated bot\'s friend request in Steam, then accept the game gift into your personal library.\n3. For direct wallet top-ups: the balance is credited automatically to your account within 1-3 minutes.\n\n⭐ Support:\nIf you need any assistance or have questions regarding your order, please reply directly in this order chat. We answer in this chat as soon as we can. Have a great time playing!'
                    uploaded_file_id = ''
                    existing_images_input = form.find('input', {'name': 'fields[images]'})
                    has_images_support = bool(existing_images_input or form.find('div', class_='attachments-box'))
                    if has_images_support and image_url:
                            try:
                                fid = self._upload_image_sync(image_url)
                                if fid:
                                    uploaded_file_id = str(fid)
                            except Exception as img_err:
                                logger.warning(f'Error uploading image to FunPay: {img_err}')
                        if not uploaded_file_id and existing_images_input:
                                uploaded_file_id = _attr(existing_images_input, 'value') or ''
                    clean_summary_ru = (summary_ru or '').strip()
                    if len(clean_summary_ru) > 100:
                        clean_summary_ru = clean_summary_ru[:100].strip()
                    clean_summary_en = (clean_summary_en or '').strip()
                    if len(clean_summary_en) > 100:
                        clean_summary_en = clean_summary_en[:100].strip()
                    effective_amount = int(amount) if amount and int(amount) > 1 else 1000000 if str(node_id) in [FunPayNodes.STEAM_ACCOUNTS_STR, FunPayNodes.TELEGRAM_STARS_STR] else 9999
                    payload = {'csrf_token': csrf_token, 'form_created_at': form_created_at, 'offer_id': str(clean_offer_id or '0'), 'node_id': str(effective_node_id), 'location': '', 'deleted': '1' if deleted else '', 'server_id': str(selected_type), 'selected_server': clean_summary_en, 'fields[desc][ru]': clean_desc_ru, 'fields[desc][en]': clean_desc_en, 'fields[payment_msg][ru]': payment_msg_ru or 'Спасибо за покупку!', 'fields[images]': uploaded_file_id if has_images_support else '', 'amount': str(effective_amount)}
                    has_auto_delivery_inp = bool(form.find('input', {'name': 'auto_delivery'}))
                    is_universal = bool((extra_fields or {}).get('is_universal'))
                    if own_lot and (not secrets):
                        payload.pop('auto_delivery', None)
                    else:
                        if has_auto_delivery_inp and (not is_universal):
                            payload['auto_delivery'] = 'on'
                            if not secrets:
                                payload['secrets'] = '\n'.join([AUTO_DELIVERY_PLACEHOLDER] * 50)
                                payload['amount'] = '50'
                            else:
                                payload['secrets'] = str(secrets)
                        else:
                            if secrets and (not is_universal):
                                payload['auto_delivery'] = 'on'
                                payload['secrets'] = str(secrets)
                            else:
                                payload.pop('auto_delivery', None)
                    too_long = [l for l in str(payload.get('secrets') or '').splitlines() if len(l) > FUNPAY_SECRET_MAX_LEN]
                    if too_long:
                        return {'success': False, 'error': f'FunPay не принимает товар длиннее {FUNPAY_SECRET_MAX_LEN} символов (строк таких: {len(too_long)}, самая длинная — {max(map(len, too_long))})'}
                    else:
                        if form.find('input', {'name': 'deactivate_after_sale'}):
                            payload['deactivate_after_sale'] = ''
                        if active and (not deleted):
                                payload['active'] = 'on'
                        for sel in form.find_all('select'):
                            s_name = _attr(sel, 'name')
                            if not s_name or s_name in payload:
                                continue
                            else:
                                sel_values = [_attr(o, 'value') for o in sel.find_all('option') if _attr(o, 'value')]
                                if sel_values:
                                    if 'PC' in sel_values:
                                        payload[s_name] = 'PC'
                                    else:
                                        if 'Steam' in sel_values:
                                            payload[s_name] = 'Steam'
                                        else:
                                            if 'Global' in sel_values:
                                                payload[s_name] = 'Global'
                                            else:
                                                if 'Продажа' in sel_values:
                                                    payload[s_name] = 'Продажа'
                                                else:
                                                    payload[s_name] = sel_values[0]
                        resolved_game_name = (game_name or '').strip()
                        if not resolved_game_name and summary_ru:
                                clean_s = re.sub('[^\\w\\s-]', ' ', summary_ru).strip()
                                for bad in ['моментальная', 'автовыдача', 'доставка', 'лицензионный', 'ключ', 'гифт', 'подарок', 'steam', 'стим', '24/7', 'онлайн']:
                                    clean_s = re.sub(f'\\b{bad}\\b', '', clean_s, flags=re.IGNORECASE)
                                clean_s = re.sub('\\s+', ' ', clean_s).strip()
                                resolved_game_name = clean_s or summary_ru
                        for inp in form.find_all('input'):
                            i_type = (_attr(inp, 'type') or 'text').lower()
                            if i_type not in ['text', 'search', 'url']:
                                continue
                            else:
                                i_name = _attr(inp, 'name')
                                if not i_name or i_name in payload or i_name.startswith('fields[desc]') or i_name.startswith('fields[summary]') or i_name.startswith('fields[payment_msg]'):
                                    continue
                                else:
                                    if inp.get('required') or 'fields' in i_name:
                                        is_name_field = any((k in i_name.lower() for k in ['name', 'title', 'game', 'предмет', 'название', 'товар']))
                                        if is_name_field:
                                            name_value = resolved_game_name or 'Game'
                                            payload[i_name] = sanitize_funpay_en_text(name_value) or 'Game' if '[en]' in i_name else name_value
                                        else:
                                            payload[i_name] = '1'
                        if extra_fields:
                            for k, v in extra_fields.items():
                                if v is not None:
                                    payload[str(k)] = sanitize_funpay_en_text(str(v)) if '[en]' in str(k) else str(v)
                        post_headers = {'User-Agent': self.user_agent, 'Accept': 'application/json, text/javascript, */*; q=0.01', 'Accept-Language': 'ru-RU,ru;q=0.9', 'Content-Type': 'application/x-www-form-urlencoded; charset=UTF-8', 'X-Requested-With': 'XMLHttpRequest'}
                        save_url = f'{self.BASE_URL}/lots/offerSave'
                        res = None
                        for post_att in range(5):
                            res = s.post(save_url, data=payload, headers=post_headers, timeout=15.0)
                            if res.status_code == 429:
                                backoff = 2.0 * (post_att + 1)
                                logger.warning(f'[FunPay] HTTP 429 on POST {save_url}, retrying in {backoff:.1f}s (attempt {post_att + 1}/5)...')
                                time.sleep(backoff)
                            else:
                                break
                        try:
                            res_data = res.json() if res else {}
                        except Exception:
                            res_data = {'text': res.text if res else '', 'status_code': res.status_code if res else 500}
                        err_raw = str(res_data.get('errors') or res_data.get('msg') or '')
                        is_english_error = any((kw in err_raw for kw in ['fields[desc][en]', 'fields[payment_msg][en]', 'fields[summary][en]', 'короткого английского', 'английского описания', 'английском языке', 'некорректного английского']))
                        if (not isinstance(res_data, dict) or not res_data.get('done')) and is_english_error:
                                logger.warning(f'FunPay English moderation warning ({err_raw}). Retrying with bulletproof Latin English text...')
                                if own_lot:
                                    from app.services.listing_templates import pad_english
                                    fallback_title = re.sub('[^a-zA-Z0-9\\s-]', '', clean_summary_en).strip() or 'Digital product'
                                    payload['fields[summary][en]'] = fallback_title[:100]
                                    payload['fields[desc][en]'] = pad_english(f'{fallback_title}.', max(int(len(payload.get('fields[desc][ru]', '')) * 0.85), 800))
                                    payload['fields[payment_msg][en]'] = OWN_LOT_PAYMENT_MSG_EN
                                    for k in [k for k in payload if k.startswith('fields[') and k.endswith('[en]')]:
                                        payload[k] = sanitize_funpay_en_text(str(payload[k])) or 'Game'
                                else:
                                    fallback_title = re.sub('[^a-zA-Z0-9\\s-]', '', clean_summary_en).strip() or 'Digital License'
                                    payload['fields[summary][en]'] = f'{fallback_title[:50]} • Digital Key'
                                    ru_target_len = len(payload.get('fields[desc][ru]', ''))
                                    base_fallback = f'Digital product: {fallback_title}.\n\nThe product is delivered automatically by our bot after payment. It is activated on your own account, no shared accounts.\n\nOrder Details:\n- Digital product tied to your personal account\n- Official updates, multiplayer and achievements as in the store version\n- Automated delivery after payment confirmation\n\nActivation Guide:\n1. Complete the payment.\n2. Follow the instructions provided in the order chat.\n3. Enjoy playing!\n\nQuestions about the order: write in the order chat.'
                                    min_fb_len = max(int(ru_target_len * 0.9), 1200)
                                    while len(base_fallback) < min_fb_len:
                                        base_fallback += '\n\nAbout the seller:\nProducts come from authorized distributors. If something goes wrong with the order, write in the order chat and we will sort it out.'
                                    fb_lines = [l.rstrip() for l in base_fallback.splitlines()]
                                    if len(fb_lines) > 28:
                                        compacted_fb = []
                                        prev_empty_fb = False
                                        for l in fb_lines:
                                            is_empty = not l.strip()
                                            if not is_empty or not prev_empty_fb:
                                                compacted_fb.append(l)
                                                prev_empty_fb = is_empty
                                        base_fallback = '\n'.join(compacted_fb[:28])
                                    payload['fields[desc][en]'] = base_fallback
                                    payload['fields[payment_msg][en]'] = 'Thank you for your purchase! Your order is processed automatically.\n\nQuick Activation Instructions:\n1. Follow the step-by-step instructions sent in this chat.\n2. Activate your license or accept the gift into your library.\n\nIf you need any assistance, reply directly in this order chat.'
                                res = s.post(save_url, data=payload, headers=post_headers, timeout=15.0)
                                try:
                                    res_data = res.json()
                                except Exception:
                                    res_data = {'text': res.text, 'status_code': res.status_code}
                        if isinstance(res_data, dict) and res_data.get('done'):
                            real_offer_id = str(offer_id) if offer_id and str(offer_id) != '0' else None
                            if not real_offer_id and (not deleted):
                                    try:
                                        trade_r = s.get(f'{self.BASE_URL}/lots/{node_id}/trade', headers=headers, timeout=10.0)
                                        if trade_r.status_code == 200:
                                            t_soup = fast_soup(trade_r.content.decode('utf-8', errors='replace'))
                                            for a in t_soup.find_all('a', href=lambda h: h and 'offerEdit' in h and ('offer=' in h)):
                                                href = _attr(a, 'href') or ''
                                                match = re.search('offer=(\\d+)', href)
                                                if match:
                                                    real_offer_id = match.group(1)
                                                    break
                                    except Exception as ex:
                                        logger.debug(f'Could not extract newly created FunPay offer ID: {ex}')
                            lot_url = f'{self.BASE_URL}/lots/offer?id={real_offer_id}' if real_offer_id else f'{self.BASE_URL}/lots/{node_id}/'
                            return {'success': True, 'offer_id': real_offer_id, 'node_id': str(node_id), 'url': lot_url, 'raw': res_data}
                        else:
                            return {'success': False, 'error': res_data.get('msg') or res_data.get('errors') or str(res_data), 'status_code': res.status_code}
        return await asyncio.to_thread(_sync_edit)
    async def delete_offer(self, offer_id: int | str, node_id: Optional[int | str]=None) -> bool:
        # ***<module>.FunPayConnector.delete_offer: Failure: Different bytecode
        if not self.session:
            self._init_session()
        def _sync_delete() -> Any:
            # irreducible cflow, using cdg fallback
            # ***<module>.FunPayConnector.delete_offer._sync_delete: Failure: Compilation Error
            import time
            s = requests.Session(impersonate='chrome120')
            s.cookies.update({'golden_key': self.golden_key, 'cy': 'rub', 'locale': 'ru'})
            if self.proxy:
                s.proxies = {'http': self.proxy, 'https': self.proxy}
            headers = {'User-Agent': self.user_agent, 'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8', 'Accept-Language': 'ru-RU,ru;q=0.9'}
            nums = re.findall('\\d+', str(offer_id))
            clean_id = nums[(-1)] if nums else str(offer_id)
            url = f'{self.BASE_URL}/lots/offerEdit?offer={clean_id}'
            r = None
            for get_att in range(5):
                pass
            r = s.get(url, headers=headers, timeout=15.0)
            if r.status_code == 429:
                wait_s = 2.0 * (get_att + 1)
                logger.warning(f'FunPay 429 rate limit on offerEdit {clean_id}, backing off {wait_s}s (attempt {get_att + 1}/5)...')
                time.sleep(wait_s)
            else:
                break
            if r is None:
                return False
            else:
                if r.status_code in [404, 302] or 'не найдено' in r.text.lower():
                    logger.info(f'FunPay lot {clean_id} is already absent or deleted (HTTP {r.status_code})')
                    return True
                else:
                    if r.status_code != 200:
                        logger.warning(f'Unexpected status code {r.status_code} requesting offerEdit for FunPay lot {clean_id}')
                        return False
                    else:
                        soup = fast_soup(r.content.decode('utf-8', errors='replace'))
                        form = soup.find('form', class_='form-offer-editor')
                        if not form:
                            if 'не найдено' in soup.text.lower() or 'удален' in soup.text.lower():
                                return True
                            else:
                                return False
                        else:
                            payload = form_values(form)
                            _never_deactivate(payload)
                            payload['deleted'] = '1'
                            payload.pop('active', None)
                            post_headers = {'User-Agent': self.user_agent, 'Accept': 'application/json, text/javascript, */*; q=0.01', 'Content-Type': 'application/x-www-form-urlencoded; charset=UTF-8', 'X-Requested-With': 'XMLHttpRequest'}
                            for post_att in range(5):
                                pass
            res = s.post(f'{self.BASE_URL}/lots/offerSave', data=payload, headers=post_headers, timeout=15.0)
            if res.status_code == 429:
                pass
            wait_s = 2.0 * (post_att + 1)
            logger.warning(f'FunPay 429 rate limit on offerSave {clean_id}, backing off {wait_s}s (attempt {post_att + 1}/5)...')
            time.sleep(wait_s)
            if res.status_code == 200:
                pass
            data = res.json()
            return bool(data.get('done'))
            return False
            return False
            except Exception as ex:
                pass
            logger.warning(f'Connection error requesting offerEdit for FunPay lot {clean_id} (attempt {get_att + 1}): {ex}')
            if get_att < 4:
                pass
            time.sleep(1.0 * (get_att + 1))
            return False
            except Exception:
                pass
            return 'done' in res.text
            except Exception as e:
                pass
            logger.warning(f'Error submitting offerSave for lot deletion {clean_id} (attempt {post_att + 1}): {e}')
            if post_att < 4:
                pass
            time.sleep(1.0 * (post_att + 1))
            return False
        return await asyncio.to_thread(_sync_delete)
    async def toggle_offer_active(self, offer_id: int | str, active: bool) -> bool:
        # ***<module>.FunPayConnector.toggle_offer_active: Failure: Different bytecode
        if not self.session:
            self._init_session()
        def _sync_toggle() -> Any:
            # irreducible cflow, using cdg fallback
            # ***<module>.FunPayConnector.toggle_offer_active._sync_toggle: Failure: Compilation Error
            import time
            s = requests.Session(impersonate='chrome120')
            s.cookies.update({'golden_key': self.golden_key, 'cy': 'rub', 'locale': 'ru'})
            if self.proxy:
                s.proxies = {'http': self.proxy, 'https': self.proxy}
            headers = {'User-Agent': self.user_agent, 'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8', 'Accept-Language': 'ru-RU,ru;q=0.9'}
            nums = re.findall('\\d+', str(offer_id))
            clean_id = nums[(-1)] if nums else str(offer_id)
            url = f'{self.BASE_URL}/lots/offerEdit?offer={clean_id}'
            r = None
            for get_att in range(5):
                pass
            r = s.get(url, headers=headers, timeout=15.0)
            if r.status_code == 429:
                wait_s = 2.0 * (get_att + 1)
                logger.warning(f'FunPay 429 rate limit on offerEdit {clean_id} for toggle, backing off {wait_s}s...')
                time.sleep(wait_s)
            else:
                break
            continue
            if not r or r.status_code != 200:
                return False
            else:
                soup = fast_soup(r.content.decode('utf-8', errors='replace'))
                form = soup.find('form', class_='form-offer-editor')
                if not form:
                    return False
                else:
                    payload = form_values(form)
                    _never_deactivate(payload)
                    if active:
                        payload['active'] = 'on'
                        if payload.get('auto_delivery') == 'on' and (not payload.get('secrets')):
                                payload.pop('auto_delivery', None)
                    else:
                        payload.pop('active', None)
                    post_headers = {'User-Agent': self.user_agent, 'Accept': 'application/json, text/javascript, */*; q=0.01', 'Content-Type': 'application/x-www-form-urlencoded; charset=UTF-8', 'X-Requested-With': 'XMLHttpRequest'}
                    for post_att in range(5):
                        pass
            res = s.post(f'{self.BASE_URL}/lots/offerSave', data=payload, headers=post_headers, timeout=15.0)
            if res.status_code == 429:
                wait_s = 2.0 * (post_att + 1)
                logger.warning(f'FunPay 429 rate limit on offerSave {clean_id} for toggle, backing off {wait_s}s...')
                time.sleep(wait_s)
            else:
                return res.status_code == 200 and res.json().get('done', False)
            continue
            return False
            except Exception:
                pass
            if get_att < 4:
                pass
            time.sleep(1.0 * (get_att + 1))
            pass
            return False
            pass
            except Exception:
                pass
            if post_att < 4:
                pass
            time.sleep(1.0 * (post_att + 1))
            pass
            return False
            pass
        return await asyncio.to_thread(_sync_toggle)
    toggle_offer_status = toggle_offer_active
    async def update_offer_price(self, offer_id: int | str, price: float) -> bool:
        # ***<module>.FunPayConnector.update_offer_price: Failure: Different bytecode
        if not self.session:
            self._init_session()
        def _sync_update_price() -> Any:
            # irreducible cflow, using cdg fallback
            # ***<module>.FunPayConnector.update_offer_price._sync_update_price: Failure: Compilation Error
            import time
            s = requests.Session(impersonate='chrome120')
            s.cookies.update({'golden_key': self.golden_key, 'cy': 'rub', 'locale': 'ru'})
            if self.proxy:
                s.proxies = {'http': self.proxy, 'https': self.proxy}
            headers = {'User-Agent': self.user_agent, 'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8', 'Accept-Language': 'ru-RU,ru;q=0.9'}
            nums = re.findall('\\d+', str(offer_id))
            clean_id = nums[(-1)] if nums else str(offer_id)
            url = f'{self.BASE_URL}/lots/offerEdit?offer={clean_id}'
            r = None
            for get_att in range(5):
                pass
            r = s.get(url, headers=headers, timeout=15.0)
            if r.status_code == 429:
                wait_s = 2.0 * (get_att + 1)
                logger.warning(f'FunPay 429 rate limit on offerEdit {clean_id} for update_price, backing off {wait_s}s...')
                time.sleep(wait_s)
            else:
                break
            if not r or r.status_code != 200:
                return False
            else:
                soup = fast_soup(r.content.decode('utf-8', errors='replace'))
                form = soup.find('form', class_='form-offer-editor')
                if not form:
                    return False
                else:
                    payload = form_values(form)
                    _never_deactivate(payload)
                    payload['price'] = str(price)
                    post_headers = {'User-Agent': self.user_agent, 'Accept': 'application/json, text/javascript, */*; q=0.01', 'Content-Type': 'application/x-www-form-urlencoded; charset=UTF-8', 'X-Requested-With': 'XMLHttpRequest'}
                    for post_att in range(5):
                        pass
            res = s.post(f'{self.BASE_URL}/lots/offerSave', data=payload, headers=post_headers, timeout=15.0)
            if res.status_code == 429:
                wait_s = 2.0 * (post_att + 1)
                logger.warning(f'FunPay 429 rate limit on offerSave {clean_id} for update_price, backing off {wait_s}s...')
                time.sleep(wait_s)
            else:
                return res.status_code == 200 and res.json().get('done', False)
            return False
            except Exception:
                pass
            if get_att < 4:
                pass
            time.sleep(1.0 * (get_att + 1))
            pass
            except Exception:
                pass
            if post_att < 4:
                pass
            time.sleep(1.0 * (post_att + 1))
            pass
        return await asyncio.to_thread(_sync_update_price)
    def _editor_session(self) -> Tuple[Any, Dict[str, str]]:
        s = requests.Session(impersonate='chrome120')
        s.cookies.update({'golden_key': self.golden_key, 'cy': 'rub', 'locale': 'ru'})
        headers = {'User-Agent': self.user_agent, 'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8', 'Accept-Language': 'ru-RU,ru;q=0.9'}
        return (s, headers)
    @staticmethod
    def _get_with_retry(s: Any, url: str, headers: Dict[str, str]) -> Any:
        # ***<module>.FunPayConnector._get_with_retry: Failure: Different bytecode
        r = None
        for att in range(5):
            r = s.get(url, headers=headers, timeout=15.0)
            if r.status_code == 429:
                time.sleep(2.0 * (att + 1))
            else:
                return r
                break
        else:
            return r
    def _my_offer_ids_sync(self, s: Any, headers: Dict[str, str], node_id: int | str) -> Optional[set[str]]:
        r = self._get_with_retry(s, f'{self.BASE_URL}/lots/{node_id}/trade', headers)
        if not r or r.status_code != 200:
            return None
        else:
            return parse_my_offer_ids(r.content.decode('utf-8', errors='replace'))
    async def list_my_offers(self, node_id: int | str) -> Optional[List[Dict[str, Any]]]:
        def _run() -> Any:
            s, headers = self._editor_session()
            r = self._get_with_retry(s, f'{self.BASE_URL}/lots/{node_id}/trade', headers)
            if not r or r.status_code != 200:
                return None
            else:
                return parse_my_offers(r.content.decode('utf-8', errors='replace'))
        return await asyncio.to_thread(_run)
    async def read_offer_form(self, offer_id: int | str) -> Dict[str, Any]:
        def _run() -> Dict[str, Any]:
            s, headers = self._editor_session()
            r = self._get_with_retry(s, f'{self.BASE_URL}/lots/offerEdit?offer={offer_id}', headers)
            if not r or r.status_code != 200:
                return {'error': f"offerEdit HTTP {(r.status_code if r else 'нет ответа')}"}
            else:
                return parse_offer_form(r.content.decode('utf-8', errors='replace'))
        return await asyncio.to_thread(_run)
    async def list_my_offer_ids(self, offer_id: int | str) -> Optional[bool]:
        # ***<module>.FunPayConnector.clear_deactivate_after_sale, None: Failure: Missing bytecode
        def _run() -> Optional[bool]:
            # ***<module>.FunPayConnector.clear_deactivate_after_sale._run, None: Failure: Missing bytecode
            s, headers = self._editor_session()
            r = self._get_with_retry(s, f'{self.BASE_URL}/lots/offerEdit?offer={offer_id}', headers)
            if not r or r.status_code != 200:
                return None
            else:
                form = parse_offer_form(r.content.decode('utf-8', errors='replace'))
                if form.get('error'):
                    return
                else:
                    payload = dict(form['values'])
                    if not payload.get('deactivate_after_sale'):
                        return False
                    else:
                        _never_deactivate(payload)
                        post_headers = {'User-Agent': self.user_agent, 'Accept': 'application/json, text/javascript, */*; q=0.01', 'Content-Type': 'application/x-www-form-urlencoded; charset=UTF-8', 'X-Requested-With': 'XMLHttpRequest'}
                        for att in range(5):
                            res = s.post(f'{self.BASE_URL}/lots/offerSave', data=payload, headers=post_headers, timeout=15.0)
                            if res.status_code == 429:
                                time.sleep(2.0 * (att + 1))
                            else:
                                try:
                                    if res.status_code == 200 and res.json().get('done'):
                                        return True
                                    else:
                                        return None
                                except ValueError:
                                    return
        return await asyncio.to_thread(_run)
        # ***<module>.FunPayConnector.list_my_offer_ids: Failure: Different bytecode
        def _run() -> Any:
            # ***<module>.FunPayConnector.list_my_offer_ids._run: Failure: Different control flow
            s, headers = self._editor_session()
            return self._my_offer_ids_sync(s, headers, node_id)
        return await asyncio.to_thread(_run)
    async def save_offer(self, node_id: int | str, fields: Dict[str, str], price: float, *, offer_id: Optional[int | str]=None, active: bool=False, amount: Optional[int]=None, image_source: Optional[str]=None) -> Dict[str, Any]:
        def _run() -> Dict[str, Any]:
            # ***<module>.FunPayConnector.save_offer._run: Failure: Different control flow
            s, headers = self._editor_session()
            is_new = not offer_id or str(offer_id) in ('0', '')
            url = f'{self.BASE_URL}/lots/offerEdit?node={node_id}' if is_new else f'{self.BASE_URL}/lots/offerEdit?offer={offer_id}'
            r = self._get_with_retry(s, url, headers)
            if r and r.status_code != 200:
                return {'success': False, 'error': f"offerEdit HTTP {(r.status_code if r else 'нет ответа')}"}
            else:
                form = parse_offer_form(r.content.decode('utf-8', errors='replace'))
                if form.get('error'):
                    return {'success': False, 'error': form['error'], 'is_limit_reached': form.get('is_limit_reached'), 'is_rate_limited': form.get('is_rate_limited')}
                else:
                    before = self._my_offer_ids_sync(s, headers, node_id) if is_new else None
                    if is_new and before is None:
                        return {'success': False, 'error': 'не удалось прочитать список наших лотов в разделе'}
                    else:
                        payload = dict(form['values'])
                        payload.update({k: str(v) for k, v in fields.items() if v is not None})
                        payload['node_id'] = str(node_id)
                        payload['offer_id'] = '0' if is_new else str(offer_id)
                        payload['price'] = format_price(price)
                        if form['has_amount']:
                            payload['amount'] = str(amount if amount is not None else payload.get('amount') or 9999)
                        _never_deactivate(payload)
                        payload.pop('auto_delivery', None)
                        payload['secrets'] = ''
                        if active:
                            payload['active'] = 'on'
                        else:
                            payload.pop('active', None)
                        if image_source and form['has_images']:
                                fid = self._upload_image_sync(image_source)
                                if fid:
                                    payload['fields[images]'] = str(fid)
                        post_headers = {'User-Agent': self.user_agent, 'Accept': 'application/json, text/javascript, */*; q=0.01', 'Content-Type': 'application/x-www-form-urlencoded; charset=UTF-8', 'X-Requested-With': 'XMLHttpRequest'}
                        res = None
                        for att in range(5):
                            res = s.post(f'{self.BASE_URL}/lots/offerSave', data=payload, headers=post_headers, timeout=15.0)
                            if res.status_code == 429:
                                time.sleep(2.0 * (att + 1))
                            else:
                                break
                        try:
                            data = res.json() if res is not None else {}
                        except ValueError:
                            data = {'error': (res.text or '')[:300] if res is not None else 'нет ответа'}
                        if not isinstance(data, dict) or not data.get('done'):
                            err = data.get('msg') or data.get('errors') or data.get('error') or str(data)[:300]
                            return {'success': False, 'error': str(err)}
                        else:
                            new_id = str(offer_id) if not is_new else None
                            if is_new:
                                after = self._my_offer_ids_sync(s, headers, node_id) or set()
                                added = after - (before or set())
                                if len(added) != 1:
                                    return {'success': False, 'saved': True, 'error': f'лот сохранён, но id не определён: {sorted(added)}'}
                                else:
                                    new_id = added.pop()
                            return {'success': True, 'offer_id': new_id, 'node_id': str(node_id)}
        return await asyncio.to_thread(_run)
    async def patch_offer(self, offer_id: int | str, *, price: Optional[float]=None, active: Optional[bool]=None, summary_ru: Optional[str]=None, desc_ru: Optional[str]=None) -> Dict[str, Any]:
        def _run() -> Dict[str, Any]:
            # ***<module>.FunPayConnector.patch_offer._run: Failure: Different control flow
            s, headers = self._editor_session()
            oid = re.findall('\\d+', str(offer_id))
            if not oid:
                return {'success': False, 'error': 'номер лота FunPay не распознан'}
            else:
                r = self._get_with_retry(s, f'{self.BASE_URL}/lots/offerEdit?offer={oid[(-1)]}', headers)
                if r and r.status_code != 200:
                    return {'success': False, 'error': f"offerEdit HTTP {(r.status_code if r else 'нет ответа')}"}
                else:
                    form = parse_offer_form(r.content.decode('utf-8', errors='replace'))
                    if form.get('error'):
                        return {'success': False, 'error': form['error']}
                    else:
                        payload = dict(form['values'])
                        payload['offer_id'] = oid[(-1)]
                        if price is not None:
                            payload['price'] = format_price(price)
                        if summary_ru is not None:
                            payload['fields[summary][ru]'] = summary_ru.strip()[:100]
                        if desc_ru is not None:
                            payload['fields[desc][ru]'] = desc_ru
                        if active is True:
                            payload['active'] = 'on'
                        else:
                            if active is False:
                                payload.pop('active', None)
                        _never_deactivate(payload)
                        post_headers = {'User-Agent': self.user_agent, 'Accept': 'application/json, text/javascript, */*; q=0.01', 'Content-Type': 'application/x-www-form-urlencoded; charset=UTF-8', 'X-Requested-With': 'XMLHttpRequest'}
                        res = None
                        for att in range(5):
                            res = s.post(f'{self.BASE_URL}/lots/offerSave', data=payload, headers=post_headers, timeout=15.0)
                            if res.status_code == 429:
                                time.sleep(2.0 * (att + 1))
                            else:
                                break
                        try:
                            data = res.json() if res is not None else {}
                        except ValueError:
                            data = {'error': (res.text or '')[:300] if res is not None else 'нет ответа'}
                        if not isinstance(data, dict) or not data.get('done'):
                            err = data.get('msg') or data.get('errors') or data.get('error') or str(data)[:300]
                            return {'success': False, 'error': str(err)}
                        else:
                            return {'success': True, 'offer_id': oid[(-1)]}
        return await asyncio.to_thread(_run)