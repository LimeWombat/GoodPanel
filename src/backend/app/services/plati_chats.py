# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/plati_chats.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import json
import logging
import re
import time
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.connectors.digiseller_client import PLATI_ORDER_PREFIX, DigisellerClient, clean_invoice_id
from app.core.background import spawn
from app.core.i18n import tr
from app.core.read_budget import ReadBudget
from app.models.chat import ChatConversation
from app.models.marketplace_account import MarketplaceAccount
from app.models.order import Order
from app.services.account_pass_lock import one_pass_per_account
from app.services.chat_attachments import localize_attachments
from app.services.chat_image_delivery import is_sent_image
from app.services.site_chat_link import PLATI_CHAT_URL
logger = logging.getLogger(__name__)
PLATI_CHAT_POLL_SECONDS = 90
RECENT_ORDER_POLL_SECONDS = 600
RECENT_ORDER_HOURS = 24
NUDGE_COOLDOWN_SECONDS = 15
NOTICE_SYNC_COOLDOWN_SECONDS = 30
WEBHOOK_READ_BUDGET = ReadBudget(capacity=10, refill_seconds=3)
_LAST_READ_KEEP = 1000
_LAST_READ_TTL_SECONDS = 3600
PLATI_MESSAGES_URL = 'https://my.digiseller.com/inside/messages.asp?tab=chat'
_INVOICE_KEYS = ('invoiceid', 'invoice_id', 'id_i', 'idi', 'invoice', 'inv')
_MSK = timezone(timedelta(hours=3))
def parse_msk(value: Any) -> Optional[datetime]:
    if not value:
        return
    else:
        raw = str(value).strip().replace('T', ' ').split('.')[0]
        for fmt in ['%Y-%m-%d %H:%M:%S', '%d.%m.%Y %H:%M:%S']:
            try:
                return datetime.strptime(raw, fmt).replace(tzinfo=_MSK).astimezone(timezone.utc)
            except ValueError:
                pass
            else:
                pass
def notice_invoice(payload: Any) -> Optional[int]:
    if isinstance(payload, dict):
        lowered = {str(k).lower(): v for k, v in payload.items()}
        for key in _INVOICE_KEYS:
            value = lowered.get(key)
            if value in [None, '', 0, '0']:
                continue
            else:
                try:
                    return clean_invoice_id(value)
                except (TypeError, ValueError):
                    pass
                else:
                    pass
        children = list(payload.values())
    else:
        if isinstance(payload, list):
            children = payload
        else:
            return None
    for child in children:
        if not isinstance(child, (dict, list)):
            continue
        else:
            found = notice_invoice(child)
            if found is None:
                continue
            else:
                return found
def notice_text(payload: Dict[str, Any]) -> str:
    # ***<module>.notice_text: Failure: Different bytecode
    lowered = {str(k).lower(): v for k, v in payload.items()}
    for key in ['message', 'text', 'msg']:
        value = lowered.get(key)
        if isinstance(value, str) and value.strip():
                return value.strip()
    v, k = ('',)
def chat_invoice(item: Dict[str, Any]) -> Optional[int]:
    for key in ['id_i', 'invoice_id', 'id_invoice', 'inv']:
        try:
            if item.get(key):
                return clean_invoice_id(item[key])
        except (TypeError, ValueError):
            pass
    return None
def chat_signature(item: Dict[str, Any]) -> str:
    return '|'.join((str(item.get(k) or '') for k in ['cnt_msg', 'cnt_new', 'last_message', 'last_date', 'date_written', 'id_last_message']))
def message_fields(m: Dict[str, Any]) -> Optional[Tuple[str, str, Optional[str], bool, bool]]:
    m_id = m.get('id')
    if not m_id:
        return
    else:
        is_buyer = str(m.get('buyer') or '') == '1'
        text = re.sub('<br\\s*/?>', '\n', str(m.get('message') or ''), flags=re.IGNORECASE).strip()
        attachments = None
        img_url = m.get('url') or m.get('image') or m.get('file')
        if img_url:
            attachments = json.dumps([{'url': str(img_url), 'preview': str(m.get('preview') or img_url)}])
        if not text and attachments:
                text = tr('[Изображение]')
        if not text:
            return
        else:
            is_read = bool(str(m.get('seller') or '') == '1' or m.get('date_seen')) if is_buyer else True
            return (str(m_id), text, attachments, is_buyer, is_read)
