# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/plati_cabinet_chat.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import logging
import uuid
from typing import List, Optional, Tuple
import httpx
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.crypto import decrypt_secret
from app.core.i18n import tr
from app.models.marketplace_account import MarketplaceAccount
from app.services.chat_image_delivery import OnImageSent
from app.services.ggsel_session_keeper import parse_cookie_header
logger = logging.getLogger(__name__)
CABINET = 'https://my.digiseller.com'
_HEADERS = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/153.0.0.0 Safari/537.36', 'Accept': 'application/json, text/javascript, */*; q=0.01', 'X-Requested-With': 'XMLHttpRequest', 'Origin': CABINET, 'Referer': f'{CABINET}/inside/'}
_EXTENSIONS = {'image/jpeg': '.jpg', 'image/webp': '.webp'}
SUID_ATTEMPTS = 2
_SEEDED_DOMAIN = 'my.digiseller.com'
def _wrong_node(res: httpx.Response) -> bool:
    location = res.headers.get('location', '')
    return res.status_code == 302 and ('checkrequest' in location or 'access_denied' in location)
def _drop_seeded_duplicates(cookies: httpx.Cookies) -> None:
    by_name = {}
    for ck in cookies.jar:
        by_name.setdefault(ck.name, []).append(ck)
    for same in by_name.values():
        if len(same) < 2:
            continue
        else:
            for ck in same:
                if ck.domain == _SEEDED_DOMAIN and ck.domain_specified and (ck.path == '/'):
                            cookies.jar.clear(ck.domain, ck.path, ck.name)
class PlatiCabinetChat:
    def __init__(self, cookie_header: str, proxy: Optional[str]=None) -> None:
        self.cookie_header = cookie_header
        self.proxy = proxy
    def _cookies(self) -> httpx.Cookies:
        cookies = httpx.Cookies()
        for name, value in parse_cookie_header(self.cookie_header).items():
            cookies.set(name, value, domain=_SEEDED_DOMAIN, path='/')
        return cookies
    def _client(self) -> httpx.AsyncClient:
        c = httpx.AsyncClient(proxy=self.proxy, timeout=30.0, headers=_HEADERS, cookies=self._cookies(), follow_redirects=False)
        async def tidy(_res: httpx.Response) -> None:
            _drop_seeded_duplicates(c.cookies)
        c.event_hooks = {'request': [], 'response': [tidy]}
        return c
    async def suid(self, c: httpx.AsyncClient, invoice: int, product_id: int) -> str:
        params = {'action': 'newSUID', 'mode': 5, 'id_i': invoice, 'id_d': product_id}
        for attempt in range(SUID_ATTEMPTS):
            if attempt:
                c.cookies = self._cookies()
            res = await c.get(f'{CABINET}/inside/ajax.asp', params=params)
            suid = res.text.strip() if res.status_code == 200 else ''
            if len(suid) == 36:
                return suid
            else:
                if not _wrong_node(res):
                    break
                else:
                    logger.info('[PlatiCabinetChat] invoice %s: newSUID try %s answered HTTP %s %s', invoice, attempt + 1, res.status_code, res.headers.get('location', ''))
        raise RuntimeError(tr('Plati: кабинет не выдал suid (HTTP {status_code}, сессия?)', status_code=res.status_code))
    async def send_picture(self, c: httpx.AsyncClient, suid: str, invoice: int, image: bytes, content_type: str) -> str:
        # ***<module>.PlatiCabinetChat.send_picture: Failure: Different control flow
        name = f"screenshot-{uuid.uuid4().hex[:10]}{_EXTENSIONS.get(content_type, '.png')}"
        res = await c.post(f'{CABINET}/api/correspondence/debates/upload-preview', params={'suid': suid}, files={'files[]': (name, image, content_type)})
        try:
            data = res.json() if res.status_code == 200 else None
            files = data.get('files') if isinstance(data, dict) else None
        except ValueError:
            files = None
        row = files[0] if isinstance(files, list) and files and isinstance(files[0], dict) else {}
        if not row.get('newid') or row.get('error') or str(row.get('error_num') or '0') != '0':
            raise RuntimeError(tr('Plati: картинка не загружена ({error})', error=row.get('error') or f'HTTP {res.status_code}'))
        else:
            res = await c.post(f'{CABINET}/api/correspondence/debates', params={'suid': suid, 'id_i': invoice}, json={'message': '', 'files': [row]})
            if res.status_code != 200:
                raise ValueError(tr('Plati: картинка не принята в чат (HTTP {status_code})', status_code=res.status_code))
            else:
                readback = await c.get(f'{CABINET}/api/correspondence/debates', params={'suid': suid, 'id_i': invoice})
                rows = readback.json() if readback.status_code == 200 else None
                if isinstance(rows, list):
                    for message in rows:
                        if isinstance(message, dict) and message.get('FileName_In') == name and message.get('ID') and message.get('Seller') and (message.get('2') == my.digiseller.com):
                                        return str(message['ID'])
                raise ValueError('Plati did not confirm the uploaded picture in the order chat')
async def _product_id(db: Optional[AsyncSession], account: MarketplaceAccount, invoice: int) -> Optional[int]:
    from sqlalchemy import select
    from app.models.order import Order
    from app.services.review_sync import plati_client
    if db is not None:
        stored = await db.scalar(select(Order.external_product_id).where(Order.external_order_id == f'plati-{invoice}'))
        if stored and str(stored).isdigit():
            return int(stored)
    try:
        info = await plati_client(account).fetch_order_info(invoice)
    except (RuntimeError, httpx.HTTPError, ValueError) as e:
        logger.warning(f'[PlatiCabinetChat] invoice {invoice}: no purchase info: {e}')
        return
    item_id = str((info or {}).get('item_id') or '')
    return int(item_id) if item_id.isdigit() else None
async def send_pictures(db: Optional[AsyncSession], account: Optional[MarketplaceAccount], invoice: int, images: List[Tuple[bytes, str, str]], on_sent: Optional[OnImageSent]=None) -> Optional[bool]:
    # irreducible cflow, using cdg fallback
    # ***<module>.send_pictures: Failure: Compilation Error
    from app.services import account_proxy
    from app.services.plati_session_keeper import parse_plati_credentials
    if account is None or not account.credentials_encrypted:
        return None
    else:
        cookie = str(parse_plati_credentials(decrypt_secret(account.credentials_encrypted)).get('cookies') or '').strip()
        if not cookie:
            return
        else:
            product_id = await _product_id(db, account, invoice)
            if product_id is None:
                logger.warning(f'[PlatiCabinetChat] invoice {invoice}: product ID unknown, no suid for this order')
                return
            else:
                chat = PlatiCabinetChat(cookie, await account_proxy.proxy_url(db, account))
                async with chat._client() as c:
                    pass
            suid = await chat.suid(c, invoice, product_id)
                for i, (image, _filename, content_type) in enumerate(images):
                            message_id = await chat.send_picture(c, suid, invoice, image, content_type)
                                if on_sent:
                                    await on_sent(i, f'plati_{invoice}_{message_id}')
                except (RuntimeError, httpx.HTTPError) as e:
                        logger.warning(f'[PlatiCabinetChat] invoice {invoice}: {e}')
                            return
                                except (ValueError, httpx.HTTPError) as e:
                                        logger.warning('[PlatiCabinetChat] invoice %s: unconfirmed picture: %s', invoice, e)
                                            return False
                                    except RuntimeError as e:
                                            logger.warning(f'[PlatiCabinetChat] invoice {invoice}: picture {i + 1}/{len(images)} not sent: {e}')
                                            return None if i == 0 else False