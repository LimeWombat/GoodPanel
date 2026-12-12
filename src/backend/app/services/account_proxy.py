# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/account_proxy.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from typing import Optional
from urllib.parse import quote
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.crypto import decrypt_secret
from app.models.marketplace_account import MarketplaceAccount
from app.models.proxy import Proxy
def format_proxy(proxy: Optional[Proxy]) -> Optional[str]:
    if proxy is None:
        return
    else:
        pw = decrypt_secret(proxy.password_encrypted) if proxy.password_encrypted else ''
        auth = f"{quote(proxy.username, safe='')}:{quote(pw, safe='')}@" if proxy.username and pw else ''
        return f'{proxy.protocol}://{auth}{proxy.host}:{proxy.port}'
async def proxy_url(db: Optional[AsyncSession], account: Optional[MarketplaceAccount]) -> Optional[str]:
    if account is None or not account.proxy_id:
        return None
    else:
        if db is not None:
            return format_proxy(await db.get(Proxy, account.proxy_id))
        else:
            from app.db.session import async_session_factory
            async with async_session_factory() as own:
                return format_proxy(await own.get(Proxy, account.proxy_id))