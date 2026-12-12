# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/models/chat.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from datetime import datetime
from typing import List, Optional
from sqlalchemy import Boolean, DateTime, ForeignKey, Index, Integer, String, Text, event, false
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.db.base import Base, TimestampMixin
class ChatConversation(Base, TimestampMixin):
    __tablename__ = 'chat_conversations'
    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    marketplace: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    marketplace_account_id: Mapped[Optional[int]] = mapped_column(Integer, ForeignKey('marketplace_accounts.id', ondelete='SET NULL'), nullable=True, index=True)
    external_chat_id: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    buyer_id: Mapped[Optional[str]] = mapped_column(String(100), nullable=True, index=True)
    buyer_name: Mapped[str] = mapped_column(String(150), nullable=False, default='Покупатель')
    buyer_avatar_url: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    order_id: Mapped[Optional[int]] = mapped_column(Integer, ForeignKey('orders.id', ondelete='SET NULL'), nullable=True, index=True)
    last_message_text: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    last_message_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True, index=True)
    unread_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    is_pinned: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_archived: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    status: Mapped[str] = mapped_column(String(50), default='open', nullable=False)
    is_purchase: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false(), nullable=False)
    unread_found_by_read: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false(), nullable=False)
    read_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    autoresponder_paused_until: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    presale_greeted_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    call_seller_alerted_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    messages: Mapped[List['ChatMessage']] = relationship('ChatMessage', back_populates='conversation', cascade='all, delete-orphan', order_by='ChatMessage.created_at.asc()')
    order = relationship('Order')
    marketplace_account = relationship('MarketplaceAccount')
@event.listens_for(ChatConversation.unread_count, 'set')
def _forget_read_found_unread(target: ChatConversation, value: int, _old: object, _initiator: object) -> None:
    if not value:
        target.unread_found_by_read = False
class ChatMessage(Base, TimestampMixin):
    __tablename__ = 'chat_messages'
    __table_args__ = (Index('ix_chat_messages_conv_created_id', 'conversation_id', 'created_at', 'id'),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    conversation_id: Mapped[int] = mapped_column(Integer, ForeignKey('chat_conversations.id', ondelete='CASCADE'), nullable=False, index=True)
    external_message_id: Mapped[Optional[str]] = mapped_column(String(100), nullable=True, index=True)
    sender_type: Mapped[str] = mapped_column(String(50), nullable=False, default='buyer')
    sender_name: Mapped[Optional[str]] = mapped_column(String(150), nullable=True)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    attachments: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    is_read: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    delivery_status: Mapped[str] = mapped_column(String(50), default='sent', nullable=False)
    order_id: Mapped[Optional[int]] = mapped_column(Integer, ForeignKey('orders.id', ondelete='SET NULL'), nullable=True, index=True)
    conversation: Mapped['ChatConversation'] = relationship('ChatConversation', back_populates='messages')
    order = relationship('Order')
class ChatQuickReply(Base, TimestampMixin):
    __tablename__ = 'chat_quick_replies'
    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    title: Mapped[str] = mapped_column(String(100), nullable=False)
    shortcut: Mapped[str] = mapped_column(String(50), nullable=False, unique=True, index=True)
    content: Mapped[str] = mapped_column(Text, nullable=False)
class ChatSettingsModel(Base, TimestampMixin):
    __tablename__ = 'chat_settings'
    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    gemini_enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    gemini_api_key: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    gemini_model: Mapped[str] = mapped_column(String(100), default='gemini-3.8-flash', nullable=False)
    gemini_system_prompt: Mapped[Optional[str]] = mapped_column(Text, nullable=True, default='Ты — вежливый, профессиональный и оперативный помощник службы поддержки магазина цифровых товаров (Steam игры, подарки, ключи, подписки). Отвечай кратко, доброжелательно и по делу. Если покупатель задает вопрос по заказу, используй предоставленные данные заказа. Никогда не обещай бесплатных товаров или скидок без прямого согласования.')
    sound_enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    desktop_notifications_enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    auto_pause_autoresponder: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    autoresponder_pause_minutes: Mapped[int] = mapped_column(Integer, default=30, nullable=False)