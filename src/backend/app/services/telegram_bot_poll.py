# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/telegram_bot_poll.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from __future__ import annotations
from typing import Any, Dict, List, Set, Tuple
STALE_POLL_PAUSE_S = 5.0
_MENU_COMMANDS = frozenset({'/menu', '/start', '/balance'})
def select_new_updates(results: Any, offset: int) -> Tuple[List[Dict[str, Any]], int, bool]:
    if not isinstance(results, list) or not results:
        return ([], offset, False)
    else:
        next_offset = offset
        seen_ids = set()
        seen_msg_keys = set()
        fresh = []
        for update in results:
            if not isinstance(update, dict):
                continue
            else:
                raw_id = update.get('update_id')
                if not isinstance(raw_id, int) or isinstance(raw_id, bool) or raw_id < 0:
                    continue
                else:
                    if raw_id < offset or raw_id in seen_ids:
                        continue
                    else:
                        seen_ids.add(raw_id)
                        next_offset = max(next_offset, raw_id + 1)
                        if 'message' in update and 'callback_query' not in update and isinstance(update['message'], dict):
                                    msg = update['message']
                                    chat = msg.get('chat')
                                    chat_id = chat.get('id') if isinstance(chat, dict) else None
                                    text = str(msg.get('text') or '').strip()
                                    if chat_id is not None and text:
                                            key = (chat_id, '__menu__' if text in _MENU_COMMANDS else text)
                                            if key in seen_msg_keys:
                                                continue
                                            else:
                                                seen_msg_keys.add(key)
                        fresh.append(update)
        stale = next_offset == offset
        return (fresh, next_offset, stale)