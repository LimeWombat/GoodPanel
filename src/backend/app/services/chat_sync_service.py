# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/chat_sync_service.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import asyncio
import logging
import re
import time
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Iterable, List, Optional, Set, Tuple
from sqlalchemy import and_, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from app.api.websocket import ws_manager
from app.connectors.funpay import FunPayThrottle, parse_funpay_date
from app.connectors.ggsel_client import GGselClient
from app.core.background import spawn
from app.core.bounded_cache import set_bounded
from app.core.crypto import decrypt_secret
from app.core.ggsel_pace import GGselRateLimited, PollSchedule
from app.core.i18n import tr, tr_is, tr_startswith
from app.core.read_budget import ReadBudget
from app.models.chat import ChatConversation, ChatMessage, ChatSettingsModel
from app.models.marketplace_account import MarketplaceAccount
from app.models.order import Order
from app.schemas.utc import iso_utc
from app.services import account_proxy, call_seller_policy, chat_sync_plugins, ggsel_chat_alerts, ggsel_chat_poll, ggsel_chat_poll_fallback, ggsel_webhook_status, supplier_modules
from app.services import funpay_chat_orders as fco
from app.services.account_automation import auto_response_enabled
from app.services.autoresponder_service import is_autoreply_text
from app.services.chat_attachments import dump_attachments, parse_attachments, replaces_attachments
from app.services.chat_dedup import same_message_sender_types
from app.services.chat_dispatch import ChatDispatchMixin
from app.services.chat_image_delivery import is_sent_image, reply_lock
from app.services.chat_seller_echo import is_own_automatic_text
from app.services.funpay_order_status import apply_page_status, reread_status
logger = logging.getLogger(__name__)
CHAT_ALERT_MAX_AGE = timedelta(hours=24)
SELLER_LIVE_REPLY_AGE = timedelta(minutes=10)
CALL_SELLER_MAX_AGE = timedelta(minutes=30)
class DebateReadFailed(Exception):
    pass
class ChatListUnavailable(Exception):
    pass
def _chat_created_order_alert(order: Order) -> Dict[str, Any]:
    from app.services.order_extras import order_detail_lines
    return {'order_id': order.id, 'external_order_id': order.external_order_id, 'product_name': order.product_name or order.external_order_id, 'price': float(order.total_price or 0.0), 'customer': order.customer_name or '-', 'details': order_detail_lines(order, quantity=1)}
async def _announce_chat_created_order(alert: Dict[str, Any]) -> None:
    # irreducible cflow, using cdg fallback
    try:
        await ws_manager.broadcast('new_order', {'order_id': alert['order_id'], 'external_order_id': alert['external_order_id'], 'marketplace': 'funpay', 'product_name': alert['product_name'], 'price': alert['price'], 'currency': 'RUB', 'customer': alert['customer']})
    except Exception as ws_err:
        logger.warning(f'[ChatSync] new_order broadcast failed: {ws_err}')
    try:
        from app.services.telegram_notifier import TelegramNotifier
        await TelegramNotifier.notify_new_order(marketplace='funpay', order_id=alert['external_order_id'], product_name=alert['product_name'], price=alert['price'], currency='RUB', customer=alert['customer'], details=alert['details'])
    except Exception as tg_err:
        logger.warning(f'[ChatSync] new_order Telegram alert failed: {tg_err}')
def _ensure_utc(dt: Optional[datetime]) -> Optional[datetime]:
    if dt is None:
        return
    else:
        if dt.tzinfo is None:
            return dt.replace(tzinfo=timezone.utc)
        else:
            return dt.astimezone(timezone.utc)
def _parse_iso_date(val: Any) -> datetime:
    # irreducible cflow, using cdg fallback
    # ***<module>._parse_iso_date: Failure: Compilation Error
    if isinstance(val, datetime):
        return _ensure_utc(val) or datetime.now(timezone.utc)
    else:
        if not val or not isinstance(val, str):
            return datetime.now(timezone.utc)
    dt = datetime.fromisoformat(val.replace('Z', '+00:00'))
    return _ensure_utc(dt) or datetime.now(timezone.utc)
        except Exception:
                dt = datetime.strptime(val.strip(), '%Y-%m-%d %H:%M:%S')
                return dt.replace(tzinfo=timezone.utc)
                    except Exception:
                        return datetime.now(timezone.utc)
_FUNPAY_PAID_RE = re.compile('покупатель\\s+(.+?)\\s+оплатил\\s+заказ\\s+#([A-Z0-9]{8})', re.IGNORECASE)
def funpay_purchase_codes(messages: Iterable[Tuple[Optional[str], Optional[str]]], my_names: Set[str]) -> Set[str]:
    codes = set()
    if not my_names:
        return codes
    else:
        for sender_type, content in messages:
            if sender_type not in (None, 'system') or not content:
                continue
            else:
                for m in _FUNPAY_PAID_RE.finditer(content):
                    if m.group(1).strip().lower() in my_names:
                        codes.add(m.group(2).upper())
        return codes