class PlatiChats:
    _last_list_poll: Dict[int, float] = {}
    _list_signatures: Dict[int, str] = {}
    _last_read: Dict[int, float] = {}
    _alerted: Dict[str, None] = {}
    _last_notice_sync: float = 0.0
    @classmethod
    def _client(cls, account: MarketplaceAccount) -> Optional[DigisellerClient]:
        from app.services.order_sync_watcher import OrderSyncWatcher
        return OrderSyncWatcher._plati_client(account)
    @classmethod
    @one_pass_per_account
    async def sync(cls, db: AsyncSession, account: MarketplaceAccount, force: bool=False) -> int:
        now = time.time()
        if not force and now - cls._last_list_poll.get(account.id, 0.0) < PLATI_CHAT_POLL_SECONDS:
            return 0
        else:
            cls._last_list_poll[account.id] = now
            client = cls._client(account)
            if client is None:
                return 0
            else:
                listed = await client.fetch_debates_chats(page_size=50)
                if listed is None:
                    from app.services.chat_sync_service import ChatListUnavailable
                    raise ChatListUnavailable(f'Plati: no chat list for account #{account.id}')
                else:
                    due = {}
                    signatures = {}
                    for item in listed:
                        inv = chat_invoice(item)
                        if inv is None:
                            continue
                        else:
                            sig = chat_signature(item)
                            if cls._list_signatures.get(inv) == sig:
                                continue
                            else:
                                signatures[inv] = sig
                                due[inv] = int(item.get('cnt_new') or 0)
                    since = datetime.now(timezone.utc) - timedelta(hours=RECENT_ORDER_HOURS)
                    recent = (await db.execute(select(Order.external_order_id).where(Order.marketplace == 'digiseller', Order.external_order_id.like(f'{PLATI_ORDER_PREFIX}%'), Order.created_at >= since))).scalars().all()
                    for ext in recent:
                        try:
                            inv = clean_invoice_id(ext)
                        except ValueError:
                            pass
                        else:
                            if inv not in due and now - cls._last_read.get(inv, 0.0) >= RECENT_ORDER_POLL_SECONDS:
                                    due[inv] = None
                    new_total = 0
                    for inv, unread in due.items():
                        try:
                            got = await cls._read_invoice(db, account, client, inv, unread=unread)
                        except Exception as e:
                            logger.warning(f'[PlatiChats] chat of invoice {inv} failed: {e}', exc_info=True)
                        else:
                            if got is None:
                                continue
                            else:
                                new_total += got
                                if inv in signatures:
                                    cls._list_signatures[inv] = signatures[inv]
                    return new_total
    @classmethod
    async def read_invoice(cls, db: AsyncSession, account: MarketplaceAccount, client: DigisellerClient, invoice: int, unread: Optional[int]=None) -> int:
        return await cls._read_invoice(db, account, client, invoice, unread) or 0
    @classmethod
    async def _read_invoice(cls, db: AsyncSession, account: MarketplaceAccount, client: DigisellerClient, invoice: int, unread: Optional[int]=None) -> Optional[int]:
        # ***<module>.PlatiChats._read_invoice: Failure: Different control flow
        from app.services.chat_sync_service import ChatSyncService
        now = time.time()
        if len(cls._last_read) > _LAST_READ_KEEP:
            cls._last_read = {k: v for k, v in cls._last_read.items() if now - v < _LAST_READ_TTL_SECONDS}
        cls._last_read[invoice] = now
        raw = await client.fetch_debate_messages(invoice)
        if raw is None:
            return
        else:
            ext_order = f'{PLATI_ORDER_PREFIX}{invoice}'
            order = (await db.execute(select(Order).where(Order.external_order_id == ext_order))).scalars().first()
            buyer = str(order.customer_name or '').strip().lower() if order else ''
            if '@' not in buyer:
                buyer = f'buyer_{invoice}@plati'
            chat_id = f'{PLATI_ORDER_PREFIX}{invoice}'
            new_count = 0
            conv = None
            fresh_buyer_texts = []
            for m in raw:
                fields = message_fields(m)
                if fields is None:
                    continue
                else:
                    m_id, text, attachments, is_buyer, is_read = fields
                    if not is_buyer:
                        if await is_sent_image(db, account.id, f'plati_{invoice}_{m_id}'):
                            continue
                    if attachments:
                        attachments = await localize_attachments(attachments)
                    ext_msg_id = f'plati_{invoice}_{m_id}'
                    created = parse_msk(m.get('date_written')) or datetime.now(timezone.utc)
                    conv, _, is_new = await ChatSyncService.ingest_incoming_message(db=db, marketplace='digiseller', external_chat_id=chat_id, buyer_id=buyer, buyer_name=buyer, content=text, external_message_id=ext_msg_id, order_id=order.id if order else None, marketplace_account_id=account.id, attachments=attachments, created_at=created, sender_type='buyer' if is_buyer else 'seller', sender_name=buyer if is_buyer else 'seller', is_read=is_read, auto_commit=False)
                    if is_new:
                        new_count += 1
                        fresh = datetime.now(timezone.utc) - created < timedelta(hours=24)
                        if is_buyer and (not is_read) and fresh:
                                    fresh_buyer_texts.append((ext_msg_id, text))
            if conv is not None and unread is not None:
                    if unread == 0 and conv.unread_count:
                        conv.unread_count = 0
                        if conv.status == 'waiting_reply':
                            conv.status = 'open'
                    else:
                        if unread > 0:
                            conv.unread_count = unread
                            conv.status = 'waiting_reply'
            await db.commit()
            if conv is not None and fresh_buyer_texts:
                    cls._alert(conv, order, fresh_buyer_texts)
            return new_count
    @classmethod
    def _alert(cls, conv: ChatConversation, order: Optional[Order], messages: List[Tuple[str, str]]) -> None:
        texts = []
        for ext_id, text in messages:
            if ext_id in cls._alerted:
                continue
            else:
                cls._alerted[ext_id] = None
                texts.append(text)
        while len(cls._alerted) > 5000:
            cls._alerted.pop(next(iter(cls._alerted)))
        if not texts:
            return
        else:
            label = f'{order.external_order_id} · {order.product_name}' if order else None
            try:
                chat_url = PLATI_CHAT_URL.format(clean_invoice_id(conv.external_chat_id))
            except (TypeError, ValueError):
                chat_url = None
            spawn(_send_alert(conv.buyer_name or tr('Покупатель'), texts, label, chat_url), name=f'plati-chat-alert-{conv.external_chat_id}')
    @classmethod
    async def resync_invoice(cls, invoice: int) -> int:
        # irreducible cflow, using cdg fallback
        # ***<module>.PlatiChats.resync_invoice: Failure: Different control flow
        from app.db.session import async_session_factory
        if time.time() - cls._last_read.get(invoice, 0.0) < NUDGE_COOLDOWN_SECONDS:
            return 0
        else:
            if not WEBHOOK_READ_BUDGET.take('plati'):
                logger.info(f'[PlatiChats] notice for invoice {invoice}: read budget used up, the poll will read it')
                return 0
            else:
                async with async_session_factory() as db:
                    pass
            owner_id = (await db.execute(select(Order.marketplace_account_id).where(Order.marketplace == 'digiseller', Order.external_order_id.in_([f'{PLATI_ORDER_PREFIX}{invoice}', str(invoice)])).limit(1))).scalar()
            accounts = select(MarketplaceAccount).where(MarketplaceAccount.marketplace == 'digiseller', MarketplaceAccount.is_active == True)
            if owner_id:
                accounts = accounts.order_by((MarketplaceAccount.id == owner_id).desc(), MarketplaceAccount.id)
            account = (await db.execute(accounts)).scalars().first()
            client = cls._client(account) if account else None
            if account is None or client is None:
                return 0
                return await cls.read_invoice(db, account, client, invoice)
    @classmethod
    async def resync_untrusted_invoice(cls, invoice: int) -> None:
        from app.db.session import async_session_factory
        async with async_session_factory() as db:
            known = (await db.execute(select(Order.id).where(Order.external_order_id == f'{PLATI_ORDER_PREFIX}{invoice}').limit(1))).first()
        if known is not None:
            await cls.resync_invoice(invoice)
        else:
            await cls.resync_all()
    @classmethod
    async def resync_all(cls) -> Optional[int]:
        from app.db.session import async_session_factory
        now = time.time()
        if now - cls._last_notice_sync < NOTICE_SYNC_COOLDOWN_SECONDS:
            return
        else:
            cls._last_notice_sync = now
            total = 0
            async with async_session_factory() as db:
                accounts = (await db.execute(select(MarketplaceAccount).where(MarketplaceAccount.marketplace == 'digiseller', MarketplaceAccount.is_active == True))).scalars().all()
                from app.services.plati_site_chats import PlatiSiteChats
                for account in accounts:
                    try:
                        total += await cls.sync(db, account, force=True)
                    except Exception as e:
                        logger.warning(f'[PlatiChats] chat list of account {account.id} failed: {e}')
                    try:
                        total += await PlatiSiteChats.sync(db, account, force=True)
                    except Exception as e:
                        logger.warning(f'[PlatiChats] «Чаты» tab of account {account.id} failed: {e}')
                        pass
                    else:
                        pass
            return total
            return total
    @classmethod
    async def on_orderless_notice(cls, payload: Dict[str, Any]) -> None:
        found = await cls.resync_all()
        text = notice_text(payload)
        if found != 0 or not text:
            return None
        else:
            lowered = {str(k).lower(): v for k, v in payload.items()}
            key = f"notice:{lowered.get('debateid')}:{lowered.get('messageid')}:{text[:200]}"
            if key in cls._alerted:
                return
            else:
                cls._alerted[key] = None
                await _send_alert(tr('Покупатель'), [text], tr('без заказа (вопрос из кабинета Plati)'), PLATI_MESSAGES_URL)
    @classmethod
    async def mark_seen(cls, db: AsyncSession, conv: ChatConversation) -> None:
        account = await db.get(MarketplaceAccount, conv.marketplace_account_id) if conv.marketplace_account_id else None
        client = cls._client(account) if account else None
        if client is None:
            return
        else:
            try:
                invoice = clean_invoice_id(conv.external_chat_id)
            except (TypeError, ValueError):
                return
            await client.mark_debate_seen(invoice)
async def _send_alert(buyer: str, texts: List[str], order_label: Optional[str], chat_url: Optional[str]=None) -> None:
    from app.services.telegram_notifier import TelegramNotifier
    try:
        await TelegramNotifier.notify_chat_message(marketplace='digiseller', buyer_name=buyer, messages=texts, order_label=order_label, chat_url=chat_url)
    except Exception as e:
        logger.warning(f'[PlatiChats] Telegram alert failed: {e}')