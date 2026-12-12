# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/buyer_chat_assistant.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import logging
import re
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Mapping, Optional
from sqlalchemy import and_, select
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.background import spawn
from app.core.i18n import tr
from app.models.chat import ChatConversation, ChatMessage
from app.models.cloned_lot import ClonedLot
from app.models.order import Order
from app.services.account_automation import auto_response_enabled, automatic_message_block_reason
from app.services.buyer_chat_texts import after_payment_steps, input_reminder, meta_input_hint, presale_message, wrong_format_message
from app.services.funpay_listing.spec import read_funpay_meta
logger = logging.getLogger(__name__)
REMINDER_DELAYS = (timedelta(minutes=10), timedelta(minutes=40))
WRONG_FORMAT_MAX_ANSWERS = 3
WRONG_FORMAT_GAP = timedelta(minutes=2)
_OFFER_ID = re.compile('[?&]id=(\\d+)')
def _as_utc(dt: Optional[datetime]) -> Optional[datetime]:
    if dt is None:
        return
    else:
        if dt.tzinfo:
            return dt
        else:
            return dt.replace(tzinfo=timezone.utc)
def next_reminder_due(reminders_sent: int, last_reminded_at: Optional[datetime], order_created_at: Optional[datetime], now: datetime) -> bool:
    if reminders_sent >= len(REMINDER_DELAYS):
        return False
    else:
        since = _as_utc(last_reminded_at) or _as_utc(order_created_at)
        if since is None:
            return False
        else:
            return now - since >= REMINDER_DELAYS[reminders_sent]
