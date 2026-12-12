# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/chat_dedup.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from typing import List, Optional
def same_message_sender_types(marketplace: str, sender_type: str, external_message_id: Optional[str]) -> List[str]:
    if sender_type == 'seller':
        return [sender_type, 'bot']
    else:
        if marketplace == 'funpay' and sender_type == 'buyer' and (not external_message_id):
            return [sender_type, 'seller', 'bot']
        else:
            return [sender_type]