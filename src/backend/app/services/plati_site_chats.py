# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/plati_site_chats.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import asyncio
import hashlib
import html
import logging
import re
import time
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple
import httpx
from sqlalchemy.ext.asyncio import AsyncSession
from app.core import client_pool
from app.core.crypto import decrypt_secret
from app.core.i18n import tr
from app.models.chat import ChatConversation
from app.models.marketplace_account import MarketplaceAccount
from app.services.chat_image_delivery import OnImageSent, is_sent_image
from app.services.ggsel_session_keeper import parse_cookie_header
logger = logging.getLogger(__name__)
TAB_URL = 'https://my.digiseller.com/inside/messages.asp?tab=chat'
_SIGN_RE = re.compile('messengerSign:\\s*\'([0-9A-Fa-f]+)\'')
SIGN_RETRY_S = 3.0
SIGN_ATTEMPTS = 3
CLIENT_RETIRE_S = 120.0
CHAT_API = 'https://chat.digiseller.com/asp/'
CHAT_PREFIX = 'platichat-'
POLL_SECONDS = 60
_HEADERS = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/153.0.0.0 Safari/537.36', 'Origin': 'https://my.digiseller.com', 'Referer': 'https://my.digiseller.com/'}
def chat_id_of(guest: Dict[str, Any]) -> Optional[str]:
    kind, gid = (str(guest.get('type') or ''), guest.get('id'))
    if kind not in ('id_g', 'id_ga') or not gid:
        return None
    else:
        return f'{CHAT_PREFIX}{kind}-{int(gid)}'
def guest_of(chat_id: str) -> Optional[Tuple[str, int]]:
    m = re.fullmatch(f'{CHAT_PREFIX}(id_ga?)-(\\d+)', chat_id or '')
    return (m.group(1), int(m.group(2))) if m else None
def plain_text(raw: Any) -> str:
    text = re.sub('<br\\s*/?>', '\n', str(raw or ''), flags=re.I)
    return html.unescape(re.sub('<[^>]+>', '', text)).strip()
def own_file(m: Dict[str, Any], own: set[str]) -> bool:
    name = str(m.get('file_url') or '').split('?')[0].rsplit('/', 1)[(-1)]
    return bool(name) and name in own
def message_fields(m: Dict[str, Any]) -> Optional[Tuple[str, str, bool, bool, datetime]]:
    if not m.get('id'):
        return
    else:
        text = plain_text(m.get('message'))
        if m.get('file_url'):
            text = f"{text}\n{m['file_url']}".strip()
        if not text:
            return
        else:
            item = plain_text(m.get('item_desc'))
            if item and m.get('id_d'):
                    text = tr('{text}\n— товар: {item} (#{id_d})', text=text, item=item, id_d=m['id_d'])
            is_buyer = m.get('sender') == 'g'
            is_read = str(m.get('date_view') or 'no') != 'no' if is_buyer else True
            try:
                created = datetime.fromtimestamp(int(m['ts']) / 1000, tz=timezone.utc)
            except (KeyError, TypeError, ValueError):
                created = datetime.now(timezone.utc)
            return (str(m['id']), text, is_buyer, is_read, created)
def guest_signature(guest: Dict[str, Any]) -> str:
    return f"{guest.get('lastDate')}|{guest.get('isNewMessage')}"
