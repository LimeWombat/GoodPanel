# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/chat_image_delivery.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import asyncio
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from weakref import WeakValueDictionary
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.models.chat import ChatConversation, ChatMessage
from app.services.chat_attachments import dump_attachments, parse_attachments
OnImageSent = Callable[[int, str], Awaitable[None]]
_reply_locks: WeakValueDictionary[int, asyncio.Lock] = WeakValueDictionary()
@asynccontextmanager
async def reply_lock(message_id: int) -> AsyncIterator[None]:
    lock = _reply_locks.setdefault(message_id, asyncio.Lock())
    async with lock:
        yield
class ImageProgress:
    def __init__(self, db: AsyncSession, message: ChatMessage | None) -> None:
        self.db = db
        self.message = message
        self.items = parse_attachments(message.attachments) if message else []
        self.pending = [i for i, item in enumerate(self.items) if not item.get('sent_key')]
    async def confirm(self, index: int, key: str) -> None:
        if self.message is None:
            return
        else:
            self.items[self.pending[index]]['sent_key'] = key
            self.message.attachments = dump_attachments(self.items)
            await self.db.commit()
async def is_sent_image(db: AsyncSession, account_id: int, key: str) -> bool:
    rows = await db.scalars(select(ChatMessage.attachments).join(ChatConversation, ChatMessage.conversation_id == ChatConversation.id).where(ChatConversation.marketplace_account_id == account_id, ChatMessage.sender_type == 'seller', ChatMessage.attachments.contains(key, autoescape=True)))
    return any((item.get('sent_key') == key for raw in rows for item in parse_attachments(raw)))