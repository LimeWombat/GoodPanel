# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/connectors/base.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from abc import ABC, abstractmethod
from typing import Any, Dict, Optional
class BaseConnector(ABC):
    def __init__(self, account_id: int, credentials: Dict[str, Any], proxy: Optional[str]=None):
        self.account_id = account_id
        self.credentials = credentials
        self.proxy = proxy
    @abstractmethod
    async def check_connection(self) -> tuple[bool, str]:
        pass
    @abstractmethod
    async def deliver_payload(self, external_order_id: str, payload_text: str) -> bool:
        pass
    @abstractmethod
    async def send_chat_message(self, chat_id: str, message: str) -> bool:
        pass
BaseMarketplaceConnector = BaseConnector