class PlatiSiteChatClient:
    # ***<module>.PlatiSiteChatClient: Failure: Different bytecode
    def __init__(self, cookie_header: str, proxy: Optional[str]=None) -> None:
        self.cookie_header = cookie_header
        self.proxy = proxy
        self.messenger_sign = None
        self.id_s = None
        self.uid = None
    def _client_kwargs(self) -> Dict[str, Any]:
        return {'proxy': self.proxy, 'timeout': 20.0, 'headers': _HEADERS, 'follow_redirects': True}
    def _pool_key(self) -> Tuple[str, str, Optional[str]]:
        return ('plati-site-chats', hashlib.sha256(self.cookie_header.encode()).hexdigest()[:16], self.proxy)
    def _client(self) -> httpx.AsyncClient:
        client = client_pool.pooled_client(self._pool_key(), self._client_kwargs)
        client.cookies.clear()
        return client
    def _new_client(self) -> httpx.AsyncClient:
        return httpx.AsyncClient(**self._client_kwargs())
    def close(self) -> None:
        client_pool.retire(self._pool_key(), CLIENT_RETIRE_S)
    async def start(self, c: httpx.AsyncClient, last: Optional[httpx.Response]) -> httpx.Response:
        # ***<module>.PlatiSiteChatClient._tab, None: Failure: Missing bytecode
        if last is not None and last.is_redirect:
                logger.info('[PlatiSiteChats] tab answered HTTP %s %s', last.status_code, last.headers.get('location', ''))
        if last is None or last.is_redirect:
            c.cookies.clear()
            return await c.get(TAB_URL, headers={'Cookie': self.cookie_header, 'Accept': 'text/html'}, follow_redirects=False)
        else:
            for name, value in parse_cookie_header(self.cookie_header).items():
                if name not in c.cookies:
                    c.cookies.set(name, value, domain='my.digiseller.com', path='/')
            return await c.get(TAB_URL, headers={'Accept': 'text/html'}, follow_redirects=False)
        # irreducible cflow, using cdg fallback
        # ***<module>.PlatiSiteChatClient.start: Failure: Compilation Error
        async with self._new_client() as c:
            if not self.messenger_sign:
                page = await self._tab(c, None)
                found = _SIGN_RE.search(page.text)
                for attempt in range(1, SIGN_ATTEMPTS):
                    if found:
                        break
                    else:
                        await asyncio.sleep(SIGN_RETRY_S)
                        page = await self._tab(c, page)
                        found = _SIGN_RE.search(page.text)
                        if found:
                            logger.info('[PlatiSiteChats] messengerSign found on read %s', attempt + 1)
                if not found:
                    raise RuntimeError(tr('Plati: на вкладке чатов нет messengerSign (HTTP {status_code}, сессия?)', status_code=page.status_code))
                else:
                    self.messenger_sign = found.group(1)
            res = await c.get(CHAT_API + 'BootstrapSellerCors.ashx', params={'messenger_sign': self.messenger_sign})
                    data = res.json() if res.status_code == 200 else {}
                    if not isinstance(data, dict) or not data.get('id_s') or (not data.get('sign')):
                        self.messenger_sign = None
                        raise RuntimeError(tr('Plati: мессенджер не открылся (HTTP {status_code})', status_code=res.status_code))
                    else:
                        self.id_s, self.uid = (int(data['id_s']), str(data['sign']))
        # ***<module>.PlatiSiteChatClient._get, None: Failure: Missing bytecode
        if self.uid is None:
            await self.start()
        async with self._client() as c:
            res = await c.get(CHAT_API + path, params={**params, 'id_s': self.id_s, 'uid': self.uid})
        if res.status_code != 200:
            self.uid = None
            raise RuntimeError(tr('Plati чаты: {path} HTTP {status_code}', path=path, status_code=res.status_code))
        else:
            return res.json()
    async def guests(self) -> List[Dict[str, Any]]:
        rows = await self._get('GuestsCors.ashx', {'ver': 2, 'archiv': 0, 'only_new': 0, 'lang': 'ru-RU'})
        if isinstance(rows, list):
            return [g for g in rows if isinstance(g, dict)]
        else:
            return []
    async def upload(self, guest: Dict[str, Any]) -> List[Dict[str, Any]]:
        # ***<module>.PlatiSiteChatClient.messages, None: Failure: Missing bytecode
        kind, gid = (guest.get('type'), guest.get('id'))
        rows = await self._get('MessagesCors.ashx', {'id_g': gid if kind == 'id_g' else 0, 'id_ga': gid if kind == 'id_ga' else 0, 'who': 's', 'sign': guest.get('sign'), 'lang': 'ru-RU'})
        return [m for m in rows if isinstance(m, dict)] if isinstance(rows, list) else []
        # ***<module>.PlatiSiteChatClient.upload: Failure: Different control flow
        if self.uid is None:
            await self.start()
        async with self._client() as c:
            res = await c.post(CHAT_API + 'UploadPreviewSellerCors.ashx', params={'id_s': self.id_s, 'uid': self.uid}, files={'files[]': (filename, image, content_type)})
        try:
            data = res.json() if res.status_code == 200 else None
            files = data.get('files') if isinstance(data, dict) else None
        except ValueError:
            files = None
        row = files[0] if isinstance(files, list) and files and isinstance(files[0], dict) else {}
        if not row.get('newid') or row.get('error') or str(row.get('error_num') or '0') != '0':
            raise RuntimeError(tr('Plati чаты: картинка не загружена ({error})', error=row.get('error') or f'HTTP {res.status_code}'))
        else:
            return (str(row['newid']), str(row.get('name') or filename))
    async def send(self, guest: Dict[str, Any], text: str, file: Optional[Tuple[str, str]]=None) -> bool:
        if self.uid is None:
            await self.start()
        kind, gid = (guest.get('type'), guest.get('id'))
        body = {'id_s': self.id_s, 'id_g': gid if kind == 'id_g' else 0, 'id_ga': gid if kind == 'id_ga' else 0, 'message': text, 'sign': guest.get('sign'), 'uid': self.uid, 'messenger_sign': self.messenger_sign}
        if file:
            body['file_id'], body['file_name'] = file
        async with self._client() as c:
            res = await c.post(CHAT_API + 'SendMessageSCors.ashx', data=body)
        if res.status_code != 200:
            logger.warning(f'[PlatiSiteChats] send to {kind}-{gid}: HTTP {res.status_code} {res.text[:200]}')
        return res.status_code == 200
    async def mark_seen(self, guest: Dict[str, Any]) -> None:
        await self._get('SetMsgsViewedCors.ashx', {'vt': 's', 'sign': guest.get('sign'), 'ct': guest.get('type'), 'cid': guest.get('id')})
