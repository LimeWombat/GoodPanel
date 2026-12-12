# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/chat_dispatch.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import asyncio
import logging
import os
from contextvars import ContextVar
from pathlib import Path
from typing import Dict, List, Optional, Tuple
import httpx
from sqlalchemy.ext.asyncio import AsyncSession
from app.connectors.digiseller_client import DigisellerClient, clean_invoice_id
from app.core.config import settings
from app.core.crypto import decrypt_secret
from app.core.i18n import tr, tr_is, tr_key
from app.core.shared_transport import get_shared_client
from app.models.chat import ChatConversation, ChatMessage
from app.models.marketplace_account import MarketplaceAccount
from app.models.order import Order
from app.services import account_proxy
from app.services.chat_attachments import IMAGE_PLACEHOLDER, parse_attachments
from app.services.chat_image_delivery import ImageProgress, OnImageSent
from app.services.ggsel_client_factory import ggsel_client_for
logger = logging.getLogger(__name__)
CHAT_IMAGE_HOSTS: Tuple[Tuple[str, str, Dict[str, str]], ...] = (('Catbox', 'https://catbox.moe/user/api.php', {}), ('Litterbox', 'https://litterbox.catbox.moe/resources/internals/api.php', {'time': '72h'}))
_failure: ContextVar[Optional[str]] = ContextVar('chat_send_failure', default=None)
PICTURE_UNREADABLE = tr_key('картинку не удалось прочитать — прикрепите её ещё раз')
PICTURE_HOST_REFUSED = tr_key('хостинг картинок не принял файл — попробуйте позже')
NO_ACCOUNT_KEY = tr_key('у аккаунта площадки нет ключа — подключите аккаунт заново')
FUNPAY_PICTURE_REFUSED = tr_key('FunPay не принял картинку')
GGSEL_PICTURE_UNCONFIRMED = tr_key('GGSel не подтвердил картинку — проверьте чат на сайте перед повтором')
NO_BOT_TOKEN = tr_key('не задан токен Telegram-бота')
def failed(reason_key: str) -> bool:
    _failure.set(tr(reason_key))
    return False
def take_failure() -> Optional[str]:
    reason = _failure.get()
    _failure.set(None)
    return reason
