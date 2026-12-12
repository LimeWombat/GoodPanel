# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/connectors/digiseller_client.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import asyncio
import hashlib
import json
import logging
import time
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Tuple
import httpx
from app.connectors import digiseller_state
from app.connectors.digiseller_rate import _MSK, _RATE_RULES, RateLimitExceeded, _limiter, _RateLimiter
__all__ = ['RateLimitExceeded', '_RateLimiter', '_RATE_RULES', '_limiter', '_MSK']
logger = logging.getLogger(__name__)
PLATI_ORDER_PREFIX = 'plati-'
INVOICE_STATE_PAID = 3
INVOICE_STATES_REFUNDED = (5, 35)
PLATI_OWNER = 1
_TOKEN_RETVALS = (401, 403, 11)
def clean_invoice_id(invoice_id: int | str) -> int:
    raw = str(invoice_id).strip().lstrip('#')
    for prefix in [PLATI_ORDER_PREFIX, 'ds-']:
        if raw.startswith(prefix):
            raw = raw[len(prefix):]
    return int(raw)
def _parse_valid_thru(value: Any) -> Optional[float]:
    if not value:
        return
    else:
        try:
            return datetime.fromisoformat(str(value).replace('Z', '+00:00')).timestamp()
        except ValueError:
            return None
