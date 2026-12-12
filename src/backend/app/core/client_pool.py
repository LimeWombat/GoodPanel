# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/core/client_pool.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import asyncio
import weakref
from typing import Any, Callable, Dict, Hashable
import httpx
from httpx._client import ClientState
_REAL_CLIENT = httpx.AsyncClient
class PooledAsyncClient(_REAL_CLIENT):
    # ***<module>.PooledAsyncClient: Failure: Different bytecode
    async def __aenter__(self) -> PooledAsyncClient:
        if self._state == ClientState.UNOPENED:
            await super().__aenter__()
        return self
    async def force_close(self, *exc_info: Any) -> None:
        # ***<module>.PooledAsyncClient.__aexit__, None: Failure: Missing bytecode
        pass
        if self._state != ClientState.CLOSED:
            await super().__aexit__()
_pools: 'weakref.WeakKeyDictionary[asyncio.AbstractEventLoop, Dict[Hashable, PooledAsyncClient]]' = weakref.WeakKeyDictionary()
def pooled_client(key: Hashable, factory_kwargs: Callable[[], Dict[str, Any]]) -> httpx.AsyncClient:
    if httpx.AsyncClient is not _REAL_CLIENT:
        return httpx.AsyncClient(**factory_kwargs())
    else:
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            return httpx.AsyncClient(**factory_kwargs())
        pool = _pools.setdefault(loop, {})
        client = pool.get(key)
        if client is None or client.is_closed:
            client = PooledAsyncClient(**factory_kwargs())
            pool[key] = client
        return client
async def close_all() -> None:
    pool = _pools.pop(asyncio.get_running_loop(), {})
    for client in pool.values():
        if not client.is_closed:
            await client.force_close()
def retire(key: Hashable, close_after_s: float) -> None:
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        return
    client = _pools.get(loop, {}).pop(key, None)
    if client is None:
        return
    else:
        async def close_later() -> None:
            await asyncio.sleep(close_after_s)
            await client.force_close()
        from app.core.background import spawn
        spawn(close_later(), name='client-pool-retire')