class ChatDispatchMixin:
    @classmethod
    async def _dispatch_to_marketplace(cls, db: AsyncSession, conv: ChatConversation, content: str, attachments: Optional[str], target_order_id: Optional[int], is_auto: bool=False, message: Optional[ChatMessage]=None) -> bool:
        # irreducible cflow, using cdg fallback
        # ***<module>.ChatDispatchMixin._dispatch_to_marketplace: Failure: Compilation Error
        _failure.set(None)
        account = None
        if conv.marketplace_account_id:
            account = await db.get(MarketplaceAccount, conv.marketplace_account_id)
        target_inv_id = None
        if target_order_id:
            target_order = await db.get(Order, target_order_id)
            if target_order and target_order.external_order_id:
                    target_inv_id = str(target_order.external_order_id).replace('gg-', '').replace('fp-', '').strip()
        delivery_ok = False
        ext_id = conv.external_chat_id
        progress = ImageProgress(db, message)
        image_urls = [a['url'] for a in parse_attachments(attachments) if not a.get('sent_key')]
        if attachments and (not image_urls) and tr_is(IMAGE_PLACEHOLDER, (content or '').strip()):
            return True
        else:
            if attachments and (not image_urls) and (not content.strip()):
                return True
            else:
                if image_urls and tr_is(IMAGE_PLACEHOLDER, (content or '').strip()):
                        content = ''
            if conv.marketplace == 'funpay':
                delivery_ok = await cls._send_funpay_message(account=account, node_or_order_id=ext_id, content=content, image_sources=image_urls)
                    return delivery_ok
                if conv.marketplace in ('ggsel', 'digiseller'):
                    clean_inv = None
                    if conv.marketplace == 'ggsel':
                        clean_inv = target_inv_id
                        if not clean_inv or not clean_inv.isdigit():
                            orders = await cls.get_conversation_orders(db, conv)
                            if orders and orders[0].external_order_id:
                                    clean_inv = str(orders[0].external_order_id).replace('gg-', '').strip()
                        if not clean_inv or not clean_inv.isdigit():
                            clean_inv = ext_id.replace('gg-', '').strip()
                        if image_urls:
                            native = await cls._send_ggsel_native(account, clean_inv, content, image_urls, progress.confirm)
                            if native is not None:
                                return native
                        if image_urls:
                            from app.services import plati_cabinet_chat
                            from app.services.plati_site_chats import PlatiSiteChats
                            images = []
                            for src in image_urls:
                                    image = await cls._read_chat_image(src)
                                    if not image:
                                        logger.warning('[ChatSync] Chat picture not readable; Plati message not sent')
                                        return failed(PICTURE_UNREADABLE)
                                        images.append(image)
                                    if ext_id.startswith('platichat-'):
                                        native = await PlatiSiteChats.send_images(db, account, ext_id, content, images, progress.confirm)
                                        native = await plati_cabinet_chat.send_pictures(db, account, clean_invoice_id(ext_id), images, progress.confirm)
                                        if native:
                                            if content.strip():
                                                return await cls._send_digiseller_message(account, ext_id, content, is_auto=is_auto)
                                                return True
                                            if native is not None:
                                                return native
                                                gg_content = content
                                                if image_urls:
                                                    anon_urls = []
                                                    for url in image_urls:
                                                            anon_url = await cls._upload_to_anonymous_cdn(url)
                                                            if not anon_url:
                                                                logger.warning('[ChatSync] Anonymous CDN upload unavailable; message with an image not sent')
                                                                return failed(PICTURE_HOST_REFUSED)
                                                                anon_urls.append(anon_url)
                                                            lines = '\n'.join((tr('Вложение: {u}', u=u) for u in anon_urls))
                                                            gg_content = f'{content}\n\n{lines}' if content else lines
                                                                if conv.marketplace == 'ggsel':
                                                                    delivery_ok = await cls._send_ggsel_message(account, clean_inv or '', gg_content)
                                                                        return delivery_ok
                                                                    if ext_id.startswith('platichat-'):
                                                                        from app.services.plati_site_chats import PlatiSiteChats
                                                                        delivery_ok = await PlatiSiteChats.send(db, account, ext_id, gg_content)
                                                                            return delivery_ok
                                                                        delivery_ok = await cls._send_digiseller_message(account, ext_id, gg_content, is_auto=is_auto)
                                                                            return delivery_ok
                    if conv.marketplace == 'telegram':
                        delivery_ok = await cls._send_telegram_message(ext_id, content)
                            return delivery_ok
                        delivery_ok = True
                            return delivery_ok
                                        except Exception as send_err:
                                                logger.error(f'[ChatSync] Error dispatching message to {conv.marketplace} #{ext_id}: {send_err}', exc_info=True)
                                                _failure.set(tr('ошибка связи с площадкой ({type_name})', type_name=type(send_err).__name__))
                                                delivery_ok = False
                                                    return delivery_ok
    @classmethod
    async def _read_chat_image(cls, image_source: str) -> Optional[Tuple[bytes, str, str]]:
        if not image_source or not str(image_source).strip():
            return None
        else:
            src = str(image_source).strip()
            local_path = src
            if '/static/' in src or src.startswith('/static/'):
                clean_rel = src.split('/static/')[(-1)]
                cand = os.path.join(settings.UPLOADS_DIR, clean_rel)
                if os.path.exists(cand):
                    local_path = cand
            img_bytes = None
            filename = 'screenshot.png'
            content_type = 'image/png'
            if os.path.exists(local_path):
                ext = os.path.splitext(local_path)[1].lower()
                if ext in ['.jpg', '.jpeg']:
                    content_type = 'image/jpeg'
                    filename = 'screenshot.jpg'
                else:
                    if ext == '.webp':
                        content_type = 'image/webp'
                        filename = 'screenshot.webp'
                img_bytes = await asyncio.to_thread(Path(local_path).read_bytes)
            else:
                if src.startswith('http://') or src.startswith('https://'):
                    r = await get_shared_client().get(src, timeout=10.0)
                    if r.status_code == 200:
                        img_bytes = r.content
            return (img_bytes, filename, content_type) if img_bytes else None
    @classmethod
    async def _upload_to_anonymous_cdn(cls, image_source: str) -> Optional[str]:
        # irreducible cflow, using cdg fallback
        # ***<module>.ChatDispatchMixin._upload_to_anonymous_cdn: Failure: Compilation Error
        image = await cls._read_chat_image(image_source)
        if not image:
            return
            img_bytes, filename, content_type = image
            client = get_shared_client()
            for host, url, extra in CHAT_IMAGE_HOSTS:
                        data = {'reqtype': 'fileupload'} + extra
                        files = {'fileToUpload': (filename, img_bytes, content_type)}
                        res = await client.post(url, data=data, files=files, timeout=12.0)
                        if res.status_code == 200 and res.text.startswith('http'):
                            return res.text.strip()
                            logger.warning(f'[ChatSync] {host} refused the upload: HTTP {res.status_code} {res.text[:120]!r}')
                        return None
                                except Exception as c_err:
                                        logger.warning(f'[ChatSync] {host} upload failed: {c_err}')
                                            pass
                        except Exception as e:
                                logger.warning(f'[ChatSync] Error uploading to anonymous CDN: {e}')
    @classmethod
    async def _send_funpay_message(cls, account: Optional[MarketplaceAccount], node_or_order_id: str, content: str, image_sources: Optional[List[str]]=None) -> bool:
        golden_key = ''
        proxy = None
        acc_id = 0
        if account:
            acc_id = account.id
            golden_key = decrypt_secret(account.credentials_encrypted) or ''
            proxy = await account_proxy.proxy_url(None, account)
        if not golden_key:
            logger.warning('[ChatSync] No golden_key available for FunPay message dispatch')
            return failed(NO_ACCOUNT_KEY)
        else:
            from app.services.order_sync_watcher import OrderSyncWatcher
            connector = await OrderSyncWatcher._get_funpay_connector(acc_id, golden_key, proxy)
            clean_node = str(node_or_order_id).replace('fp-', '').strip()
            image_ids = []
            for source in image_sources or []:
                try:
                    file_id = await connector.upload_chat_image(source)
                except Exception as img_err:
                    logger.warning(f'[ChatSync] Failed uploading native FunPay image: {img_err}')
                    file_id = None
                if not file_id or not str(file_id).isdigit():
                    logger.warning('[ChatSync] FunPay did not take the picture; message with an image not sent')
                    return failed(FUNPAY_PICTURE_REFUSED)
                else:
                    logger.info(f'[ChatSync] Native FunPay image uploaded: fileId={file_id}')
                    image_ids.append(int(file_id))
            sent_key = (clean_node, content.strip())
            text_already_sent = sent_key in cls._funpay_text_without_pictures
            if content.strip() and (not text_already_sent):
                if not await connector.send_chat_message(clean_node, content):
                    return False
            for image_id in image_ids:
                if not await connector.send_chat_message(clean_node, '', image_id=image_id):
                    if content.strip():
                        cls._funpay_text_without_pictures[sent_key] = None
                        while len(cls._funpay_text_without_pictures) > 200:
                            cls._funpay_text_without_pictures.pop(next(iter(cls._funpay_text_without_pictures)))
                    return False
            cls._funpay_text_without_pictures.pop(sent_key, None)
            return bool(content.strip() or image_ids)
    @classmethod
    async def _send_ggsel_message(cls, account: Optional[MarketplaceAccount], invoice_id: str, content: str) -> bool:
        if not account or not account.credentials_encrypted:
            return failed(NO_ACCOUNT_KEY)
        else:
            raw_key = decrypt_secret(account.credentials_encrypted)
            if not raw_key:
                return failed(NO_ACCOUNT_KEY)
            else:
                client = await ggsel_client_for(account, raw_key=raw_key, with_seller_id=False)
                clean_inv_id = str(invoice_id).replace('gg-', '').replace('gg_', '').replace('#', '').strip()
                return await client.send_order_message(invoice_id=clean_inv_id, message=content, seller_id=account.seller_id)
    @classmethod
    async def _send_ggsel_native(cls, account: Optional[MarketplaceAccount], invoice_id: str, content: str, image_sources: List[str], on_sent: Optional[OnImageSent]=None) -> Optional[bool]:
        # irreducible cflow, using cdg fallback
        # ***<module>.ChatDispatchMixin._send_ggsel_native: Failure: Compilation Error
        if not account or not account.credentials_encrypted:
            return None
        else:
            raw_key = decrypt_secret(account.credentials_encrypted)
            if not raw_key:
                return
            else:
                client = await ggsel_client_for(account, raw_key=raw_key)
                if not client.cookies:
                    return
                else:
                    images = []
                    for src in image_sources:
                        image = await cls._read_chat_image(src)
                        if not image:
                            logger.warning('[ChatSync] Chat picture not readable; GGSel message not sent')
                            return failed(PICTURE_UNREADABLE)
                        else:
                            images.append(image)
                    try:
                        chat_id = (await client.fetch_web_order(invoice_id)).get('chat_id')
                    except (RuntimeError, httpx.HTTPError) as e:
                        logger.warning(f'[ChatSync] GGSel order #{invoice_id} not read from the office: {e}')
                        return
                    if not chat_id:
                        logger.warning(f'[ChatSync] GGSel order #{invoice_id} has no office chat; pictures go as links')
                        return
                    else:
                        for i, (img_bytes, _filename, content_type) in enumerate(images):
                            pass
                    sent = await client.send_conversation_image(int(chat_id), img_bytes, content_type)
                        if not sent.get('id'):
                            logger.warning('[ChatSync] GGSel did not confirm the picture for #%s', invoice_id)
                            return failed(GGSEL_PICTURE_UNCONFIRMED)
                        else:
                            if on_sent:
                                await on_sent(i, f"gg_{invoice_id}_{sent['id']}")
                if content.strip():
                    return await cls._send_ggsel_message(account, invoice_id, content)
                else:
                    return True
                        except httpx.HTTPError as e:
                                logger.warning('[ChatSync] GGSel picture response lost for #%s: %s', invoice_id, e)
                                return failed(GGSEL_PICTURE_UNCONFIRMED)
                            except RuntimeError as e:
                                    logger.warning(f'[ChatSync] GGSel refused picture {i + 1}/{len(images)} for #{invoice_id}: {e}')
                                    return None if i == 0 else False
    @classmethod
    async def _send_digiseller_message(cls, account: Optional[MarketplaceAccount], invoice_id: str, content: str, is_auto: bool=False) -> bool:
        if not account or not account.credentials_encrypted:
            return failed(NO_ACCOUNT_KEY)
        else:
            raw_key = decrypt_secret(account.credentials_encrypted)
            if not raw_key:
                return failed(NO_ACCOUNT_KEY)
            else:
                client = DigisellerClient(seller_id=int(account.seller_id or 0), api_key=raw_key)
                return await client.send_order_message(invoice_id, content, is_auto=is_auto)
    @classmethod
    async def _send_telegram_message(cls, chat_id: str, content: str) -> bool:
        token = settings.TELEGRAM_BOT_TOKEN
        if not token:
            return failed(NO_BOT_TOKEN)
        else:
            try:
                from app.services import telegram_http
                res = await telegram_http.post(token, 'sendMessage', {'chat_id': chat_id, 'text': content}, direct=get_shared_client())
                return res.status_code == 200
            except (httpx.HTTPError, OSError, ImportError) as e:
                logger.error(f'[ChatSync] Telegram send error: {type(e).__name__}')
                return False