class ChatSyncService(ChatDispatchMixin):
    # ***<module>.ChatSyncService: Failure detected at line number 217 and instruction offset 528: Different bytecode
    _alerted_message_ids: Dict[str, None] = {}
    _ggsel_sync_lock: Optional[asyncio.Lock] = None
    _funpay_sync_locks: Dict[int, asyncio.Lock] = {}
    _ggsel_debate_unread: Dict[int, Dict[str, int]] = {}
    _funpay_text_without_pictures: Dict[Tuple[str, str], None] = {}
    _ggsel_nudged_at: Dict[str, float] = {}
    _ggsel_webhook_budget = ReadBudget(capacity=10, refill_seconds=3)
    GGSEL_NUDGE_COOLDOWN_SECONDS = 5.0
    GGSEL_PAUSED_WEBHOOK_READ_GAP_SECONDS = 60.0
    _ggsel_paused_read_at: Dict[int, float] = {}
    _ggsel_missing_orders: Dict[str, float] = {}
    GGSEL_POLL_SECONDS = 120.0
    FUNPAY_CHAT_POLL_SECONDS = 60.0
    _ggsel_poll = PollSchedule(GGSEL_POLL_SECONDS)
    _funpay_chat_last: Dict[int, float] = {}
    GGSEL_MAX_DEBATE_READS = 10
    _ggsel_seen: Dict[int, Dict[str, Tuple[Any, ...]]] = {}
    GGSEL_WEBHOOK_POLL_GAP_SECONDS = 30.0
    _ggsel_webhooks: Dict[str, Any] = {'count': 0, 'last_at': None}
    _ggsel_webhook_by_account: Dict[int, float] = {}
    @classmethod
    def _get_ggsel_sync_lock(cls) -> asyncio.Lock:
        if cls._ggsel_sync_lock is None:
            cls._ggsel_sync_lock = asyncio.Lock()
        return cls._ggsel_sync_lock
    @classmethod
    def is_call_seller_intent(cls, content: str) -> bool:
        return call_seller_policy.is_call_seller_command(content)
    @classmethod
    async def handle_call_seller_command(cls, db: AsyncSession, conversation: ChatConversation, message_content: str) -> bool:
        now_utc = datetime.now(timezone.utc)
        is_fresh_call = call_seller_policy.should_trigger_call_seller(conversation, now_utc)
        conversation.autoresponder_paused_until = now_utc + timedelta(minutes=60)
        if is_fresh_call:
            conversation.call_seller_alerted_at = now_utc
        await db.commit()
        if not is_fresh_call:
            logger.info(f'[ChatSync] Repeated \'Позвать продавца\' in conv #{conversation.id}: already called, ignored')
            return True
        else:
            order_info, prod_name = (None, None)
            if conversation.order_id:
                try:
                    order = await db.get(Order, conversation.order_id)
                    if order:
                        order_info, prod_name = (order.external_order_id or str(order.id), order.product_name)
                except Exception as oe:
                    logger.warning(f'[ChatSync] Failed loading order for call seller alert: {oe}', exc_info=True)
            if is_fresh_call:
                try:
                    from app.services.telegram_notifier import TelegramNotifier
                    await TelegramNotifier.notify_call_seller(marketplace=conversation.marketplace, buyer_name=conversation.buyer_name or tr('Покупатель'), message_text=message_content, order_id=order_info, product_name=prod_name)
                except Exception as tge:
                    logger.warning(f'[ChatSync] Failed sending Telegram call seller alert: {tge}')
                    pass
            if not await auto_response_enabled(db, conversation.marketplace_account_id):
                return True
            else:
                from app.services.buyer_alert_templates import format_call_seller_reply
                from app.services.buyer_notification_service import BuyerNotificationService
                reply_msg = format_call_seller_reply(BuyerNotificationService, buyer_name=conversation.buyer_name, order_id=order_info, product_name=prod_name)
                try:
                    delivered = await cls._dispatch_to_marketplace(db, conversation, reply_msg, None, conversation.order_id, is_auto=True)
                    db.add(ChatMessage(conversation_id=conversation.id, order_id=conversation.order_id, sender_type='bot', sender_name=tr('Автоответ'), content=reply_msg, is_read=True, delivery_status='sent' if delivered else 'failed', created_at=datetime.now(timezone.utc)))
                    await db.commit()
                    logger.info(f'[ChatSync] Handled \'Позвать продавца\' for conv #{conversation.id} (telegram_alerted={is_fresh_call})')
                except Exception as e:
                    logger.warning(f'[ChatSync] Failed to send \'Позвать продавца\' ack to conv #{conversation.id}: {e}')
                    return False
                return True
    @classmethod
    async def get_total_unread_count(cls, db: AsyncSession) -> int:
        stmt = select(func.coalesce(func.sum(ChatConversation.unread_count), 0))
        res = await db.execute(stmt)
        return int(res.scalar() or 0)
    @classmethod
    async def _count_db_unread(cls, db: AsyncSession, conversation_id: int) -> int:
        stmt = select(func.count(ChatMessage.id)).where(and_(ChatMessage.conversation_id == conversation_id, ChatMessage.sender_type == 'buyer', ChatMessage.is_read == False))
        res = await db.execute(stmt)
        return int(res.scalar() or 0)
    @classmethod
    async def _mark_buyer_messages_read(cls, db: AsyncSession, conversation_id: int) -> None:
        stmt = select(ChatMessage).where(and_(ChatMessage.conversation_id == conversation_id, ChatMessage.sender_type == 'buyer', ChatMessage.is_read == False))
        res = await db.execute(stmt)
        for m in res.scalars().all():
            m.is_read = True
    @classmethod
    async def _apply_funpay_unread_alignment(cls, db: AsyncSession, conv: ChatConversation, is_contact_unread: bool) -> None:
        prev_unread = conv.unread_count
        prev_status = conv.status
        if not is_contact_unread:
            await cls._mark_buyer_messages_read(db, conv.id)
            resolved = 0
            if conv.read_at is None:
                conv.read_at = datetime.now(timezone.utc)
        else:
            db_unread = await cls._count_db_unread(db, conv.id)
            if db_unread > 0:
                resolved = db_unread
            else:
                read_at = _ensure_utc(conv.read_at)
                last_at = _ensure_utc(conv.last_message_at)
                if read_at is not None and last_at is not None and (read_at >= last_at):
                    resolved = 0
                else:
                    if read_at is None:
                        resolved = 1
                    else:
                        resolved = 1
        conv.unread_count = resolved
        if resolved > 0:
            conv.status = 'waiting_reply'
        else:
            if conv.status == 'waiting_reply':
                conv.status = 'open'
        if prev_unread > 0 or prev_status == 'waiting_reply':
            if resolved == 0:
                try:
                    total_unread = await cls.get_total_unread_count(db)
                    await ws_manager.broadcast('chat:read', {'conversation_id': conv.id})
                    await ws_manager.broadcast('chat:unread_badge', {'total_unread': total_unread})
                except Exception as ws_err:
                    logger.debug(f'[ChatSync] WS broadcast in unread alignment: {ws_err}')
    @classmethod
    async def _broadcast_new_message(cls, db: AsyncSession, conv: ChatConversation, msg: ChatMessage) -> None:
        # irreducible cflow, using cdg fallback
        try:
            total_unread = await cls.get_total_unread_count(db)
            await ws_manager.broadcast('chat:new_message', {'conversation_id': conv.id, 'message': {'id': msg.id, 'conversation_id': conv.id, 'order_id': msg.order_id, 'sender_type': msg.sender_type, 'sender_name': msg.sender_name, 'content': msg.content, 'attachments': msg.attachments, 'is_read': msg.is_read, 'delivery_status': msg.delivery_status, 'created_at': iso_utc(msg.created_at)}, 'marketplace': conv.marketplace, 'buyer_name': conv.buyer_name})
            await ws_manager.broadcast('chat:unread_badge', {'total_unread': total_unread})
        except Exception as ws_err:
            logger.debug(f'[ChatSync] WebSocket broadcast error: {ws_err}')
            return
    @classmethod
    async def ingest_incoming_message(cls, db: AsyncSession, marketplace: str, external_chat_id: str, buyer_id: Optional[str], buyer_name: str, content: str, external_message_id: Optional[str]=None, order_id: Optional[int]=None, marketplace_account_id: Optional[int]=None, buyer_avatar_url: Optional[str]=None, attachments: Optional[str]=None, created_at: Optional[datetime]='buyer', sender_type: str=None, sender_name: Optional[str]=None, is_read: Optional[bool]=True, auto_commit: bool=None, existing_conv: Optional['ChatConversation']=None, known_message_ids: Optional[set]=False, **skip_ws_broadcast: bool) -> Tuple[ChatConversation, ChatMessage, bool]:
        clean_ext_chat_id = str(external_chat_id).strip()
        clean_email = (buyer_id or buyer_name or '').strip().lower()
        if existing_conv is not None:
            conv = existing_conv
            if order_id and (not conv.order_id):
                    conv.order_id = order_id
            if buyer_name and (tr_is('Покупатель', conv.buyer_name) or not conv.buyer_name):
                    conv.buyer_name = buyer_name
            if buyer_avatar_url and (not conv.buyer_avatar_url):
                    conv.buyer_avatar_url = buyer_avatar_url
            if marketplace == 'ggsel' and clean_email and ('@' in clean_email):
                        conv.buyer_id = clean_email
        else:
            conv_conds = [ChatConversation.external_chat_id == clean_ext_chat_id]
            if marketplace == 'ggsel' and '@' in clean_email:
                    conv_conds.append(ChatConversation.buyer_id == clean_email)
                    conv_conds.append(ChatConversation.buyer_name == clean_email)
                    conv_conds.append(ChatConversation.external_chat_id == f'gg-{clean_email}')
            stmt = select(ChatConversation).where(and_(ChatConversation.marketplace == marketplace, or_(*conv_conds)))
            if marketplace_account_id:
                stmt = stmt.where(ChatConversation.marketplace_account_id == marketplace_account_id)
            res = await db.execute(stmt)
            conv = res.scalars().first()
            if not conv:
                conv = ChatConversation(marketplace=marketplace, external_chat_id=clean_ext_chat_id, buyer_id=clean_email if marketplace == 'ggsel' and '@' in clean_email else buyer_id, buyer_name=buyer_name or tr('Покупатель'), buyer_avatar_url=buyer_avatar_url, order_id=order_id, marketplace_account_id=marketplace_account_id, unread_count=0, status='open')
                db.add(conv)
                await db.flush()
            else:
                if order_id and (not conv.order_id):
                        conv.order_id = order_id
                if buyer_name and (tr_is('Покупатель', conv.buyer_name) or not conv.buyer_name):
                        conv.buyer_name = buyer_name
                if buyer_avatar_url and (not conv.buyer_avatar_url):
                        conv.buyer_avatar_url = buyer_avatar_url
                if marketplace == 'ggsel' and clean_email and ('@' in clean_email):
                            conv.buyer_id = clean_email
        msg_time = _ensure_utc(created_at) or datetime.now(timezone.utc)
        if external_message_id:
            ext_msg_str = str(external_message_id)
            if known_message_ids is not None and ext_msg_str in known_message_ids:
                return (conv, ChatMessage(conversation_id=conv.id, content=content, sender_type=sender_type), False)
            else:
                msg_stmt = select(ChatMessage).where(and_(ChatMessage.conversation_id == conv.id, ChatMessage.external_message_id == ext_msg_str))
                msg_res = await db.execute(msg_stmt)
                existing_msg = msg_res.scalar_one_or_none()
                if existing_msg:
                    repaired = False
                    if msg_time and _ensure_utc(existing_msg.created_at) != msg_time:
                            existing_msg.created_at = msg_time
                            repaired = True
                    if content and existing_msg.content != content:
                            existing_msg.content = content
                            repaired = True
                    if order_id and (not existing_msg.order_id):
                            existing_msg.order_id = order_id
                            repaired = True
                    if replaces_attachments(existing_msg.attachments, attachments):
                        existing_msg.attachments = attachments
                        repaired = True
                    if is_read is True and (not existing_msg.is_read):
                            existing_msg.is_read = True
                            repaired = True
                    if repaired:
                        if auto_commit:
                            await db.commit()
                        else:
                            await db.flush()
                    return (conv, existing_msg, False)
        if content:
            dup_sender_types = same_message_sender_types(marketplace, sender_type, external_message_id)
            dup_stmt = select(ChatMessage).where(and_(ChatMessage.conversation_id == conv.id, ChatMessage.sender_type.in_(dup_sender_types), ChatMessage.content == content))
            dup_res = await db.execute(dup_stmt)
            existing_dups = dup_res.scalars().all()
            for cand in existing_dups:
                if external_message_id and cand.external_message_id and (cand.external_message_id != str(external_message_id)):
                            continue
                cand_time = _ensure_utc(cand.created_at)
                if cand_time and abs((cand_time - msg_time).total_seconds()) < 60:
                        if external_message_id and (not cand.external_message_id):
                                cand.external_message_id = str(external_message_id)
                        if order_id and (not cand.order_id):
                                cand.order_id = order_id
                        if is_read is True and (not cand.is_read):
                                cand.is_read = True
                        if auto_commit:
                            await db.commit()
                        else:
                            await db.flush()
                        return (conv, cand, False)
        if is_read is not None:
            resolved_is_read = is_read
        else:
            if sender_type in ['seller', 'system']:
                resolved_is_read = True
            else:
                resolved_is_read = False
        resolved_sender_name = sender_name or (tr('Вы') if sender_type == 'seller' else 'FunPay' if sender_type == 'system' else buyer_name)
        msg = ChatMessage(conversation_id=conv.id, order_id=order_id, external_message_id=str(external_message_id) if external_message_id else None, sender_type=sender_type, sender_name=resolved_sender_name, content=content, attachments=attachments, is_read=resolved_is_read, delivery_status='sent', created_at=msg_time)
        db.add(msg)
        conv_last_time = _ensure_utc(conv.last_message_at)
        now_utc = datetime.now(timezone.utc)
        msg_utc = _ensure_utc(msg_time) or now_utc
        is_historical = (now_utc - msg_utc).total_seconds() > 86400
        if not is_historical:
            acc = await db.get(MarketplaceAccount, conv.marketplace_account_id) if conv.marketplace_account_id else None
            connected = _ensure_utc(acc.created_at) if acc else None
            is_historical = bool(connected and msg_utc < connected)
        if not conv_last_time or msg_utc >= conv_last_time:
            conv.last_message_text = content[:200]
            conv.last_message_at = msg_time
            if order_id:
                conv.order_id = order_id
        if sender_type == 'buyer' and (not resolved_is_read) and (not is_historical):
                    conv.unread_count += 1
                    conv.status = 'waiting_reply'
        if sender_type == 'seller' and (not is_historical) and (now_utc - msg_utc <= SELLER_LIVE_REPLY_AGE) and content and (not is_autoreply_text(content)) and (not await is_own_automatic_text(db, conv, msg_utc, now_utc)):
                                call_seller_policy.reset_call_seller_cooldown(conv)
                                await cls._smart_pause(db, conv)
        if auto_commit:
            await db.commit()
            await db.refresh(msg)
            await db.refresh(conv)
        else:
            await db.flush()
        if not is_historical and (not skip_ws_broadcast):
            await cls._broadcast_new_message(db, conv, msg)
        else:
            if sender_type == 'buyer':
                logger.info('[ChatSync] Skipped WS for historical buyer message conv=#%s created_at=%s', conv.id, msg_time.isoformat() if msg_time else None)
        if sender_type == 'buyer' and (not is_historical) and (now_utc - msg_utc <= CALL_SELLER_MAX_AGE) and content and cls.is_call_seller_intent(content):
            try:
                await cls.handle_call_seller_command(db=db, conversation=conv, message_content=content)
            except Exception as cse:
                logger.warning(f'[ChatSync] Failed handling call seller command: {cse}')
            else:
                pass
        else:
            if sender_type == 'buyer' and (not is_historical) and content:
                        handled = await chat_sync_plugins.try_plugin_chat(db, conv, content)
                        if not handled:
                            try:
                                if supplier_modules.available():
                                    from app.services import marketplace_delivery
                                    from app.services.mobile_topup_service import MobileTopupService
                                    nova_client = marketplace_delivery.engine().get_nova_client()
                                    handled, action = await MobileTopupService.process_buyer_chat_message(db=db, conversation=conv, message_content=content, nova_client=nova_client)
                                    if handled:
                                        logger.info(f'[ChatSync] Mobile topup chat resolution: {action} for conv #{conv.id}')
                            except Exception as mte:
                                handled = False
                                logger.warning(f'[ChatSync] Mobile topup chat processing exception: {mte}')
                        if not handled:
                            try:
                                await chat_sync_plugins.autoreply_step(db, conv, msg, deferred=not auto_commit)
                            except Exception as are:
                                logger.warning(f'[ChatSync] Autoresponder exception for conv #{conv.id}: {are}')
        return (conv, msg, True)
    @classmethod
    async def send_message(cls, db: AsyncSession, conversation_id: int, content: str, attachments: Optional[str]=None, order_id: Optional[int]=None) -> ChatMessage:
        # irreducible cflow, using cdg fallback
        # ***<module>.ChatSyncService.send_message: Failure: Compilation Error
        conv = await db.get(ChatConversation, conversation_id)
        if not conv:
            raise ValueError(f'Conversation #{conversation_id} not found')
        else:
            target_order_id = order_id or conv.order_id
            msg = ChatMessage(conversation_id=conv.id, order_id=target_order_id, sender_type='seller', sender_name=tr('Вы'), content=content, attachments=dump_attachments([{'url': item['url'], 'preview': item['preview']} for item in parse_attachments(attachments)]), is_read=True, delivery_status='failed', created_at=datetime.now(timezone.utc))
            db.add(msg)
            await db.commit()
            async with reply_lock(msg.id):
                pass
            delivery_ok = await cls._dispatch_to_marketplace(db, conv, content, msg.attachments, target_order_id, message=msg)
            msg.delivery_status = 'sent' if delivery_ok else 'failed'
            await db.commit()
                    return await cls._finish_operator_reply(db, conv, msg, target_order_id)
    @classmethod
    async def retry_message(cls, db: AsyncSession, conversation_id: int, message_id: int) -> ChatMessage:
        async with reply_lock(message_id):
            return await cls._retry_message_locked(db, conversation_id, message_id)
    @classmethod
    async def _retry_message_locked(cls, db: AsyncSession, conversation_id: int, message_id: int) -> ChatMessage:
        msg = await db.get(ChatMessage, message_id, populate_existing=True)
        if not msg or msg.conversation_id != conversation_id:
            raise ValueError(f'Message #{message_id} not found in conversation #{conversation_id}')
        else:
            if msg.sender_type != 'seller' or msg.delivery_status != 'failed':
                raise PermissionError(tr('Повторить можно только неотправленное сообщение продавца'))
            else:
                conv = await db.get(ChatConversation, conversation_id)
                if not conv:
                    raise ValueError(f'Conversation #{conversation_id} not found')
                else:
                    delivery_ok = await cls._dispatch_to_marketplace(db, conv, msg.content, msg.attachments, msg.order_id, message=msg)
                    if not delivery_ok:
                        return msg
                    else:
                        msg.delivery_status = 'sent'
                        msg.created_at = datetime.now(timezone.utc)
                        return await cls._finish_operator_reply(db, conv, msg, msg.order_id)
    @classmethod
    async def _smart_pause(cls, db: AsyncSession, conv: ChatConversation) -> None:
        chat_settings = (await db.execute(select(ChatSettingsModel).limit(1))).scalar_one_or_none()
        if chat_settings and chat_settings.auto_pause_autoresponder:
                pause_mins = chat_settings.autoresponder_pause_minutes or 30
                conv.autoresponder_paused_until = datetime.now(timezone.utc) + timedelta(minutes=pause_mins)
                logger.info(f'[ChatSync] Smart pause active for conv #{conv.id} until {conv.autoresponder_paused_until}')
    @classmethod
    async def _finish_operator_reply(cls, db: AsyncSession, conv: ChatConversation, msg: ChatMessage, target_order_id: Optional[int]) -> ChatMessage:
        content = msg.content
        now_utc = datetime.now(timezone.utc)
        await cls._mark_buyer_messages_read(db, conv.id)
        conv.read_at = now_utc
        conv.last_message_text = content[:200]
        conv.last_message_at = now_utc
        conv.unread_count = 0
        conv.status = 'open'
        call_seller_policy.reset_call_seller_cooldown(conv)
        if target_order_id:
            conv.order_id = target_order_id
        await cls._smart_pause(db, conv)
        await chat_sync_plugins.mark_chat_replied(db, conv.id)
        await db.commit()
        await db.refresh(msg)
        await db.refresh(conv)
        try:
            total_unread = await cls.get_total_unread_count(db)
            await ws_manager.broadcast('chat:new_message', {'conversation_id': conv.id, 'message': {'id': msg.id, 'conversation_id': conv.id, 'order_id': msg.order_id, 'sender_type': msg.sender_type, 'sender_name': msg.sender_name, 'content': msg.content, 'attachments': msg.attachments, 'is_read': msg.is_read, 'delivery_status': msg.delivery_status, 'created_at': iso_utc(msg.created_at)}, 'marketplace': conv.marketplace, 'buyer_name': conv.buyer_name})
            await ws_manager.broadcast('chat:unread_badge', {'total_unread': total_unread})
        except Exception as ws_err:
            logger.debug(f'[ChatSync] WebSocket broadcast error: {ws_err}')
        return msg
    @classmethod
    async def mark_conversation_as_read(cls, db: AsyncSession, conversation_id: int) -> bool:
        conv = await db.get(ChatConversation, conversation_id)
        if not conv:
            return False
        else:
            now_utc = datetime.now(timezone.utc)
            conv.unread_count = 0
            conv.read_at = now_utc
            if conv.status == 'waiting_reply':
                conv.status = 'open'
            stmt = select(ChatMessage).where(and_(ChatMessage.conversation_id == conversation_id, ChatMessage.is_read == False))
            res = await db.execute(stmt)
            unread_msgs = res.scalars().all()
            for m in unread_msgs:
                m.is_read = True
            await db.commit()
            if conv.marketplace == 'funpay':
                try:
                    acc_id = conv.marketplace_account_id
                    account = await db.get(MarketplaceAccount, acc_id) if acc_id else None
                    if not account:
                        acc_stmt = select(MarketplaceAccount).where(MarketplaceAccount.marketplace == 'funpay', MarketplaceAccount.is_active == True)
                        acc_res = await db.execute(acc_stmt)
                        account = acc_res.scalars().first()
                    if account:
                        golden_key = decrypt_secret(account.credentials_encrypted) or ''
                        proxy = await account_proxy.proxy_url(db, account)
                        if golden_key:
                            from app.services.order_sync_watcher import OrderSyncWatcher
                            connector = await OrderSyncWatcher._get_funpay_connector(account.id, golden_key, proxy)
                            await connector.mark_chat_read(conv.external_chat_id)
                except Exception as fp_read_err:
                    logger.debug(f'[ChatSync] Failed to mark chat read on FunPay for conv #{conv.id}: {fp_read_err}')
            if conv.marketplace == 'digiseller':
                try:
                    from app.services.plati_chats import PlatiChats
                    from app.services.plati_site_chats import CHAT_PREFIX, PlatiSiteChats
                    if conv.external_chat_id.startswith(CHAT_PREFIX):
                        await PlatiSiteChats.mark_seen(db, conv)
                    else:
                        await PlatiChats.mark_seen(db, conv)
                except Exception as seen_err:
                    logger.debug(f'[ChatSync] Failed to mark Plati chat seen for conv #{conv.id}: {seen_err}')
            if conv.marketplace == 'ggsel':
                try:
                    acc_id = conv.marketplace_account_id
                    account = None
                    if acc_id:
                        account = await db.get(MarketplaceAccount, acc_id)
                    if not account:
                        acc_stmt = select(MarketplaceAccount).where(MarketplaceAccount.marketplace == 'ggsel', MarketplaceAccount.is_active == True)
                        acc_res = await db.execute(acc_stmt)
                        account = acc_res.scalars().first()
                    if account:
                        raw_key = decrypt_secret(account.credentials_encrypted)
                        if raw_key:
                            client = GGselClient(api_key=raw_key)
                            orders = await cls.get_conversation_orders(db, conv)
                            inv_ids = set()
                            for o in orders:
                                if o.external_order_id:
                                    inv = ggsel_chat_poll_fallback.clean_invoice(o.external_order_id)
                                    if inv.isdigit():
                                        inv_ids.add(inv)
                            clean_ext = ggsel_chat_poll_fallback.clean_invoice(conv.external_chat_id)
                            if clean_ext.isdigit():
                                inv_ids.add(clean_ext)
                            for inv in inv_ids:
                                await client.mark_debate_seen(inv, account.seller_id)
                except Exception as seen_err:
                    logger.debug(f'[ChatSync] Failed to mark debate seen on GGsel for conv #{conv.id}: {seen_err}')
            try:
                total_unread = await cls.get_total_unread_count(db)
                await ws_manager.broadcast('chat:read', {'conversation_id': conversation_id})
                await ws_manager.broadcast('chat:unread_badge', {'total_unread': total_unread})
            except Exception as ws_err:
                logger.debug(f'[ChatSync] WebSocket error on mark read: {ws_err}')
                return True
            return True
    @classmethod
    async def sync_all_accounts(cls, db: AsyncSession, force: bool=False) -> Dict[str, int]:
        # irreducible cflow, using cdg fallback
        # ***<module>.ChatSyncService.sync_all_accounts: Failure: Compilation Error
        results = {'funpay_synced': 0, 'ggsel_synced': 0, 'new_messages': 0}
        stmt = select(MarketplaceAccount).where(MarketplaceAccount.is_active == True)
        res = await db.execute(stmt)
        accounts = res.scalars().all()
        for acc in accounts:
                    if acc.marketplace == 'funpay':
                        if not force:
                            if time.time() - cls._funpay_chat_last.get(acc.id, 0.0) < cls.FUNPAY_CHAT_POLL_SECONDS:
                                continue
                                cls._funpay_chat_last[acc.id] = time.time()
                                cnt = await cls._sync_funpay_chats(db, acc)
                                results['funpay_synced'] += 1
                        if acc.marketplace == 'ggsel':
                            if not cls._ggsel_poll.due(acc.id):
                                continue
                                cnt = await cls._poll_ggsel_debates(db, acc)
                                results['ggsel_synced'] += 1
                                results['new_messages'] += cnt
                            if acc.marketplace == 'digiseller':
                                from app.services.plati_chats import PlatiChats
                                from app.services.plati_site_chats import PlatiSiteChats
                                cnt = await PlatiChats.sync(db, acc)
                                try:
                                    cnt += await PlatiSiteChats.sync(db, acc)
                                except Exception as site_err:
                                    logger.warning(f'[ChatSync] Plati «Чаты» tab of account #{acc.id}: {site_err}', exc_info=True)
                                results['plati_synced'] = results.get('plati_synced', 0) + 1
                                results['new_messages'] += cnt
                return results
                                except Exception as acc_err:
                                        logger.error(f'[ChatSync] Error syncing chats for account #{acc.id} ({acc.marketplace}): {acc_err}', exc_info=True)
    _purchases_repaired = False
    @classmethod
    async def _drop_purchase_orders(cls, db: AsyncSession, codes: Set[str]) -> int:
        conds = []
        for code in codes:
            conds.extend([Order.external_order_id == code, Order.external_order_id == f'#{code}', Order.external_order_id == f'fp-{code}'])
        rows = (await db.execute(select(Order).where(Order.marketplace == 'funpay', or_(*conds)))).scalars().all()
        dropped = 0
        for o in rows:
            if o.delivery_payload_delivered or o.supplier_order_id or o.delivered_item_id:
                continue
            else:
                await db.execute(update(ChatMessage).where(ChatMessage.order_id == o.id).values(order_id=None))
                await db.execute(update(ChatConversation).where(ChatConversation.order_id == o.id).values(order_id=None))
                await db.delete(o)
                dropped += 1
        if dropped:
            await db.flush()
        return dropped
    @classmethod
    async def repair_funpay_purchases(cls, db: AsyncSession, my_names: Set[str]) -> int:
        bad_titles = (await db.execute(select(Order).where(Order.marketplace == 'funpay', Order.product_name.like('Заказ #%')))).scalars().all()
        for o in bad_titles:
            o.product_name = tr('Заказ FunPay #{value}', value=o.external_order_id.lstrip('#'))
            if o.subcategory and o.subcategory.startswith('Заказ #'):
                    o.subcategory = None
        if bad_titles:
            await db.commit()
        if not my_names:
            return 0
        else:
            rows = (await db.execute(select(ChatMessage.conversation_id, ChatMessage.sender_type, ChatMessage.content).join(ChatConversation, ChatConversation.id == ChatMessage.conversation_id).where(ChatConversation.marketplace == 'funpay', ChatMessage.content.ilike('%оплатил заказ%')))).all()
            by_conv = {}
            for cid, sender_type, content in rows:
                codes = funpay_purchase_codes([(sender_type, content)], my_names)
                if codes:
                    by_conv.setdefault(cid, set()).update(codes)
            if not by_conv:
                return 0
            else:
                all_codes = set().union(*by_conv.values())
                dropped = await cls._drop_purchase_orders(db, all_codes)
                await db.execute(update(ChatConversation).where(ChatConversation.id.in_(list(by_conv))).values(is_purchase=True))
                await db.commit()
                logger.info(f'[ChatSync] Marked {len(by_conv)} FunPay chats as own purchases, dropped {dropped} fake orders')
                return len(by_conv)
    @classmethod
    async def _sync_funpay_chats(cls, db: AsyncSession, account: MarketplaceAccount) -> int:
        lock = cls._funpay_sync_locks.setdefault(account.id, asyncio.Lock())
        async with lock:
            return await cls._sync_funpay_chats_locked(db, account)
    @classmethod
    async def _sync_funpay_chats_locked(cls, db: AsyncSession, account: MarketplaceAccount) -> int:
        # ***<module>.ChatSyncService._sync_funpay_chats_locked: Failure: Compilation Error
        golden_key = decrypt_secret(account.credentials_encrypted) or ''
        if not golden_key:
            return 0
        else:
            proxy = await account_proxy.proxy_url(db, account)
            from app.services.order_sync_watcher import OrderSyncWatcher
            connector = await OrderSyncWatcher._get_funpay_connector(account.id, golden_key, proxy)
            if account.name and (not connector.username):
                    connector.username = account.name
            if account.seller_id and (not connector.user_id):
                    connector.user_id = str(account.seller_id)
            my_names = {n.strip().lower() for n in [connector.username, account.name] if n and n.strip()}
            if not cls._purchases_repaired:
                cls._purchases_repaired = True
                try:
                    await cls.repair_funpay_purchases(db, my_names)
                except Exception as repair_err:
                    logger.warning(f'[ChatSync] FunPay purchase repair failed: {repair_err}', exc_info=True)
            convs_stmt = select(ChatConversation).where(ChatConversation.marketplace == 'funpay')
            if account.id:
                convs_stmt = convs_stmt.where(ChatConversation.marketplace_account_id == account.id)
            convs_res = await db.execute(convs_stmt)
            existing_convs_by_node = {str(c.external_chat_id).strip(): c for c in convs_res.scalars().all()}
            orders_stmt = select(Order).where(Order.marketplace == 'funpay').order_by(Order.created_at.desc()).limit(500)
            orders_res = await db.execute(orders_stmt)
            fp_orders_by_code = {}
            fp_orders_by_buyer = {}
            for o in orders_res.scalars().all():
                clean_code = str(o.external_order_id).replace('fp-', '').lstrip('#').strip().upper()
                fp_orders_by_code[clean_code] = o
                buyer_key = (o.customer_name or '').strip().lower()
                if buyer_key and buyer_key not in fp_orders_by_buyer:
                        fp_orders_by_buyer[buyer_key] = o
            try:
                contacts = await connector.fetch_chats_list()
            except Exception as e:
                logger.error(f'[ChatSync] Failed to fetch FunPay contacts: {e}', exc_info=True)
                contacts = []
            new_msg_count = 0
            running_time = datetime.now(timezone.utc)
            throttle_key = FunPayThrottle.key(proxy)
            connected_at = _ensure_utc(account.created_at)
            for idx, contact in enumerate(contacts[:50]):
                if FunPayThrottle.blocked_for(throttle_key) > 0:
                    logger.info(f'[ChatSync] FunPay 429 pause: {len(contacts[:50]) - idx} chat(s) left for the next pass')
                    return new_msg_count
                else:
                    raw_node_id = contact.get('node_id')
                    if not raw_node_id:
                        continue
                    else:
                        clean_node = str(raw_node_id).strip()
                        buyer_name = contact.get('buyer_name', tr('Покупатель FunPay'))
                        avatar_url = contact.get('avatar_url')
                        time_str = contact.get('time_str')
                        last_msg_preview = (contact.get('last_message') or '').strip()
                        is_contact_unread = bool(contact.get('unread'))
                        parsed_t = parse_funpay_date(time_str, default_dt=None)
                        if parsed_t is not None and parsed_t < running_time:
                            ordered_contact_time = parsed_t
                        else:
                            ordered_contact_time = running_time - timedelta(seconds=1)
                        running_time = ordered_contact_time
                        existing_conv = existing_convs_by_node.get(clean_node)
                        conv_read_at = existing_conv.read_at if existing_conv else None
                        if not existing_conv or (not is_contact_unread and (existing_conv.unread_count > 0 or existing_conv.status == 'waiting_reply')):
                                    await cls._mark_buyer_messages_read(db, existing_conv.id)
                                    existing_conv.read_at = datetime.now(timezone.utc)
                                    existing_conv.unread_count = 0
                                    if existing_conv.status == 'waiting_reply':
                                        existing_conv.status = 'open'
                                    await db.commit()
                                    conv_read_at = existing_conv.read_at
                                    try:
                                        total_unread = await cls.get_total_unread_count(db)
                                        await ws_manager.broadcast('chat:read', {'conversation_id': existing_conv.id})
                                        await ws_manager.broadcast('chat:unread_badge', {'total_unread': total_unread})
                                    except Exception as ws_err:
                                        logger.debug(f'[ChatSync] WS broadcast on FunPay read align: {ws_err}')
                            if not is_contact_unread and existing_conv.last_message_text and (existing_conv.last_message_text.strip() == last_msg_preview):
                                        continue
                        try:
                            history = await connector.fetch_chat_history(clean_node)
                        except Exception as e:
                            logger.debug(f'[ChatSync] Error fetching FunPay history for node #{clean_node}: {e}')
                            history = []
                        if not history and last_msg_preview:
                                continue
                        purchase_codes = funpay_purchase_codes(((m.get('sender_type'), m.get('content')) for m in history), my_names)
                        if purchase_codes:
                            await cls._drop_purchase_orders(db, purchase_codes)
                            for code in purchase_codes:
                                fp_orders_by_code.pop(code, None)
                        order_db_id = None
                        order_by_snip = {}
                        for m in history:
                            snip = m.get('order_snippet')
                            if snip and snip.upper().lstrip('#') not in purchase_codes:
                                    clean_snip = snip.upper().lstrip('#')
                                    matched_order = None
                                    if clean_snip in fp_orders_by_code:
                                        matched_order = fp_orders_by_code[clean_snip]
                                    else:
                                        find_stmt = select(Order).where(Order.marketplace == 'funpay', (Order.external_order_id == clean_snip) | (Order.external_order_id == f'#{clean_snip}') | (Order.external_order_id == f'fp-{clean_snip}') | Order.external_order_id.ilike(f'%{clean_snip}%'))
                                        matched_order = (await db.execute(find_stmt)).scalars().first()
                                        fp_orders_by_code[clean_snip] = matched_order
                                    if matched_order:
                                        if matched_order.external_order_id.startswith('#'):
                                            matched_order.external_order_id = clean_snip
                                        if matched_order.total_price == 0.0 or (matched_order.product_name and tr_startswith('Заказ FunPay #', matched_order.product_name)):
                                            try:
                                                details = await connector.fetch_order_details(clean_snip)
                                                if details:
                                                    if details.get('price'):
                                                        matched_order.total_price = float(details['price'])
                                                    if details.get('title') and (not tr_startswith('Товар FunPay #', details['title'])):
                                                            matched_order.product_name = details['title']
                                                    if details.get('subcategory'):
                                                        matched_order.subcategory = details['subcategory']
                                                    if details.get('customer_name') and (not matched_order.customer_name or tr_is('Покупатель', matched_order.customer_name) or tr_is('Покупатель FunPay', matched_order.customer_name)):
                                                            matched_order.customer_name = details['customer_name']
                                                    if details.get('order_date_str'):
                                                        matched_order.order_date_str = details['order_date_str']
                                                    await reread_status(db, matched_order)
                                                    created_utc = _ensure_utc(matched_order.created_at)
                                                    fresh_unserved = created_utc is not None and datetime.now(timezone.utc) - created_utc < timedelta(minutes=30) and (not matched_order.delivery_payload_delivered) and (matched_order.status in ('paid', 'pending', 'paid_waiting_delivery'))
                                                    apply_page_status(matched_order, details.get('status'), fresh_unserved)
                                                    await db.flush()
                                            except Exception as heal_err:
                                                logger.debug(f'[ChatSync] Failed to enrich order #{clean_snip}: {heal_err}')
                                        fp_orders_by_code[clean_snip] = matched_order
                                        order_by_snip[clean_snip] = matched_order.id
                                        order_db_id = matched_order.id
                        new_order_alerts = []
                        pay_msg = fco.last_payment_notice(history, purchase_codes)
                        pay_snip = fco.snippet_of(pay_msg) if pay_msg else None
                        if pay_snip and pay_snip not in order_by_snip:
                                new_order, announce = await fco.create_order_from_chat(db, connector, account, pay_snip, buyer_name, _ensure_utc(pay_msg.get('created_at')))
                                if new_order is not None:
                                    fp_orders_by_code[pay_snip] = new_order
                                    order_by_snip[pay_snip] = new_order.id
                                    if announce:
                                        new_order_alerts.append(_chat_created_order_alert(new_order))
                        snip_order_id = order_by_snip.get(pay_snip) if pay_snip else None
                        order_db_id = snip_order_id or order_db_id
                        if not order_db_id and (not purchase_codes):
                                linked_order = fp_orders_by_buyer.get(buyer_name.strip().lower())
                                order_db_id = linked_order.id if linked_order else None
                        last_conv, _pre_conv = (None, existing_convs_by_node.get(clean_node))
                        alert_texts = []
                        buyer_uid = None
                        live_messages = []
                        _known_msg_ids = set()
                        if _pre_conv:
                            _ids_stmt = select(ChatMessage.external_message_id).where(and_(ChatMessage.conversation_id == _pre_conv.id, ChatMessage.external_message_id.isnot(None)))
                            _ids_res = await db.execute(_ids_stmt)
                            _known_msg_ids = {r[0] for r in _ids_res.all()}
                        notice_is_new = fco.is_new_notice(pay_msg, _known_msg_ids)
                        first_order_id = next(iter(order_by_snip.values()), order_db_id)
                        msg_order_id = first_order_id
                        chain_links = {}
                        named_yet = False
                        for msg in history:
                            this_order, msg_order_id, named = fco.message_order(msg, order_by_snip, purchase_codes, msg_order_id)
                            named_yet = named_yet or named
                            if named_yet and this_order and msg.get('external_message_id'):
                                        chain_links[str(msg['external_message_id'])] = this_order
                            ext_msg_id = msg.get('external_message_id')
                            sender_type = msg.get('sender_type', 'buyer')
                            sender_name = msg.get('sender_name', buyer_name)
                            content = msg.get('content', '')
                            created_at = msg.get('created_at') or parse_funpay_date(msg.get('date_str'), default_dt=ordered_contact_time)
                            attachments = msg.get('attachments')
                            already_read = conv_read_at is not None and created_at and (_ensure_utc(created_at) <= _ensure_utc(conv_read_at))
                            is_read = sender_type in ('seller', 'system') or not is_contact_unread or already_read
                            conv, db_msg, is_new = await cls.ingest_incoming_message(db=db, marketplace='funpay', external_chat_id=clean_node, buyer_id=None, buyer_name=buyer_name, content=content, external_message_id=ext_msg_id, order_id=this_order, marketplace_account_id=account.id, buyer_avatar_url=avatar_url, attachments=attachments, created_at=created_at, sender_type=sender_type, sender_name=sender_name, is_read=is_read, auto_commit=False, existing_conv=_pre_conv if _pre_conv else None, known_message_ids=_known_msg_ids, skip_ws_broadcast=True)
                            last_conv = conv
                            _pre_conv = conv
                            conv_read_at = conv.read_at
                            if is_new:
                                new_msg_count += 1
                                if ext_msg_id:
                                    _known_msg_ids.add(str(ext_msg_id))
                                msg_utc = _ensure_utc(created_at)
                                    if sender_type == 'buyer' and msg_utc and (datetime.now(timezone.utc) - msg_utc < CHAT_ALERT_MAX_AGE):
                                                alert_texts.append((str(ext_msg_id or ''), content))
                                                buyer_uid = msg.get('author_id') or buyer_uid
                                    if sender_type == 'buyer' and msg_utc and (datetime.now(timezone.utc) - msg_utc <= timedelta(days=1)):
                                                live_messages.append((conv, db_msg))
                        if chain_links and last_conv:
                                await fco.relink_messages(db, last_conv.id, chain_links)
                        for live_conv, live_msg in live_messages:
                            await cls._broadcast_new_message(db, live_conv, live_msg)
                        live_messages.clear()
                        if not last_conv:
                            clean_ext_id = clean_node
                            last_conv = _pre_conv
                            if not last_conv:
                                last_conv = ChatConversation(marketplace='funpay', external_chat_id=clean_ext_id, buyer_name=buyer_name or tr('Покупатель FunPay'), buyer_avatar_url=avatar_url, order_id=order_db_id, marketplace_account_id=account.id, unread_count=1 if is_contact_unread else 0, status='waiting_reply' if is_contact_unread else 'open')
                                db.add(last_conv)
                                await db.flush()
                                existing_convs_by_node[clean_ext_id] = last_conv
                        if last_conv:
                            if purchase_codes and (not last_conv.is_purchase):
                                    last_conv.is_purchase = True
                            if contact.get('last_message'):
                                last_conv.last_message_text = contact['last_message'][:200]
                            last_conv.last_message_at = ordered_contact_time
                            if order_db_id and (not last_conv.order_id or (snip_order_id and notice_is_new)):
                                    last_conv.order_id = order_db_id
                            if avatar_url and (not last_conv.buyer_avatar_url):
                                    last_conv.buyer_avatar_url = avatar_url
                            await cls._apply_funpay_unread_alignment(db, last_conv, is_contact_unread)
                            if db.dirty or db.new or db.deleted or chat_sync_plugins.has_pending(db):
                                await db.commit()
                            if alert_texts:
                                await cls._alert_funpay_message(db, connector, last_conv, clean_node, alert_texts, buyer_uid)
                                try:
                                    from app.services.buyer_chat_assistant import BuyerChatAssistant
                                    await BuyerChatAssistant.greet_presale(db, connector, last_conv, buyer_uid, [t for _, t in alert_texts])
                                except Exception as greet_err:
                                    logger.warning(f'[ChatSync] Pre-sale answer failed for node #{clean_node}: {greet_err}')
                        if new_order_alerts:
                            await db.commit()
                            for order_alert in new_order_alerts:
                                await _announce_chat_created_order(order_alert)
                            new_order_alerts.clear()
            return new_msg_count
    @classmethod
    async def _alert_funpay_message(cls, db: AsyncSession, connector: Any, conv: ChatConversation, node: str, messages: List[Tuple[str, str]], buyer_uid: Optional[str]) -> None:
        texts = []
        for ext_id, text in messages:
            if ext_id and ext_id in cls._alerted_message_ids:
                    continue
            if ext_id:
                cls._alerted_message_ids[ext_id] = None
            texts.append(text)
        while len(cls._alerted_message_ids) > 5000:
            cls._alerted_message_ids.pop(next(iter(cls._alerted_message_ids)))
        if not texts:
            return
        else:
            order_label = None
            if conv.order_id:
                order = await db.get(Order, conv.order_id)
                if order:
                    order_label = f"#{str(order.external_order_id).lstrip('#')} · {order.product_name}"
            spawn(cls._send_funpay_message_alert(connector, buyer_name=conv.buyer_name or tr('Покупатель'), node=node, texts=texts, buyer_uid=buyer_uid, order_label=order_label, is_purchase=bool(conv.is_purchase)), name=f'funpay-chat-alert-{node}')
    @classmethod
    async def _send_funpay_message_alert(cls, connector: Any, buyer_name: str, node: str, texts: List[str], buyer_uid: Optional[str], order_label: Optional[str], is_purchase: bool) -> None:
        from app.services.telegram_notifier import TelegramNotifier
        looking = None
        if buyer_uid and buyer_uid != str(connector.user_id or ''):
                try:
                    looking = await connector.fetch_buyer_looking(buyer_uid)
                except Exception as e:
                    logger.debug(f'[ChatSync] Could not read the lot FunPay buyer {buyer_uid} is on: {e}')
        await TelegramNotifier.notify_chat_message(marketplace='funpay', buyer_name=buyer_name, messages=texts, chat_url=f'https://funpay.com/chat/?node={node}', looking_title=looking['title'] if looking else None, looking_url=looking['url'] if looking else None, order_label=order_label, is_purchase=is_purchase)
    @classmethod
    async def get_conversation_orders(cls, db: AsyncSession, conv: ChatConversation) -> List[Order]:
        order_ids = set()
        if conv.order_id:
            order_ids.add(conv.order_id)
        msg_orders_stmt = select(ChatMessage.order_id).where(and_(ChatMessage.conversation_id == conv.id, ChatMessage.order_id.isnot(None))).distinct()
        res = await db.execute(msg_orders_stmt)
        for oid in res.scalars().all():
            if oid:
                order_ids.add(oid)
        conds = []
        if order_ids:
            conds.append(Order.id.in_(list(order_ids)))
        clean_buyer = (conv.buyer_name or '').strip()
        if clean_buyer and (not tr_is('Покупатель', clean_buyer)):
                conds.append(and_(Order.marketplace == conv.marketplace, or_(Order.customer_name.ilike(clean_buyer), Order.customer_id.ilike(clean_buyer))))
        if conv.buyer_id and conv.buyer_id != clean_buyer and ('@' in conv.buyer_id):
                    conds.append(and_(Order.marketplace == conv.marketplace, or_(Order.customer_name.ilike(conv.buyer_id), Order.customer_id.ilike(conv.buyer_id))))
        if not conds:
            return []
        else:
            orders_stmt = select(Order).where(or_(*conds)).order_by(Order.created_at.desc())
            orders_res = await db.execute(orders_stmt)
            orders = orders_res.scalars().all()
            seen = set()
            deduped = []
            for o in orders:
                if o.id not in seen:
                    seen.add(o.id)
                    deduped.append(o)
            return deduped
    STUCK_ORDER_STATUSES = ('requires_manual', 'failed')
    WAITING_WINDOW = timedelta(days=14)
    @staticmethod
    def order_is_stuck(order: Order) -> bool:
        return order.status in ChatSyncService.STUCK_ORDER_STATUSES or (bool(order.requires_manual) and order.status not in ('delivered', 'completed', 'refunded'))
    @classmethod
    async def batch_get_waiting_since(cls, db: AsyncSession, convs: List[ChatConversation], orders_map: Optional[Dict[int, List[Order]]]=None) -> Dict[int, datetime]:
        # ***<module>.ChatSyncService.batch_get_waiting_since: Failure: Different control flow
        convs = [c for c in convs if not c.is_purchase and c.status != 'closed']
        if not convs:
            return {}
        else:
            if orders_map is None:
                orders_map = await cls.batch_get_conversations_orders(db, convs)
            cutoff = datetime.now(timezone.utc) - cls.WAITING_WINDOW
            stuck_since = {}
            for c in convs:
                orders = list(orders_map.get(c.id, []))
                if c.order is not None and all((o.id != c.order.id for o in orders)):
                        orders.append(c.order)
                times = [_ensure_utc(o.updated_at or o.created_at) for o in orders if not cls.order_is_stuck(o) or (o.updated_at or o.created_at)]
                times = [t for t in times if t >= cutoff]
                if times:
                    stuck_since[c.id] = min(times)
            if not stuck_since:
                return {}
            else:
                res = await db.execute(select(ChatMessage.conversation_id, func.max(ChatMessage.created_at)).where(ChatMessage.conversation_id.in_(list(stuck_since)), ChatMessage.sender_type == 'seller', ChatMessage.delivery_status != 'failed').group_by(ChatMessage.conversation_id))
                last_reply = {cid: _ensure_utc(ts) for cid, ts in res.all() if ts is not None}
                return {cid: since for cid, since in stuck_since.items() if cid not in last_reply or last_reply[cid] < since}
    @classmethod
    async def set_conversation_resolved(cls, db: AsyncSession, conversation_id: int, resolved: bool) -> Optional[ChatConversation]:
        conv = await db.get(ChatConversation, conversation_id)
        if not conv:
            return
        else:
            conv.status = 'closed' if resolved else 'open'
            await db.commit()
            await db.refresh(conv)
            return conv
    @classmethod
    async def batch_get_conversations_orders(cls, db: AsyncSession, convs: List[ChatConversation]) -> Dict[int, List[Order]]:
        if not convs:
            return {}
        else:
            conv_ids = [c.id for c in convs]
            direct_order_map = {c.id: set() for c in convs}
            all_order_ids = set()
            for c in convs:
                if c.order_id:
                    direct_order_map[c.id].add(c.order_id)
                    all_order_ids.add(c.order_id)
            msg_orders_stmt = select(ChatMessage.conversation_id, ChatMessage.order_id).where(ChatMessage.conversation_id.in_(conv_ids), ChatMessage.order_id.isnot(None)).distinct()
            msg_res = await db.execute(msg_orders_stmt)
            for cid, oid in msg_res.all():
                if cid in direct_order_map and oid:
                        direct_order_map[cid].add(oid)
                        all_order_ids.add(oid)
            buyer_keys_to_convs = {}
            buyer_names = set()
            for c in convs:
                mp = (c.marketplace or '').lower()
                b_name = (c.buyer_name or '').strip()
                if b_name and (not tr_is('Покупатель', b_name)):
                        buyer_names.add(b_name)
                        buyer_keys_to_convs.setdefault((mp, b_name.lower()), []).append(c.id)
                b_id = (c.buyer_id or '').strip()
                if b_id and '@' in b_id:
                        buyer_names.add(b_id)
                        buyer_keys_to_convs.setdefault((mp, b_id.lower()), []).append(c.id)
            conds = []
            if all_order_ids:
                conds.append(Order.id.in_(list(all_order_ids)))
            if buyer_names:
                conds.append(Order.customer_name.in_(list(buyer_names)))
                conds.append(Order.customer_id.in_(list(buyer_names)))
            results = {c.id: [] for c in convs}
            if not conds:
                return results
            else:
                orders_stmt = select(Order).where(or_(*conds)).order_by(Order.created_at.desc())
                orders_res = await db.execute(orders_stmt)
                all_orders = orders_res.scalars().all()
                seen_orders_per_conv = {c.id: set() for c in convs}
                for ord_item in all_orders:
                    for cid in conv_ids:
                        if ord_item.id in direct_order_map[cid] and ord_item.id not in seen_orders_per_conv[cid]:
                                seen_orders_per_conv[cid].add(ord_item.id)
                                results[cid].append(ord_item)
                    mp = (ord_item.marketplace or '').lower()
                    cust_name = (ord_item.customer_name or '').strip().lower()
                    cust_id = (ord_item.customer_id or '').strip().lower()
                    matched_cids = set(buyer_keys_to_convs.get((mp, cust_name), [])) | set(buyer_keys_to_convs.get((mp, cust_id), []))
                    for cid in matched_cids:
                        if ord_item.id not in seen_orders_per_conv[cid]:
                            seen_orders_per_conv[cid].add(ord_item.id)
                            results[cid].append(ord_item)
                return results
    @classmethod
    async def merge_duplicate_ggsel_conversations(cls, db: AsyncSession) -> int:
        stmt = select(ChatConversation).where(ChatConversation.marketplace == 'ggsel').order_by(ChatConversation.id.asc())
        res = await db.execute(stmt)
        all_gg = res.scalars().all()
        by_email = {}
        for c in all_gg:
            email = (c.buyer_id or c.buyer_name or '').strip().lower()
            if email and '@' in email:
                    by_email.setdefault(email, []).append(c)
        merged_count = 0
        for email, convs in by_email.items():
            if len(convs) <= 1:
                continue
            else:
                canonical = max(convs, key=lambda x: (_ensure_utc(x.last_message_at) or datetime.min.replace(tzinfo=timezone.utc), x.id))
                canonical.external_chat_id = f'gg-{email}'
                canonical.buyer_id = email
                canonical.buyer_name = email
                others = [c for c in convs if c.id != canonical.id]
                for other in others:
                    other_msgs = (await db.execute(select(ChatMessage).where(ChatMessage.conversation_id == other.id))).scalars().all()
                    for m in other_msgs:
                        m.conversation_id = canonical.id
                    canonical.unread_count += other.unread_count
                    await db.delete(other)
                    merged_count += 1
                await db.commit()
        return merged_count
    @classmethod
    async def cleanup_stale_unread_counts(cls, db: AsyncSession) -> int:
        now = datetime.now(timezone.utc)
        cutoff = now - timedelta(days=1)
        stmt = select(ChatConversation).where(and_(ChatConversation.unread_count > 0, ChatConversation.last_message_at.isnot(None), ChatConversation.last_message_at < cutoff))
        res = await db.execute(stmt)
        stale_convs = res.scalars().all()
        cleaned = len(stale_convs)
        for c in stale_convs:
            c.unread_count = 0
            if c.status == 'waiting_reply':
                c.status = 'open'
        if cleaned > 0:
            await db.commit()
            logger.info(f'[ChatSync] Reset stale unread counts for {cleaned} historical conversations')
        return cleaned
    @classmethod
    def note_ggsel_webhook(cls, account_id: int) -> None:
        cls._ggsel_webhooks.update(count=cls._ggsel_webhooks['count'] + 1, last_at=time.time())
        set_bounded(cls._ggsel_webhook_by_account, int(account_id), cls._ggsel_webhooks['last_at'], 500)
    @classmethod
    def ggsel_webhook_note(cls) -> Optional[str]:
        return ggsel_webhook_status.health_note(cls._ggsel_poll.keys(), cls._ggsel_webhooks, cls._ggsel_webhook_by_account)
    @classmethod
    def _note_debate_unread(cls, conv_id: int, invoice: str, cnt_new: int) -> int:
        return ggsel_chat_poll.note_debate_unread(cls._ggsel_debate_unread, conv_id, invoice, cnt_new)
    @classmethod
    def hurry_ggsel_poll(cls, account_ids: Iterable[int]) -> bool:
        moved = False
        for aid in account_ids:
            moved = cls._ggsel_poll.hurry(aid, cls.GGSEL_WEBHOOK_POLL_GAP_SECONDS) or moved
        return moved
    @classmethod
    async def _poll_ggsel_debates(cls, db: AsyncSession, account: MarketplaceAccount) -> int:
        interval = ggsel_chat_poll.effective_poll_interval(cls._ggsel_webhook_by_account.get(account.id))
        try:
            cnt = await cls._sync_ggsel_debates(db, account)
        except GGselRateLimited:
            pause = cls._ggsel_poll.rate_limited(account.id)
            logger.warning(f'[ChatSync] GGsel answered 429 for account #{account.id}: chat poll paused for {pause / 60:.0f} min')
            return 0
        except Exception:
            cls._ggsel_poll.failed(account.id, interval=interval)
            raise
        cls._ggsel_poll.polled(account.id, interval=interval)
        return cnt
    @classmethod
    async def _sync_ggsel_debates(cls, db: AsyncSession, account: MarketplaceAccount) -> int:
        async with cls._get_ggsel_sync_lock():
            return await cls._sync_ggsel_debates_locked(db, account)
    @classmethod
    async def resync_ggsel_invoice(cls, db: AsyncSession, order: Order, account: MarketplaceAccount) -> int:
        # irreducible cflow, using cdg fallback
        # ***<module>.ChatSyncService.resync_ggsel_invoice: Failure: Compilation Error
        inv_id_str = ggsel_chat_poll_fallback.clean_invoice(order.external_order_id)
        if not inv_id_str:
            return 0
        else:
            now = time.monotonic()
            last = cls._ggsel_nudged_at.get(inv_id_str)
            if last is not None and now - last < cls.GGSEL_NUDGE_COOLDOWN_SECONDS:
                return 0
            else:
                cls._ggsel_nudged_at = {k: v for k, v in cls._ggsel_nudged_at.items() if now - v < 600}
                cls._ggsel_nudged_at[inv_id_str] = now
                if not cls._ggsel_webhook_budget.take(account.id):
                    logger.info(f'[ChatSync] GGsel debate #{inv_id_str}: webhook read budget used up, the poll will read it')
                    return 0
                else:
                    paused = cls._ggsel_poll.backing_off(account.id)
                    if paused:
                        last_paused = cls._ggsel_paused_read_at.get(account.id)
                        if last_paused is not None and now - last_paused < cls.GGSEL_PAUSED_WEBHOOK_READ_GAP_SECONDS:
                            logger.info(f'[ChatSync] GGsel debate #{inv_id_str}: webhook read deferred, cabinet paused after a 429')
                            return 0
                        else:
                            cls._ggsel_paused_read_at[account.id] = now
                    raw_key = decrypt_secret(account.credentials_encrypted) or ''
                    if not raw_key:
                        return 0
                    else:
                        client = GGselClient(api_key=raw_key)
                        client.max_retries = 0
                        customer = str(order.customer_name or '').strip().lower()
                        if '@' not in customer:
                            known = (await db.execute(select(ChatConversation.buyer_id).where(ChatConversation.marketplace == 'ggsel', ChatConversation.order_id == order.id, ChatConversation.buyer_id.like('%@%')))).scalar()
                            customer = str(known or '').strip().lower()
                        email = customer if '@' in customer else f'user_{inv_id_str}@ggsel'
                        async with cls._get_ggsel_sync_lock():
                            pass
                with ggsel_chat_alerts.capture_alerts() as alerts:
                    new_count, _ = await cls._ingest_ggsel_debate_messages(db, client, account, inv_id_str, email, email, order.id, strict=True)
                    await db.commit()
                                            if alerts:
                                                ggsel_chat_alerts.dispatch_alerts(buyer_name=email, messages=alerts, inv_id_str=inv_id_str, order=order)
                                            return new_count
                    except GGselRateLimited:
                        if paused:
                            logger.warning(f'[ChatSync] GGsel answered 429 to the webhook read of #{inv_id_str} during a pause')
                                return 0
                            pause = cls._ggsel_poll.rate_limited(account.id)
                            logger.warning(f'[ChatSync] GGsel answered 429 to the webhook read of #{inv_id_str}: chat poll paused for {pause / 60:.0f} min')
                                return 0
                        except DebateReadFailed as e:
                                logger.info(f'[ChatSync] GGsel debate #{inv_id_str}: webhook read failed ({e}), left to the poll')
                                cls.hurry_ggsel_poll([account.id])
                                    return 0
    @classmethod
    async def _ingest_ggsel_debate_messages(cls, db: AsyncSession, client: GGselClient, account: MarketplaceAccount, inv_id_str: str, clean_email: str, buyer_name: str, order_db_id: Optional[int], strict: bool=False) -> Tuple[int, Optional[ChatConversation]]:
        # irreducible cflow, using cdg fallback
        try:
            raw_messages = await client.fetch_debate_messages(inv_id_str, account.seller_id)
        except Exception as e:
            if strict:
                if isinstance(e, GGselRateLimited):
                    raise
                else:
                    raise DebateReadFailed(str(e)) from e
            else:
                logger.debug(f'[ChatSync] Failed to fetch debate messages for GGsel #{inv_id_str}: {e}')
                raw_messages = []
        unified_chat_id = f'gg-{inv_id_str}'
        stored = await ggsel_chat_poll_fallback.load_stored_debate_flags(db, inv_id_str, raw_messages)
        new_msg_count = 0
        last_conv = None
        for m in raw_messages:
            m_id = m.get('id')
            if not m_id:
                continue
            else:
                ext_msg_id = f'gg_{inv_id_str}_{m_id}'
                is_buyer = m.get('buyer') == 1 or m.get('seller') == 1
                is_read = bool(m.get('date_seen')) if is_buyer else True
                if ggsel_chat_poll_fallback.should_skip_stored_debate_msg(stored.get(ext_msg_id), is_buyer=is_buyer, is_read=is_read, msg=m, order_db_id=order_db_id):
                    continue
                else:
                    if not is_buyer and await is_sent_image(db, account.id, ext_msg_id):
                            continue
                    sender_type = 'buyer' if is_buyer else 'seller'
                    sender_name = buyer_name if is_buyer else tr('Вы')
                    text, attachments = await ggsel_chat_poll_fallback.extract_debate_content(m)
                    if not text and (not attachments):
                            continue
                    created_at = _parse_iso_date(m.get('date_written'))
                    conv, _, is_new = await cls.ingest_incoming_message(db=db, marketplace='ggsel', external_chat_id=unified_chat_id, buyer_id=clean_email, buyer_name=buyer_name, content=text, external_message_id=ext_msg_id, order_id=order_db_id, marketplace_account_id=account.id, attachments=attachments, created_at=created_at, sender_type=sender_type, sender_name=sender_name, is_read=is_read, auto_commit=False)
                    last_conv = conv
                    if is_new:
                        new_msg_count += 1
                    ggsel_chat_alerts.collect_debate_alert(ext_msg_id, text, inv_id_str, is_new, is_buyer, is_read, created_at, account)
        return (new_msg_count, last_conv)
    @classmethod
    async def _sync_ggsel_debates_locked(cls, db: AsyncSession, account: MarketplaceAccount) -> int:
        raw_key = decrypt_secret(account.credentials_encrypted) or ''
        if not raw_key:
            return 0
        else:
            client = GGselClient(api_key=raw_key)
            return await ggsel_chat_poll.sync_ggsel_debates_locked(cls, db, account, client=client, ws_manager=ws_manager, debate_read_failed_exc=DebateReadFailed, chat_list_unavailable_exc=ChatListUnavailable, ensure_utc_fn=_ensure_utc, parse_iso_fn=_parse_iso_date)