class DigisellerClient:
    # ***<module>.DigisellerClient: Failure: Different bytecode
    BASE_URL = 'https://api.digiseller.ru/api'
    DEFAULT_TOKEN_TTL = 7000.0
    _TOKEN_CACHE: Dict[Tuple[int, str], Tuple[str, float]] = {}
    _LAST_LOGIN_TS: Dict[int, int] = {}
    def __init__(self, seller_id: int, api_key: str | dict[str, Any] | None=None, proxy: Optional[str]=None, cookies: Optional[str]=None):
        # irreducible cflow, using cdg fallback
        # ***<module>.DigisellerClient.__init__: Failure: Compilation Error
        self.seller_id = int(seller_id)
        self.proxy = proxy
        self.cookies = (cookies or '').strip()
        self.raw_credentials = api_key if isinstance(api_key, str) else None
        self._token = None
        self._token_expires_at = 0
        if isinstance(api_key, dict):
            self.api_key = str(api_key.get('api_key') or '').strip()
            if self.cookies or api_key.get('cookies'):
                    self.cookies = str(api_key.get('cookies')).strip()
        else:
            raw = (api_key or '').strip()
            if raw.startswith('{') and raw.endswith('}'):
                pass
            else:
                self.api_key = raw
        parsed = json.loads(raw)
        if isinstance(parsed, dict):
            self.api_key = str(parsed.get('api_key') or '').strip()
            if self.cookies or parsed.get('cookies'):
                    self.cookies = str(parsed.get('cookies')).strip()
            self.api_key = raw
            except ValueError:
                self.api_key = raw
    def _get_client(self) -> httpx.AsyncClient:
        from app.core.client_pool import pooled_client
        return pooled_client(('digiseller', self.proxy), lambda *, proxy: {'proxy': self.proxy, 'timeout': 15.0, 'headers': {'Content-Type': 'application/json', 'Accept': 'application/json', 'User-Agent': 'Prodajnich-Hub/1.0'}})
    @staticmethod
    def sign(api_key: str, timestamp: int) -> str:
        return hashlib.sha256(f'{api_key}{timestamp}'.encode('utf-8')).hexdigest()
    async def get_token(self, force_refresh: bool=False) -> Optional[str]:
        # irreducible cflow, using cdg fallback
        # ***<module>.DigisellerClient.get_token: Failure: Compilation Error
        now = time.time()
        if not force_refresh and self._token and (now < self._token_expires_at - 300):
            return self._token
        cache_key = (self.seller_id, self.api_key)
        if not force_refresh:
            hit = self._TOKEN_CACHE.get(cache_key)
            if hit and now < hit[1] - 300:
                self._token, self._token_expires_at = hit
                return self._token
        data = {}
        for attempt in range(2):
            timestamp = max(int(time.time()), self._LAST_LOGIN_TS.get(self.seller_id, 0) + 1)
            self._LAST_LOGIN_TS[self.seller_id] = timestamp
            payload = {'seller_id': self.seller_id, 'timestamp': timestamp, 'sign': self.sign(self.api_key, timestamp)}
            async with self._get_client() as client:
                    res = await client.post(f'{self.BASE_URL}/apilogin', json=payload)
                                                if res.status_code != 200:
                                                    logger.error(f'[Digiseller] apilogin HTTP {res.status_code}: {res.text[:300]}')
                                                    return
                                                else:
                                                    data = res.json()
                                                    reason = str(data.get('desc') or data.get('endesc') or '')
                                                    if data.get('retval') != 0 and 'timestamp' in reason.lower() and (attempt == 0):
                                                                await asyncio.sleep(1.1)
                                                                continue
                                                    break
            if data.get('retval') != 0 or not data.get('token'):
                logger.error(f"[Digiseller] apilogin refused: {data.get('desc') or data.get('endesc')}")
                return
            else:
                self._token = str(data['token'])
                self._token_expires_at = _parse_valid_thru(data.get('valid_thru')) or now + self.DEFAULT_TOKEN_TTL
                self._TOKEN_CACHE[cache_key] = (self._token, self._token_expires_at)
                logger.info(f'[Digiseller] token refreshed for seller {self.seller_id}')
                return self._token
                        except httpx.HTTPError as e:
                                logger.error(f'[Digiseller] apilogin request failed: {e}')
                                    return
    async def _request(self, method: str, path: str, json: Optional[Any]=None, params: Optional[Dict[str, Any]]=None) -> Optional[httpx.Response]:
        # irreducible cflow, using cdg fallback
        # ***<module>.DigisellerClient._request: Failure: Compilation Error
        token = await self.get_token()
        if not token:
            logger.warning(f'[Digiseller] token unavailable for {method} {path}')
            return
        else:
            url = f"{self.BASE_URL}/{path.lstrip('/')}"
            if method != 'GET' and path.startswith('/product/') and ('/V2/status' not in path):
                        ids = [int(p) for p in path.split('/') if p.isdigit()]
                        if isinstance(json, dict) and 'product_id' in json:
                                ids.append(int(json['product_id']))
                        digiseller_state.forget(ids)
            for attempt in range(2):
                query = dict(params or {})
                query['token'] = token
                res = None
                for retry in range(3):
                            await _limiter.acquire(method, path)
                                async with self._get_client() as client:
                                        res = await client.request(method=method, url=url, json=json, params=query)
                                                                    if res.status_code not in [429, 500, 502, 503, 504] or retry == 2:
                                                                        break
                                                                    else:
                                                                        await asyncio.sleep(2.0 * (retry + 1))
                        if res is None:
                            return
                        else:
                            is_unauth = res.status_code in (401, 403)
                            if res.status_code == 200:
                                try:
                                    data = res.json()
                                except ValueError:
                                    data = None
                                if isinstance(data, dict) and data.get('retval') in _TOKEN_RETVALS:
                                        is_unauth = True
                            if is_unauth and attempt == 0:
                                logger.warning(f'[Digiseller] token rejected on {path} (HTTP {res.status_code}), logging in again')
                                fresh = await self.get_token(force_refresh=True)
                                if not fresh:
                                    return res
                                else:
                                    token = fresh
                            else:
                                return res
                                except RateLimitExceeded as e:
                                        _limiter.report(e, method, path)
                                        return res
                                            except httpx.HTTPError as e:
                                                    logger.error(f'[Digiseller] {method} {path} failed: {type(e).__name__}: {e}')
                                                        return
    @staticmethod
    def _ok(res: Optional[httpx.Response]) -> bool:
        if res is None or res.status_code not in [200, 201, 204]:
            return False
        else:
            if res.status_code == 204 or not res.content:
                return True
            else:
                try:
                    data = res.json()
                except ValueError:
                    return True
                return not (isinstance(data, dict) and data.get('retval') not in (None, 0))
    async def test_connection(self) -> Dict[str, Any]:
        token = await self.get_token(force_refresh=True)
        return {'success': True, 'message': 'Вход в Digiseller API (Plati) выполнен'} if token else {'success': False, 'message': 'Не удалось получить токен Digiseller. Проверьте Seller ID и API-ключ.'}
    async def fetch_orders(self, seller_id: Optional[int | str]=None, top: int=25, hours: int=48) -> List[Dict[str, Any]]:
        now = datetime.now(_MSK)
        self.last_fetch_error = None
        rows = await self.seller_sells((now - timedelta(hours=hours)).strftime('%Y-%m-%d %H:%M:%S'), (now + timedelta(hours=1)).strftime('%Y-%m-%d %H:%M:%S'))
        return [map_sells_row(r) for r in rows if isinstance(r, dict) and r.get('invoice_id')]
    async def fetch_refunds(self, days: int=7) -> List[Dict[str, Any]]:
        now = datetime.now(_MSK)
        rows = await self.seller_sells((now - timedelta(days=days)).strftime('%Y-%m-%d %H:%M:%S'), (now + timedelta(hours=1)).strftime('%Y-%m-%d %H:%M:%S'), returned=2)
        return [{**map_sells_row(r), 'returned': 1} for r in rows if isinstance(r, dict) and r.get('invoice_id')]
    async def fetch_order_info(self, invoice_id: int | str, seller_id: Optional[int | str]=None) -> Optional[Dict[str, Any]]:
        res = await self._request('GET', f'/purchase/info/{clean_invoice_id(invoice_id)}')
        if res is None or res.status_code != 200:
            return None
        else:
            data = res.json()
            if not isinstance(data, dict) or data.get('retval') not in (None, 0):
                return None
            else:
                content = data.get('content')
                return content if isinstance(content, dict) else None
    async def send_order_message(self, invoice_id: int | str, message: str, seller_id: Optional[int | str]=None, is_auto: bool=False) -> bool:
        body = {'message': message}
        if is_auto:
            body['is_auto'] = True
        res = await self._request('POST', '/debates/v2', params={'id_i': clean_invoice_id(invoice_id)}, json=body)
        ok = self._ok(res)
        if not ok:
            logger.error(f"[Digiseller] message to invoice {invoice_id} failed: {(res.status_code if res else 'no response')}")
        return ok
    async def send_debate_message(self, invoice_id: int, message: str) -> bool:
        return await self.send_order_message(invoice_id, message)
    async def fetch_debates_chats(self, page_size: int=50, page: int=1, filter_new: int=0) -> Optional[List[Dict[str, Any]]]:
        params = {'pageSize': page_size, 'page': page, 'filter_new': filter_new}
        res = await self._request('GET', '/debates/v2/chats', params=params)
        if res is None or res.status_code != 200:
            return None
        else:
            try:
                data = res.json()
            except ValueError:
                return
            items = data.get('chats') or data.get('items') or [] if isinstance(data, dict) else data
            return [it for it in items or [] if isinstance(it, dict)]
    async def fetch_debate_messages(self, invoice_id: int | str) -> Optional[List[Dict[str, Any]]]:
        res = await self._request('GET', '/debates/v2', params={'id_i': clean_invoice_id(invoice_id)})
        if res is None or res.status_code != 200:
            return None
        else:
            try:
                data = res.json()
            except ValueError:
                return
            return [m for m in data if isinstance(m, dict)] if isinstance(data, list) else None
    async def mark_debate_seen(self, invoice_id: int | str) -> bool:
        return self._ok(await self._request('POST', '/debates/v2/seen', params={'id_i': clean_invoice_id(invoice_id)}))
    async def fetch_balance(self) -> Optional[Dict[str, Any]]:
        res = await self._request('GET', '/sellers/account/balance/info')
        if res is None or res.status_code != 200:
            return None
        else:
            data = res.json()
            if not isinstance(data, dict):
                return
            else:
                content = data.get('content')
                if isinstance(content, dict):
                    return content
                else:
                    return data
    async def fetch_receipts(self, page: int=1, count: int=100) -> Dict[str, Any]:
        res = await self._request('GET', '/sellers/account/receipts', params={'seller_id': self.seller_id, 'page': page, 'count': count})
        if res is None or res.status_code != 200:
            raise RuntimeError(f"Plati поступления: HTTP {(res.status_code if res is not None else 'нет ответа')}")
        else:
            data = res.json()
            if not isinstance(data, dict) or data.get('retval') not in (None, 0):
                raise RuntimeError(f'Plati поступления: {str(data)[:200]}')
            else:
                content = data.get('content')
                return content if isinstance(content, dict) else {}
    async def fetch_reviews(self, page: int=1, rows: int=100) -> Dict[str, Any]:
        res = await self._request('GET', '/reviews', params={'seller_id': self.seller_id, 'type': 'all', 'page': page, 'rows': rows, 'lang': 'ru-RU'})
        if res is None or res.status_code != 200:
            raise RuntimeError(f"Plati не отдал отзывы ({(f'код {res.status_code}' if res is not None else 'нет ответа')})")
        else:
            data = res.json()
            if not isinstance(data, dict) or data.get('retval') not in (None, 0):
                raise RuntimeError(f'Plati отзывы: {str(data)[:200]}')
            else:
                return data
    async def list_goods(self, page: int=1, rows: int=500, show_hidden: bool=True) -> Dict[str, Any]:
        # ***<module>.DigisellerClient.list_goods: Failure: Compilation Error
        body = {'id_seller': self.seller_id, 'page': page, 'rows': rows, 'currency': 'RUR', 'order_col': 'name', 'order_dir': 'asc', 'lang': 'ru-RU', 'show_hidden': 1 if show_hidden else 0}
        res = await self._request('POST', '/seller-goods', json=body)
        return {'rows': [], 'pages': 0} if res is None or res.status_code != 200 else res.json()
            return data if isinstance(data, dict) else {'rows': [], 'pages': 0}
    GOODS_PAGE = 500
    async def all_goods(self, show_hidden: bool=True, max_pages: int=40) -> Dict[str, Any]:
        # ***<module>.DigisellerClient.all_goods: Failure: Different control flow
        rows = []
        page, pages = (1, 1)
        while page <= min(pages, max_pages):
            data = await self.list_goods(page=page, rows=self.GOODS_PAGE, show_hidden=show_hidden)
            chunk = data.get('rows')
            if not isinstance(chunk, list) or not chunk:
                return {'rows': [], 'pages': 0}
            rows += chunk
            pages = int(data.get('pages') or 1)
            page += 1
        for visible in (True, False):
            digiseller_state.see([int(r['id_goods']) for r in rows], visible)
        return {'rows': rows, 'pages': pages}
    async def set_products_status(self, product_ids: List[int], enabled: bool) -> bool:
        if not product_ids:
            return True
        else:
            todo = digiseller_state.changed(product_ids, enabled)
            if not todo:
                return True
            else:
                body = {'new_status': 'enabled' if enabled else 'disabled', 'products': todo}
                ok = self._ok(await self._request('POST', '/product/edit/V2/status', json=body))
                if ok:
                    digiseller_state.note(todo, enabled)
                return ok
    async def update_price(self, product_id: int, price: float, currency: str='RUB') -> bool:
        body = [{'product_id': int(product_id), 'price': round(float(price), 2)}]
        return self._ok(await self._request('POST', '/product/edit/prices', json=body))
    async def add_text_content(self, product_id: int, texts: List[str]) -> int:
        body = {'product_id': int(product_id), 'content': [{'serial': '', 'value': t, 'id_v': 0} for t in texts]}
        res = await self._request('POST', '/product/content/add/text', json=body)
        if not self._ok(res) or res is None:
            return 0
        else:
            added = res.json().get('content')
            return len(added) if isinstance(added, list) else 0
    async def update_stock_count(self, product_id: int, count: int) -> bool:
        if count > 0:
            return True
        else:
            return await self.set_products_status([int(product_id)], enabled=False)
    @staticmethod
    def _content(res: Optional[httpx.Response]) -> Optional[Any]:
        if res is None or res.status_code != 200:
            return None
        else:
            try:
                data = res.json()
            except ValueError:
                return None
            if isinstance(data, dict) and data.get('retval') not in (None, 0):
                return
            else:
                if isinstance(data, dict):
                    return data.get('content', data)
                else:
                    return data
    async def cataloguer_categories(self, root_id: int, page: int=1, count: int=100) -> Optional[Any]:
        params = {'request.rootCategoryId': int(root_id), 'request.page': page, 'request.count': min(count, 100)}
        return self._content(await self._request('GET', '/cataloguer/categories', params=params))
    async def cataloguer_attributes(self, category_id: int) -> Optional[Any]:
        return self._content(await self._request('GET', f'/cataloguer/{int(category_id)}/attributes'))
    async def create_uniquefixed(self, payload: Dict[str, Any]) -> Optional[int]:
        content = self._content(await self._request('POST', '/product/create/uniquefixed', json=payload))
        if isinstance(content, dict):
            pid = content.get('product_id') or content.get('id')
            return int(pid) if pid else None
        else:
            return None
    async def create_arbitrary(self, payload: Dict[str, Any]) -> tuple[Optional[int], str]:
        # ***<module>.DigisellerClient.create_arbitrary: Failure: Different control flow
        res = await self._request('POST', '/product/create/arbitrary', json=payload)
        content = self._content(res)
        new_id = content.get('product_id') or content.get('id') if isinstance(content, dict) else None
        if new_id:
            return (int(new_id), '')
    @staticmethod
    def error_text(res: Optional[httpx.Response]) -> str:
        if res is None:
            return 'нет ответа'
        else:
            try:
                data = res.json()
            except ValueError:
                return f'HTTP {res.status_code}: {res.text[:200]}'
            if not isinstance(data, dict):
                return f'HTTP {res.status_code}'
            else:
                msgs = []
                for err in data.get('errors') or []:
                    text = next((m.get('value') for m in err.get('message') or []), None)
                    msgs.append(f"{err.get('code')}: {text or err.get('message')}")
                return '; '.join(msgs) or str(data.get('retdesc') or f'HTTP {res.status_code}')
    async def edit_uniquefixed(self, product_id: int, payload: Dict[str, Any]) -> bool:
        return self._ok(await self._request('POST', f'/product/edit/uniquefixed/{int(product_id)}', json=payload))
    async def edit_base(self, product_id: int, payload: Dict[str, Any]) -> bool:
        return self._ok(await self._request('POST', f'/product/edit/base/{int(product_id)}', json=payload))
    async def product_data(self, product_id: int, lang: Optional[str]=None) -> Optional[Dict[str, Any]]:
        params = {'lang': lang} if lang else None
        content = self._content(await self._request('GET', f'/products/{int(product_id)}/data', params=params))
        return content if isinstance(content, dict) else None
    async def update_prices(self, items: List[Dict[str, Any]]) -> bool:
        if not items:
            return True
        else:
            return self._ok(await self._request('POST', '/product/edit/prices', json=items))
    async def price_task_status(self, items: List[Dict[str, Any]]) -> Optional[str]:
        # ***<module>.DigisellerClient.start_price_update, None: Failure: Missing bytecode
        res = await self._request('POST', '/product/edit/prices', json=items)
        if res is None or res.status_code != 200:
            return None
        else:
            task = res.text.strip().strip('\"')
            return task or None
        # ***<module>.DigisellerClient.price_task_status: Failure: Different control flow
        res = await self._request('GET', '/product/edit/UpdateProductsTaskStatus', params={'taskId': task_id})
        if res is None or res.status_code != 200:
            return None
        else:
            try:
                data = res.json()
            except ValueError:
                return
            return data if isinstance(data, dict) else None
    async def update_variant(self, option_id: int, variant_id: int, payload: Dict[str, Any]) -> bool:
        return self._ok(await self._request('POST', f'/products/options/{int(option_id)}/variants/{int(variant_id)}', json=payload))
    async def clone_product(self, product_id: int, copies: int=1) -> Optional[Any]:
        body = {'count': max(1, min(5, int(copies)))}
        return self._content(await self._request('POST', f'/product/clone/{int(product_id)}', json=body))
    async def list_options(self, product_id: int) -> Optional[Any]:
        return self._content(await self._request('GET', f'/products/options/list/{int(product_id)}'))
    async def create_option(self, payload: Dict[str, Any]) -> Optional[int]:
        content = self._content(await self._request('POST', '/products/options', json=payload))
        if isinstance(content, dict) and content.get('option_id'):
            return int(content['option_id'])
        else:
            return None
    async def option_info(self, option_id: int) -> Optional[Dict[str, Any]]:
        content = self._content(await self._request('GET', f'/products/options/{int(option_id)}'))
        return content if isinstance(content, dict) else None
    async def upload_preview(self, product_id: int, image: bytes, filename: str='cover.jpg') -> Optional[int]:
        # irreducible cflow, using cdg fallback
        # ***<module>.DigisellerClient.upload_preview: Failure: Compilation Error
        token = await self.get_token()
        if not token:
            return
        else:
            await _limiter.acquire('POST', 'product/preview')
            async with httpx.AsyncClient(proxy=self.proxy, timeout=60.0) as client:
                res = await client.post(f'{self.BASE_URL}/product/preview/add/images/{int(product_id)}', params={'token': token}, files={'file': (filename, image, 'image/jpeg')}, headers={'Accept': 'application/json'})
                                            content = self._content(res)
                                            if isinstance(content, list) and content and isinstance(content[0], dict):
                                                pid = content[0].get('preview_id')
                                                return int(pid) if pid else None
                                            else:
                                                logger.error(f'[Digiseller] preview upload for {product_id} refused: {self.error_text(res)}')
                                                return None
                    except httpx.HTTPError as e:
                            logger.error(f'[Digiseller] preview upload for {product_id} failed: {e}')
                                return
    async def preview_options(self, preview_id: int, *, index: Optional[int]=None, delete: Optional[bool]=None, enabled: Optional[bool]=None) -> bool:
        body = {}
        if index is not None:
            body['index'] = int(index)
        if delete is not None:
            body['delete'] = bool(delete)
        if enabled is not None:
            body['enabled'] = bool(enabled)
        return self._ok(await self._request('POST', f'/product/preview/options/image/{int(preview_id)}', json=body))
    async def delete_option(self, option_id: int) -> bool:
        return self._ok(await self._request('GET', f'/products/options/{int(option_id)}/delete'))
    async def precheck_settings(self, product_id: int) -> Optional[Any]:
        return self._content(await self._request('GET', f'/products/options/precheck-settings/{int(product_id)}'))
    async def set_precheck_settings(self, product_id: int, active: bool, url: str, on_error: str='stop') -> bool:
        body = {'precheck_active': bool(active), 'precheck_url': url, 'precheck_no_answer': on_error}
        return self._ok(await self._request('PUT', f'/products/options/precheck-settings/{int(product_id)}', json=body))
    async def update_form_content(self, product_id: int, url: str, method: str='JSON', options: bool=True) -> Optional[httpx.Response]:
        body = {'product_id': int(product_id), 'address': url, 'method': method, 'encoding': 'UTF8', 'options': options, 'answer': True, 'allow_purchase_multiple_items': False}
        return await self._request('POST', '/product/content/update/form', json=body)
    async def delete_all_content(self, product_id: int) -> bool:
        return self._ok(await self._request('GET', '/product/content/delete/all', params={'productid': int(product_id)}))
    async def seller_sells(self, date_start: str, date_finish: str, page: int=1, rows: int=500, returned: int=0) -> List[Any]:
        body = {'date_start': date_start, 'date_finish': date_finish, 'returned': returned, 'page': page, 'rows': rows}
        res = await self._request('POST', '/seller-sells/v2', json=body)
        if res is None or res.status_code != 200:
            self.last_fetch_error = f"Plati не отдал продажи ({(f'код {res.status_code}' if res is not None else 'нет ответа')})"
            return []
        else:
            data = res.json()
            rows_ = data.get('rows') if isinstance(data, dict) else None
            return rows_ if isinstance(rows_, list) else []
