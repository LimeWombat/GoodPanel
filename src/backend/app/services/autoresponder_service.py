# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/autoresponder_service.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import html
import logging
import re
from datetime import datetime, timedelta, timezone
from typing import List, Optional
from sqlalchemy import and_, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.i18n import tr
from app.models.autoresponder_rule import AutoresponderRule, RuleTriggerType
from app.models.chat import ChatConversation, ChatMessage
from app.services.account_automation import auto_response_enabled
logger = logging.getLogger(__name__)
MAX_MESSAGE_AGE = timedelta(minutes=5)
COOLDOWN = timedelta(minutes=10)
AUTOREPLY_MARKER = '[Автоответ]'
AUTOREPLY_MARKER_EN = '[Auto-reply]'
def is_autoreply_text(text: str) -> bool:
    head = text.lstrip()[:20]
    return AUTOREPLY_MARKER in head or AUTOREPLY_MARKER_EN in head
def _as_utc(dt: Optional[datetime]) -> Optional[datetime]:
    if dt is None:
        return
    else:
        if dt.tzinfo:
            return dt
        else:
            return dt.replace(tzinfo=timezone.utc)
def rule_matches(rule: AutoresponderRule, text: str, is_first_buyer_message: bool) -> bool:
    trigger = (rule.trigger_type or '').strip().lower()
    pattern = (rule.pattern or '').strip().lower()
    normalized = ' '.join((text or '').lower().split())
    if trigger == RuleTriggerType.FIRST_MESSAGE.value:
        return is_first_buyer_message
    else:
        if not pattern or not normalized:
            return False
        else:
            if trigger == RuleTriggerType.EXACT.value:
                return normalized == ' '.join(pattern.split())
            else:
                if trigger == RuleTriggerType.CONTAINS.value:
                    return pattern in normalized
                else:
                    if trigger == RuleTriggerType.REGEX.value:
                        try:
                            return re.search(pattern, normalized) is not None
                        except re.error:
                            return False
                    else:
                        if trigger == RuleTriggerType.KEYWORD.value:
                            words = [' '.join(w.split()) for w in re.split('[,;\\n]', pattern) if w.strip()]
                            return any((w in normalized for w in words))
                        else:
                            return False
def pick_rule(rules: List[AutoresponderRule], text: str, is_first_buyer_message: bool) -> Optional[AutoresponderRule]:
    active = sorted((r for r in rules if r.is_active), key=lambda r: (-(r.priority or 0), r.id or 0))
    for rule in active:
        if rule_matches(rule, text, is_first_buyer_message):
            return rule
def render_template(template: str, conv: ChatConversation, order=None) -> str:
    # ***<module>.render_template: Failure: Different control flow
    now = datetime.now(timezone.utc)
    values = {'{username}': conv.buyer_name or tr('Покупатель'), '{order_id}': order.external_order_id if order else None or '', '{product_name}': order.product_name if order else None, '{price}': f'{order.total_price:g}' if order.total_price is not None else '', '{date}': now.strftime('%d.%m.%Y'), '{time}': now.strftime('%H:%M')}
    out = template
    for key, val in values.items():
        out = out.replace(key, str(val))
    return out.strip()
class AutoresponderService:
    @classmethod
    async def maybe_reply(cls, db: AsyncSession, conv: ChatConversation, msg: ChatMessage) -> Optional[ChatMessage]:
        # ***<module>.AutoresponderService.maybe_reply: Failure: Different control flow
        if msg.sender_type != 'buyer' or not msg.content:
            return None
        else:
            if getattr(conv, 'is_purchase', False):
                return
            else:
                if is_autoreply_text(msg.content):
                    return
                else:
                    now = datetime.now(timezone.utc)
                    msg_time = _as_utc(msg.created_at) or now
                    if now - msg_time > MAX_MESSAGE_AGE:
                        return
                    else:
                        paused_until = _as_utc(conv.autoresponder_paused_until)
                        if paused_until and paused_until > now:
                            return
                        else:
                            if not await auto_response_enabled(db, conv.marketplace_account_id):
                                return
                            else:
                                rules = (await db.execute(select(AutoresponderRule).where(AutoresponderRule.is_active == True))).scalars().all()
                                if not rules:
                                    return
                                else:
                                    newer = await db.execute(select(func.count(ChatMessage.id)).where(and_(ChatMessage.conversation_id == conv.id, ChatMessage.id != msg.id, ChatMessage.created_at > msg_time)))
                                    if (newer.scalar() or 0) > 0:
                                        return
                                    else:
                                        last_bot = await db.execute(select(func.max(ChatMessage.created_at)).where(and_(ChatMessage.conversation_id == conv.id, ChatMessage.sender_type == 'bot')))
                                        last_bot_at = _as_utc(last_bot.scalar())
                                        if last_bot_at and now - last_bot_at < COOLDOWN:
                                            return
                                        else:
                                            earlier_buyer = await db.execute(select(func.count(ChatMessage.id)).where(and_(ChatMessage.conversation_id == conv.id, ChatMessage.sender_type == 'buyer', ChatMessage.id != msg.id)))
                                            is_first = (earlier_buyer.scalar() or 0) == 0
                                            rule = pick_rule(list(rules), msg.content, is_first)
                                            if not rule:
                                                return
                                            else:
                                                from app.models.order import Order
                                                from app.services.chat_sync_service import ChatSyncService
                                                order = await db.get(Order, conv.order_id) if conv.order_id else None
                                                text = render_template(rule.response_template or '', conv, order)
                                                if not text:
                                                    return
                                                else:
                                                    delivered = await ChatSyncService._dispatch_to_marketplace(db, conv, text, None, conv.order_id, is_auto=True)
                                                    reply = ChatMessage(conversation_id=conv.id, order_id=conv.order_id, sender_type='bot', sender_name=tr('Автоответ'), content=text, is_read=True, delivery_status='sent' if delivered else 'failed', created_at=datetime.now(timezone.utc))
                                                    db.add(reply)
                                                    await db.commit()
                                                    logger.info(f'[Autoresponder] Rule #{rule.id} \'{rule.name}\' answered conv #{conv.id} (delivered={delivered})')
                                                    if rule.send_telegram_alert:
                                                        try:
                                                            from app.services.telegram_notifier import TelegramNotifier
                                                            await TelegramNotifier.send_message(tr('Автоответ «{rule_name}» ответил покупателю {buyer_name} ({marketplace}): {text}', rule_name=html.escape(str(rule.name)), buyer_name=html.escape(str(conv.buyer_name)), marketplace=conv.marketplace, text=html.escape(msg.content[:200])))
                                                        except Exception as e:
                                                            logger.warning(f'[Autoresponder] Telegram alert failed: {e}')
                                                        return reply