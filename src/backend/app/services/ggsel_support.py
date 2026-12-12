# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/ggsel_support.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

global _lock
# ***<module>: Failure: Different bytecode
import asyncio
import logging
import time
from typing import Any, Dict, List, Optional, Tuple
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.ggsel_pace import GGselRateLimited, PollSchedule
from app.core.i18n import tr
from app.models.marketplace_account import MarketplaceAccount
from app.services.review_sync import ggsel_client
logger = logging.getLogger(__name__)
UNREAD_TTL = 180.0
_unread: Dict[int, Tuple[float, Dict[int, bool]]] = {}
_support_ids: Dict[int, Optional[int]] = {}
_schedule = PollSchedule(UNREAD_TTL)
_lock: Optional[asyncio.Lock] = None
def _get_lock() -> asyncio.Lock:
    global _lock
    if _lock is None:
        _lock = asyncio.Lock()
    return _lock
def reset() -> None:
    _unread.clear()
    _support_ids.clear()
    _schedule.reset()
async def accounts(db: AsyncSession) -> List[MarketplaceAccount]:
    rows = await db.execute(select(MarketplaceAccount).where(MarketplaceAccount.marketplace == 'ggsel', MarketplaceAccount.is_active.is_(True)).order_by(MarketplaceAccount.id))
    return list(rows.scalars().all())
def _chat_row(c: Dict[str, Any], support_id: Optional[int]) -> Dict[str, Any]:
    last = c.get('last_message') or {}
    kind = 'support' if support_id and c.get('id') == support_id else 'notifications'
    return {'id': c.get('id'), 'kind': kind, 'title': (c.get('user') or {}).get('username') or (tr('Поддержка') if kind == 'support' else tr('Уведомления')), 'unread': bool(c.get('has_unread_messages')), 'can_reply': kind == 'support', 'last_text': (last.get('text') or '').strip()[:300], 'last_at': last.get('created_at'), 'last_mine': bool(last.get('is_current_user'))}
async def _support_id(client: Any, account_id: int) -> Optional[int]:
    if _support_ids.get(account_id) is None:
        _support_ids[account_id] = await client.fetch_support_chat_id()
    return _support_ids[account_id]
async def chats(account: MarketplaceAccount) -> List[Dict[str, Any]]:
    client = await ggsel_client(account)
    try:
        support_id = await _support_id(client, account.id)
        rows = [_chat_row(c, support_id) for c in await client.fetch_system_conversations()]
    except GGselRateLimited:
        _schedule.rate_limited(account.id)
        raise
    rows.sort(key=lambda r: r['kind'] != 'support')
    _unread[account.id] = (time.monotonic(), {r['id']: r['unread'] for r in rows})
    _schedule.polled(account.id)
    return rows
async def send(account: MarketplaceAccount, conversation_id: int) -> List[Dict[str, Any]]:
    # ***<module>.messages, None: Failure: Compilation Error
    rows = await (await ggsel_client(account)).fetch_conversation_messages(conversation_id)
    out = [{'id': m.get('id'), 'text': m.get('text') or '', 'at': m.get('created_at'), 'mine': bool(m.get('is_current_user')), 'author': (m.get('author') or {}).get('username') or '', 'image_url': m.get('image_url')} if isinstance(m, dict) else {}
    out.reverse()
    return out
    # ***<module>.mark_read, None: Failure: Missing bytecode
    await (await ggsel_client(account)).mark_conversation_read(conversation_id)
    cached = _unread.get(account.id)
    if cached and conversation_id in cached[1]:
            cached[1][conversation_id] = False
    # ***<module>.send: Failure: Different control flow
    await (await ggsel_client(account)).send_conversation_message(conversation_id, text)
async def unread_count(db: AsyncSession) -> int:
    # irreducible cflow, using cdg fallback
    # ***<module>.unread_count: Failure: Different control flow
    total = 0
    for account in await accounts(db):
            if _schedule.due(account.id):
                async with _get_lock():
                    if _schedule.due(account.id):
                        try:
                            await chats(account)
                        except GGselRateLimited:
                            logger.warning(f'[GGSel support] 429 for account #{account.id}: unread check paused')
                        except Exception as e:
                            _schedule.failed(account.id)
                            logger.info(f'[GGSel support] unread check failed for account #{account.id}: {e}')
                            cached = _unread.get(account.id)
                            if cached:
                                total += sum(cached[1].values())
            return total