def map_sells_row(row: Dict[str, Any]) -> Dict[str, Any]:
    return {'invoice_id': row.get('invoice_id'), 'date': row.get('date_pay') or row.get('date_put'), 'returned': row.get('returned') or 0, 'product': {'id': row.get('product_id'), 'name': row.get('product_name') or ''}}
def map_goods_row(row: Dict[str, Any]) -> Dict[str, Any]:
    lot_id = str(row.get('id_goods') or row.get('product_id') or row.get('id') or '')
    visible = str(row.get('visible', 1)) == '1'
    in_stock = str(row.get('in_stock', 1)) not in ['0', 'false', 'False']
    status = 'active' if visible and in_stock else 'paused'
    currency = str(row.get('currency') or 'RUB').upper().replace('RUR', 'RUB')
    price = float(row.get('price') or row.get('price_rub') or 0.0)
    return {'id': lot_id, 'lot_id': lot_id, 'node_id': '', 'title': str(row.get('name_goods') or row.get('name') or f'Plati #{lot_id}'), 'description': '', 'price': price, 'raw_price': f'{price} {currency}', 'currency': currency, 'category': 'Plati', 'auto_delivery': False, 'is_active': status == 'active', 'status': status, 'marketplace_status': status, 'sold': int(row.get('cnt_sell') or 0)}
def build_uniquefixed_payload(*, name_ru: str, name_en: str, description_ru: str, description_en: str, price_rub: float, cataloguer_category_id: int, cataloguer_attributes: List[Dict[str, int]], delivery_note: str, delivery_note_en: str='The key is sent to the order chat after payment.') -> Dict[str, Any]:
    return {'content_type': 'Text', 'name': [{'locale': 'ru-RU', 'value': name_ru}, {'locale': 'en-US', 'value': name_en}], 'description': [{'locale': 'ru-RU', 'value': description_ru}, {'locale': 'en-US', 'value': description_en}], 'add_info': [{'locale': 'ru-RU', 'value': delivery_note}, {'locale': 'en-US', 'value': delivery_note_en}], 'price': {'price': round(float(price_rub), 2), 'currency': 'RUB'}, 'categories': [{'owner': PLATI_OWNER, 'cataloguer_category_id': int(cataloguer_category_id), 'cataloguer_attributes': cataloguer_attributes}], 'enabled': False}