class PlatiSiteChats:
    _clients: Dict[int, PlatiSiteChatClient] = {}
    _last_poll: Dict[int, float] = {}
    _signatures: Dict[str, str] = {}
    _alerted: Dict[str, None] = {}
    _no_cookie_logged: set[int] = set()
    @classmethod
    async def _client_for(cls, db: Optional[AsyncSession], account: MarketplaceAccount) -> Optional[PlatiSiteChatClient]:
        from app.services import account_proxy
        from app.services.plati_session_keeper import parse_plati_credentials
        raw = decrypt_secret(account.credentials_encrypted) if account.credentials_encrypted else None
        cookie = str(parse_plati_credentials(raw).get('cookies') or '').strip()
        if not cookie:
            if account.id not in cls._no_cookie_logged:
                cls._no_cookie_logged.add(account.id)
                logger.warning(f'[PlatiSiteChats] account {account.id}: no my.digiseller.com cookie, «Чаты» tab not read')
            return None
        else:
            client = cls._clients.get(account.id)
            if client is None or client.cookie_header != cookie:
                sign = client.messenger_sign if client is not None else None
                if client is not None:
                    client.close()
                client = PlatiSiteChatClient(cookie, await account_proxy.proxy_url(db, account))
                client.messenger_sign = sign
                cls._clients[account.id] = client
            return client
    @classmethod
    async def sync(cls, db: AsyncSession, account: MarketplaceAccount, force: bool=False) -> int:
        now = time.time()
        if not force and now - cls._last_poll.get(account.id, 0.0) < POLL_SECONDS:
            return 0
        else:
            cls._last_poll[account.id] = now
            client = await cls._client_for(db, account)
            if client is None:
                return 0
            else:
                new_total = 0
                for guest in await client.guests():
                    chat_id = chat_id_of(guest)
                    if chat_id is None:
                        continue
                    else:
                        sig = guest_signature(guest)
                        if cls._signatures.get(chat_id) == sig:
                            continue
                        else:
                            try:
                                new_total += await cls.read_guest(db, account, client, guest)
                                cls._signatures[chat_id] = sig
                            except Exception as e:
                                logger.warning(f'[PlatiSiteChats] chat {chat_id} failed: {e}', exc_info=True)
                                pass
                            else:
                                pass
                return new_total
    @classmethod
    async def read_guest(cls, db: AsyncSession, account: MarketplaceAccount, client: PlatiSiteChatClient, guest: Dict[str, Any]) -> int:
        from app.services.chat_sync_service import ChatSyncService
        chat_id = chat_id_of(guest)
        if chat_id is None:
            return 0
        else:
            email = str(guest.get('email') or '').strip().lower()
            buyer = email if '@' in email else str(guest.get('name') or tr('Покупатель Plati'))
            conv = None
            fresh = []
            new_count = 0
            for m in await client.messages(guest):
                fields = message_fields(m)
                if fields is None:
                    continue
                else:
                    m_id, text, is_buyer, is_read, created = fields
                    if not is_buyer:
                        if await is_sent_image(db, account.id, f'platichat_{m_id}'):
                            continue
                    ext_id = f'platichat_{m_id}'
                    conv, _, is_new = await ChatSyncService.ingest_incoming_message(db=db, marketplace='digiseller', external_chat_id=chat_id, buyer_id=buyer, buyer_name=buyer, content=text, external_message_id=ext_id, marketplace_account_id=account.id, created_at=created, sender_type='buyer' if is_buyer else 'seller', sender_name=buyer if is_buyer else tr('Вы'), is_read=is_read, auto_commit=False)
                    if is_new:
                        new_count += 1
                        if is_buyer and (not is_read) and (datetime.now(timezone.utc) - created < timedelta(hours=24)):
                                    fresh.append((ext_id, text))
            await db.commit()
            if conv is not None and fresh:
                    cls._alert(buyer, fresh)
            return new_count
    @classmethod
    def _alert(cls, buyer: str, messages: List[Tuple[str, str]]) -> None:
        from app.core.background import spawn
        from app.services.plati_chats import PLATI_MESSAGES_URL, _send_alert
        texts = []
        for ext_id, text in messages:
            if ext_id not in cls._alerted:
                cls._alerted[ext_id] = None
                texts.append(text)
        while len(cls._alerted) > 5000:
            cls._alerted.pop(next(iter(cls._alerted)))
        if texts:
            spawn(_send_alert(buyer, texts, tr('без заказа (вкладка «Чаты» Plati)'), PLATI_MESSAGES_URL), name='plati-site-chat-alert')
    @classmethod
    async def _guest(cls, client: PlatiSiteChatClient, chat_id: str) -> Optional[Dict[str, Any]]:
        wanted = guest_of(chat_id)
        if wanted is None:
            return
        else:
            for guest in await client.guests():
                if (guest.get('type'), guest.get('id')) == wanted:
                    return guest
            return None
    @classmethod
    async def send(cls, db: Optional[AsyncSession], account: Optional[MarketplaceAccount], chat_id: str, text: str) -> bool:
        if account is None:
            return False
        else:
            client = await cls._client_for(db, account)
            guest = await cls._guest(client, chat_id) if client else None
            if client is None or guest is None:
                logger.warning(f'[PlatiSiteChats] {chat_id}: chat not found in the «Чаты» tab, reply not sent')
                return False
            else:
                return await client.send(guest, text)
    @classmethod
    async def send_images(cls, db: Optional[AsyncSession], account: Optional[MarketplaceAccount], chat_id: str, text: str, images: List[Tuple[bytes, str, str]], on_sent: Optional[OnImageSent]=None) -> Optional[bool]:
        # irreducible cflow, using cdg fallback
        # ***<module>.PlatiSiteChats.send_images: Failure: Compilation Error
        if account is None:
            return
        else:
            try:
                client = await cls._client_for(db, account)
                guest = await cls._guest(client, chat_id) if client else None
            except (RuntimeError, httpx.HTTPError, ValueError) as e:
                logger.warning('[PlatiSiteChats] %s: messenger unavailable before send: %s', chat_id, e)
                return
            if client is None or guest is None:
                return None
            else:
                for i, (image, filename, content_type) in enumerate(images):
                    file = await client.upload(image, filename, content_type)
                        if not await client.send(guest, '', file=file):
                            return False
                            rows = await client.messages(guest)
                                confirmed = next((m for m in rows if m.get('sender') == 's' and own_file(m, {file[0]}) and m.get('id')), None)
                                if confirmed is None:
                                    logger.warning('[PlatiSiteChats] %s: uploaded picture not confirmed by chat readback', chat_id)
                                    return False
                                else:
                                    if on_sent:
                                        await on_sent(i, f"platichat_{confirmed['id']}")
                return await client.send(guest, text) if text.strip() else True
                        except (RuntimeError, httpx.HTTPError) as e:
                                logger.warning(f'[PlatiSiteChats] {chat_id}: picture {i + 1}/{len(images)} not uploaded: {e}')
                                return None if i == 0 else False
                            except (RuntimeError, httpx.HTTPError, ValueError) as e:
                                    logger.warning('[PlatiSiteChats] %s: picture send not confirmed: %s', chat_id, e)
                                        return False
    @classmethod
    async def mark_seen(cls, db: AsyncSession, conv: ChatConversation) -> None:
        account = await db.get(MarketplaceAccount, conv.marketplace_account_id) if conv.marketplace_account_id else None
        client = await cls._client_for(db, account) if account else None
        guest = await cls._guest(client, conv.external_chat_id) if client else None
        if client is not None and guest is not None:
                await client.mark_seen(guest)