class BuyerChatAssistant:
    _greeted: set[int] = set()
    _wrong_format_answers: dict[int, tuple[int, Optional[datetime]]] = {}
    @classmethod
    async def remind_missing_input(cls, db: AsyncSession, order: Order, meta: Mapping[str, Any], game: str, buyer_wrote: bool) -> bool:
        now = datetime.now(timezone.utc)
        sent = order.buyer_input_reminders or 0
        if not next_reminder_due(sent, order.buyer_input_reminded_at, order.created_at, now):
            return False
        else:
            if await automatic_message_block_reason(db, order) is not None:
                return False
            else:
                if await cls._seller_is_talking(db, order):
                    return False
                else:
                    text = input_reminder(meta_input_hint(meta, game), order.product_name or 'FunPay', buyer_wrote, sent + 1)
                    order.buyer_input_reminders = sent + 1
                    order.buyer_input_reminded_at = now
                    await db.commit()
                    from app.services import marketplace_delivery
                    delivered = await marketplace_delivery.engine()._deliver_to_marketplace(db, order, text, with_details=False)
                    logger.info(f'[BuyerChat] Reminder {sent + 1}/{len(REMINDER_DELAYS)} for FunPay order #{order.external_order_id} (buyer_wrote={buyer_wrote}, delivered={delivered})')
                    return bool(delivered)
    @classmethod
    async def handle_missing_input(cls, db: AsyncSession, order: Order, meta: Mapping[str, Any], game: str, messages: list[str]) -> None:
        # ***<module>.BuyerChatAssistant.handle_missing_input: Failure: Different control flow
        seen = order.buyer_input_msgs_seen or 0
        if len(messages) <= seen:
            await cls.remind_missing_input(db, order, meta, game, buyer_wrote=bool(messages))
            return
        else:
            now = datetime.now(timezone.utc)
            order.buyer_input_msgs_seen = len(messages)
            order.buyer_input_reminded_at = now
            await db.commit()
            last = messages[(-1)]
            try:
                from app.services.telegram_notifier import TelegramNotifier
                await TelegramNotifier.notify_buyer_input_problem(marketplace=order.marketplace, order_id=order.external_order_id or str(order.id), product_name=order.product_name or '', buyer_name=order.customer_name or tr('Покупатель'), buyer_text=last)
            except Exception as e:
                logger.warning(f'[BuyerChat] Telegram alert for #{order.external_order_id} failed: {e}')
            if await automatic_message_block_reason(db, order) is None and await cls._seller_is_talking(db, order):
                return None
            else:
                answered, last_answer = cls._wrong_format_answers.get(order.id, (0, None))
                if answered >= WRONG_FORMAT_MAX_ANSWERS or (last_answer and now - last_answer < WRONG_FORMAT_GAP):
                    return None
                else:
                    cls._wrong_format_answers[order.id] = (answered + 1, now)
                    from app.services import marketplace_delivery
                    text = wrong_format_message(meta_input_hint(meta, game), last)
                    delivered = await marketplace_delivery.engine()._deliver_to_marketplace(db, order, text, with_details=False)
                    logger.info(f'[BuyerChat] Unreadable data for FunPay order #{order.external_order_id}: asked to fix ({delivered})')
    @staticmethod
    async def _seller_is_talking(db: AsyncSession, order: Order) -> bool:
        conv = (await db.execute(select(ChatConversation).where(ChatConversation.order_id == order.id).limit(1))).scalar_one_or_none()
        paused_until = _as_utc(conv.autoresponder_paused_until) if conv else None
        return bool(paused_until and paused_until > datetime.now(timezone.utc))
    @classmethod
    async def should_greet(cls, db: AsyncSession, conv: ChatConversation, texts: list[str]) -> bool:
        from app.services.chat_sync_service import ChatSyncService
        if conv.marketplace != 'funpay' or conv.is_purchase or conv.order_id or conv.presale_greeted_at:
            return False
        else:
            if any((ChatSyncService.is_call_seller_intent(t) for t in texts)):
                return False
            else:
                paused_until = _as_utc(conv.autoresponder_paused_until)
                if paused_until and paused_until > datetime.now(timezone.utc):
                    return False
                else:
                    if not await auto_response_enabled(db, conv.marketplace_account_id):
                        return False
                    else:
                        talked = await db.execute(select(ChatMessage.id).where(and_(ChatMessage.conversation_id == conv.id, ChatMessage.sender_type.in_(('seller', 'bot')) | (ChatMessage.sender_type == 'system') & ChatMessage.content.like('%оплатил заказ%'))).limit(1))
                        if talked.first() is not None:
                            return False
                        else:
                            bought = await db.execute(select(Order.id).where(and_(Order.marketplace == 'funpay', Order.customer_name == conv.buyer_name)).limit(1))
                            return bought.first() is None
    @classmethod
    async def greet_presale(cls, db: AsyncSession, connector: Any, conv: ChatConversation, buyer_uid: Optional[str], texts: list[str]) -> None:
        if conv.id in cls._greeted or not await cls.should_greet(db, conv, texts):
            return None
        else:
            cls._greeted.add(conv.id)
            conv.presale_greeted_at = datetime.now(timezone.utc)
            await db.commit()
            spawn(cls._send_presale(conv.id, connector, buyer_uid), name=f'funpay-presale-{conv.id}')
    @classmethod
    async def _send_presale(cls, conv_id: int, connector: Any, buyer_uid: Optional[str]) -> None:
        # irreducible cflow, using cdg fallback
        # ***<module>.BuyerChatAssistant._send_presale: Failure: Different control flow
        from app.db.session import async_session_maker
        from app.services.chat_sync_service import ChatSyncService
        looking = None
        if buyer_uid and buyer_uid != str(getattr(connector, 'user_id', '') or ''):
                try:
                    looking = await connector.fetch_buyer_looking(buyer_uid)
                except Exception as e:
                    logger.debug(f'[BuyerChat] Could not read the lot buyer {buyer_uid} is on: {e}')
        async with async_session_maker() as db:
            conv = await db.get(ChatConversation, conv_id)
            if conv is None:
                return
                title, steps = await cls._lot_instructions(db, conv.marketplace_account_id, looking)
                text = presale_message(title, steps)
                delivered = await ChatSyncService._dispatch_to_marketplace(db, conv, text, None, None, is_auto=True)
                db.add(ChatMessage(conversation_id=conv.id, sender_type='bot', sender_name=tr('Автоответ'), content=text, is_read=True, delivery_status='sent' if delivered else 'failed', created_at=datetime.now(timezone.utc)))
                await db.commit()
                logger.info(f'[BuyerChat] Pre-sale answer to conv #{conv_id} (lot={title!r}, delivered={delivered})')
    @staticmethod
    async def _lot_instructions(db: AsyncSession, account_id: Optional[int], looking: Optional[Dict[str, str]]) -> tuple[Optional[str], str]:
        if not looking:
            return (None, '')
        else:
            title = looking.get('title') or None
            m = _OFFER_ID.search(looking.get('url') or '')
            if not m:
                return (title, '')
            else:
                stmt = select(ClonedLot).where(ClonedLot.target_lot_id == m.group(1), ClonedLot.status != 'deleted')
                if account_id is not None:
                    stmt = stmt.where(ClonedLot.target_account_id == account_id)
                lot = (await db.execute(stmt.limit(1))).scalar_one_or_none()
                meta = read_funpay_meta(lot.custom_options) if lot else None
                if not lot or not meta:
                    return (title, '')
                else:
                    return (title, after_payment_steps(meta, lot.game_name or ''))