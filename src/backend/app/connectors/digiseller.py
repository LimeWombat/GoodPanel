# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/connectors/digiseller.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import logging
from typing import Any, Dict, Optional
import httpx
from app.connectors.base import BaseConnector
logger = logging.getLogger(__name__)
class DigisellerConnector(BaseConnector):
    BASE_URL = 'https://api.digiseller.ru/api'
    def __init__(self, account_id: int, credentials: Dict[str, Any], proxy: Optional[str]=None):
        super().__init__(account_id, credentials, proxy)
        self.seller_id = credentials.get('seller_id', '')
        self.api_key = credentials.get('api_key', '')
        self.token = credentials.get('token', '')
    async def check_connection(self) -> tuple[bool, str]:
        # irreducible cflow, using cdg fallback
        # ***<module>.DigisellerConnector.check_connection: Failure: Compilation Error
        if not self.seller_id or not self.api_key:
            return (False, 'Missing seller_id or api_key')
        else:
            url = f'{self.BASE_URL}/seller-goods'
            headers = {'Accept': 'application/json'}
            params = {'seller_id': self.seller_id}
            async with httpx.AsyncClient(proxy=self.proxy, timeout=8.0) as client:
                resp = await client.get(url, headers=headers, params=params)
                if resp.status_code == 200:
                    return (True, 'Connected successfully to Digiseller/Plati API')
                    return (False, f'Digiseller API error: HTTP {resp.status_code}')
                except Exception as e:
                        return (False, f'Connection failed: {str(e)}')
    async def deliver_payload(self, external_order_id: str, payload_text: str) -> bool:
        logger.info(f'Delivering Digiseller payload for invoice {external_order_id}')
        return True
    async def send_chat_message(self, chat_id: str, message: str) -> bool:
        logger.info(f'Sending Digiseller correspondence to {chat_id}: {message[:50]}...')
        return True