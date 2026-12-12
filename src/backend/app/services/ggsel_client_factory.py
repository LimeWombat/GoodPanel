# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/ggsel_client_factory.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from typing import Optional
from sqlalchemy.ext.asyncio import AsyncSession
from app.connectors.ggsel_client import GGselClient
from app.core.crypto import decrypt_secret
from app.models.marketplace_account import MarketplaceAccount
from app.services import account_proxy
async def ggsel_client_for(account: MarketplaceAccount, db: Optional[AsyncSession]=None, *, raw_key: Optional[str]=None, with_seller_id: bool=True) -> GGselClient:
    key = raw_key if raw_key is not None else decrypt_secret(account.credentials_encrypted) or ''
    proxy = await account_proxy.proxy_url(db, account)
    if with_seller_id:
        return GGselClient(api_key=key, proxy=proxy, seller_id=account.seller_id)
    else:
        return GGselClient(api_key=key, proxy=proxy)