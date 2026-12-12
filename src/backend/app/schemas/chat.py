# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/schemas/chat.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from typing import List, Optional
from pydantic import BaseModel, field_validator
from app.schemas.order import OrderOut
from app.schemas.utc import UtcDatetime
class ChatMessageBase(BaseModel):
    content: str = ''
    attachments: Optional[str] = None
    order_id: Optional[int] = None
class ChatMessageCreate(ChatMessageBase):
    pass
class ChatMessageOut(BaseModel):
    id: int
    conversation_id: int
    order_id: Optional[int] = None
    external_message_id: Optional[str] = None
    sender_type: str
    sender_name: Optional[str] = None
    content: str
    attachments: Optional[str] = None
    is_read: bool
    delivery_status: str
    failure_reason: Optional[str] = None
    created_at: UtcDatetime
    updated_at: UtcDatetime
    class Config:
        from_attributes = True
class ChatConversationOut(BaseModel):
    id: int
    marketplace: str
    marketplace_account_id: Optional[int] = None
    external_chat_id: str
    buyer_id: Optional[str] = None
    buyer_name: str
    buyer_avatar_url: Optional[str] = None
    order_id: Optional[int] = None
    external_conversation_id: Optional[str] = None
    last_message_text: Optional[str] = None
    last_message_at: Optional[UtcDatetime] = None
    unread_count: int = 0
    is_pinned: bool = False
    is_archived: bool = False
    status: str = 'open'
    is_purchase: bool = False
    autoresponder_paused_until: Optional[UtcDatetime] = None
    order: Optional[OrderOut] = None
    orders: List[OrderOut] = []
    matched_snippet: Optional[str] = None
    waiting_since: Optional[UtcDatetime] = None
    created_at: UtcDatetime
    updated_at: UtcDatetime
    class Config:
        from_attributes = True
class ChatConversationStatusUpdate(BaseModel):
    resolved: bool
class ChatConversationDetail(ChatConversationOut):
    messages: List[ChatMessageOut] = []
class ChatQuickReplyBase(BaseModel):
    title: str
    shortcut: str
    content: str
class ChatQuickReplyCreate(ChatQuickReplyBase):
    pass
class ChatQuickReplyUpdate(BaseModel):
    title: Optional[str] = None
    shortcut: Optional[str] = None
    content: Optional[str] = None
class ChatQuickReplyOut(ChatQuickReplyBase):
    id: int
    created_at: UtcDatetime
    updated_at: UtcDatetime
    class Config:
        from_attributes = True
class ChatSettingsBase(BaseModel):
    gemini_enabled: bool = False
    gemini_api_key: Optional[str] = None
    gemini_model: str = 'gemini-3.8-flash'
    gemini_system_prompt: Optional[str] = None
    sound_enabled: bool = True
    desktop_notifications_enabled: bool = False
    auto_pause_autoresponder: bool = True
    autoresponder_pause_minutes: int = 30
class ChatSettingsUpdate(BaseModel):
    gemini_enabled: Optional[bool] = None
    gemini_api_key: Optional[str] = None
    gemini_model: Optional[str] = None
    gemini_system_prompt: Optional[str] = None
    sound_enabled: Optional[bool] = None
    desktop_notifications_enabled: Optional[bool] = None
    auto_pause_autoresponder: Optional[bool] = None
    autoresponder_pause_minutes: Optional[int] = None
GEMINI_KEY_MASK = '••••'
def mask_secret(value: Optional[str]) -> Optional[str]:
    if not value:
        return
    else:
        return GEMINI_KEY_MASK + value[(-4):]
class ChatSettingsOut(ChatSettingsBase):
    id: int
    created_at: UtcDatetime
    updated_at: UtcDatetime
    @field_validator('gemini_api_key', mode='after')
    @classmethod
    def _hide_key(cls, value: Optional[str]) -> Optional[str]:
        return mask_secret(value)
    class Config:
        from_attributes = True
class OtpChallengeCreateRequest(BaseModel):
    action_type: str = 'nova_repurchase'
class OtpChallengeResponse(BaseModel):
    challenge_id: str
    code: str
    expires_in_seconds: int = 60
    order_id: int
    action_type: str
    warning_message: str
class OtpExecuteSpendRequest(BaseModel):
    challenge_id: str
    code: str
    confirmed_checkbox: bool
    action_type: str
    custom_payload: Optional[str] = None
class AiSuggestRequest(BaseModel):
    custom_instruction: Optional[str] = None
class AiSuggestResponse(BaseModel):
    suggested_reply: str
    model_used: str
    context_summary: Optional[str] = None