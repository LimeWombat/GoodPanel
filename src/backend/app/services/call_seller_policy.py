# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/call_seller_policy.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from __future__ import annotations
import re
from datetime import datetime, timedelta, timezone
from typing import Optional, Sequence
from app.models.chat import ChatConversation
CALL_SELLER_COOLDOWN = timedelta(minutes=30)
_SELLER_WORD = 'прод[ао]в(?:ец|ц[аыу]|цом)'
_PATTERNS: Sequence[re.Pattern[str]] = tuple((re.compile(pattern, re.IGNORECASE) for pattern in [f'\\bпозвать\\s+{_SELLER_WORD}\\b', f'\\bпозови\\s+{_SELLER_WORD}\\b', f'\\bпозовите\\s+{_SELLER_WORD}\\b', f'\\bвызови\\s+{_SELLER_WORD}\\b', f'\\bвызовите\\s+{_SELLER_WORD}\\b', f'\\bнужен\\s+{_SELLER_WORD}\\b', f'\\bсвязаться\\s+с\\s+{_SELLER_WORD}\\b', f'\\bпригласить\\s+{_SELLER_WORD}\\b', f'\\bпозовите\\s+человека\\b', '\\bнужен\\s+человек\\b', '\\bживой\\s+человек\\b', '\\bчеловека\\s+в\\s+чат\\b', '\\bпозовите\\s+оператора\\b', '\\bпозвать\\s+оператора\\b', '\\bнужен\\s+оператор\\b', '\\bcall\\s+(?:the\\s+)?(?:seller|admin|support)\\b', '^[!/]?(?:seller|help|support|продавец|оператор)$']))
def _utc(dt: Optional[datetime]) -> Optional[datetime]:
    if dt is None:
        return
    else:
        if dt.tzinfo is None:
            return dt.replace(tzinfo=timezone.utc)
        else:
            return dt.astimezone(timezone.utc)
def is_call_seller_command(content: str) -> bool:
    text = (content or '').strip()
    if not text:
        return False
    else:
        return any((pattern.search(text) for pattern in _PATTERNS))
def should_trigger_call_seller(conversation: ChatConversation, now: Optional[datetime]=None) -> bool:
    alerted_at = _utc(conversation.call_seller_alerted_at)
    if alerted_at is None:
        return True
    else:
        current = _utc(now) or datetime.now(timezone.utc)
        return current - alerted_at >= CALL_SELLER_COOLDOWN
def reset_call_seller_cooldown(conversation: ChatConversation) -> bool:
    if conversation.call_seller_alerted_at is None:
        return False
    else:
        conversation.call_seller_alerted_at = None
        return True