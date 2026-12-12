# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/connectors/funpay_chat_author.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import re
from typing import Any, Optional
AUTHOR_SELECTOR = '.media-user-name, .chat-msg-author'
ITEM_CLASS = 'chat-msg-item'
def _item(msg_div: Any) -> Any:
    return msg_div.find_parent(class_=ITEM_CLASS) or msg_div.select_one(f'.{ITEM_CLASS}') or msg_div
def chat_message_id(msg_div: Any) -> Optional[str]:
    for node in [msg_div, _item(msg_div)]:
        raw = node.get('data-id') or node.get('id') or ''
        found = re.search('\\d+', str(raw))
        if found:
            return found.group(0)
def chat_author_element(msg_div: Any) -> Optional[Any]:
    own = msg_div.select_one(AUTHOR_SELECTOR)
    if own is not None:
        return own
    else:
        chat = msg_div.find_parent(class_='chat') or msg_div.find_parent(class_='chat-message-list')
        if chat is None:
            return
        else:
            for start in [msg_div, _item(msg_div)]:
                for prev in start.find_previous_siblings():
                    found = prev.select_one(AUTHOR_SELECTOR)
                    if found is None:
                        continue
                    else:
                        return found
            return