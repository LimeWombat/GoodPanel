# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/chat_sync_plugins.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from __future__ import annotations
import asyncio
import logging
from datetime import datetime, timezone
from typing import Any, Dict, Optional, Tuple
from sqlalchemy import event
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.background import spawn
from app.db.session import async_session_factory
from app.models.ai_draft import KIND_CHAT
from app.models.chat import ChatConversation, ChatMessage
from app.services import plugin_dispatch
logger = logging.getLogger(__name__)
_PENDING_KEY = '_ai_chat_pending'
_HOOKED_KEY = '_ai_chat_hooked'
_tasks: set[asyncio.Task[Any]] = set()
async def try_plugin_chat(db: AsyncSession, conv: ChatConversation, content: str) -> bool:
    # irreducible cflow, using cdg fallback
    try:
        return await plugin_dispatch.handle_message(db, conv, content)
    except Exception as pe:
        logger.warning(f'[ChatSync] Plugin chat step failed for conv #{conv.id}: {pe}', exc_info=True)
        return False
def _ts_key(value: Optional[datetime]) -> float:
    if value is None:
        return 0.0
    else:
        utc = value if value.tzinfo else value.replace(tzinfo=timezone.utc)
        return utc.timestamp()
async def _run_ai_reply(conv_id: int, msg_id: int) -> None:
    # irreducible cflow, using cdg fallback
    # ***<module>._run_ai_reply: Failure: Compilation Error
    from app.services import ai_chat_reply
    async with async_session_factory() as bg_db:
            conv = await bg_db.get(ChatConversation, conv_id)
            msg = await bg_db.get(ChatMessage, msg_id)
            if conv is None or msg is None or getattr(conv, 'is_purchase', False):
                return
                    await ai_chat_reply.maybe_reply(bg_db, conv, msg)
                    except Exception as exc:
                            logger.warning(f'[ChatSync] AI reply step failed for conv #{conv_id}: {exc}', exc_info=True)
def _schedule_ai(conv_id: int, msg_id: int) -> None:
    task = spawn(_run_ai_reply(conv_id, msg_id), name=f'ai-chat-reply-{conv_id}-{msg_id}')
    _tasks.add(task)
    task.add_done_callback(_tasks.discard)
def _on_after_commit(session: Any) -> None:
    pending = session.info.pop(_PENDING_KEY, None) or {}
    for conv_id in sorted(pending):
        _schedule_ai(conv_id, pending[conv_id][1])
def _on_after_rollback(session: Any) -> None:
    session.info.pop(_PENDING_KEY, None)
def _ensure_hooks(db: AsyncSession) -> None:
    if db.info.get(_HOOKED_KEY):
        return
    else:
        sync = db.sync_session
        event.listen(sync, 'after_commit', _on_after_commit)
        event.listen(sync, 'after_rollback', _on_after_rollback)
        db.info[_HOOKED_KEY] = True
def _enqueue(db: AsyncSession, conv_id: int, msg_id: int, ts_key: float) -> None:
    pending = db.info.setdefault(_PENDING_KEY, {})
    candidate = (ts_key, msg_id)
    prev = pending.get(conv_id)
    if prev is None or candidate > prev:
        pending[conv_id] = candidate
def has_pending(db: AsyncSession) -> bool:
    return bool(db.info.get(_PENDING_KEY))
async def drain() -> None:
    while _tasks:
        await asyncio.gather(*list(_tasks), return_exceptions=True)
async def mark_chat_replied(db: AsyncSession, conv_id: int) -> None:
    from app.services import ai_reply_common
    await ai_reply_common.mark_target_used(db, KIND_CHAT, conv_id)
async def autoreply_step(db: AsyncSession, conv: ChatConversation, msg: ChatMessage, *, deferred: bool=False) -> None:
    from app.services import ai_chat_reply, ai_reply_common
    from app.services.autoresponder_service import AutoresponderService
    if await AutoresponderService.maybe_reply(db, conv, msg) is not None:
        return
    else:
        if getattr(conv, 'is_purchase', False) or msg.sender_type != 'buyer' or (not msg.content):
            return None
        else:
            if conv.id is None or msg.id is None:
                return None
            else:
                if not await ai_reply_common.is_active(db, ai_chat_reply.SLUG):
                    return
                else:
                    if deferred:
                        _enqueue(db, conv.id, msg.id, _ts_key(msg.created_at))
                        _ensure_hooks(db)
                    else:
                        _schedule_ai(conv.id, msg.id)