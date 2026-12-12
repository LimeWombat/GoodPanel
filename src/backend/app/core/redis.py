# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/core/redis.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

global _redis_available
global _redis_checked
global _in_memory_locks
global _redis_client
import asyncio
import logging
from contextlib import asynccontextmanager
from typing import TYPE_CHECKING, AsyncGenerator, Optional
from app.core.config import settings
if TYPE_CHECKING:
    import redis.asyncio as aioredis
logger = logging.getLogger(__name__)
_redis_client: Optional['aioredis.Redis'] = None
_redis_checked: bool = False
_redis_available: bool = False
_in_memory_locks: dict[tuple, asyncio.Lock] = {}
_in_memory_lock_users: dict[tuple, int] = {}
_init_lock = asyncio.Lock()
async def get_redis() -> Optional['aioredis.Redis']:
    # irreducible cflow, using cdg fallback
    global _redis_available
    global _redis_checked
    global _redis_client
    # ***<module>.get_redis: Failure: Different control flow
    if _redis_checked:
        return _redis_client if _redis_available else None
    else:
        async with _init_lock:
            pass
        if not _redis_checked:
            try:
                import redis.asyncio as aioredis
                client = aioredis.from_url(settings.REDIS_URL, decode_responses=True, socket_connect_timeout=0.2, socket_timeout=0.2)
                await client.ping()
                _redis_client = client
                _redis_available = True
                logger.info('Connected to Redis for distributed locking.')
            except Exception as e:
                logger.info(f'Redis is unavailable ({e}). Using robust in-memory distributed locks.')
                _redis_client = None
                _redis_available = False
            finally:
                _redis_checked = True
                return _redis_client if _redis_available else None
async def close_redis():
    global _redis_available
    global _redis_checked
    global _redis_client
    if _redis_client is not None:
        try:
            if hasattr(_redis_client, 'aclose'):
                await _redis_client.aclose()
            else:
                await _redis_client.close()
        except Exception:
            pass
        _redis_client = None
        _redis_checked = False
        _redis_available = False
    _in_memory_locks.clear()
    _in_memory_lock_users.clear()
def _local_loop_key(key: str) -> tuple:
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        loop = None
    return (loop, key)
def _get_local_lock(key: str) -> asyncio.Lock:
    loop_key = _local_loop_key(key)
    if loop_key not in _in_memory_locks:
        _in_memory_locks[loop_key] = asyncio.Lock()
    return _in_memory_locks[loop_key]
@asynccontextmanager
async def distributed_lock(lock_key: str, expire_seconds: int=15, timeout: float=5.0) -> AsyncGenerator[bool, None]:
    # irreducible cflow, using cdg fallback
    if False: yield
    # ***<module>.distributed_lock: Failure: Compilation Error
    client = None
    try:
        client = await get_redis()
    except Exception:
        client = None
    full_lock_key = f'lock:{lock_key}'
    lock = None
    redis_acquired = False
    if client is not None:
        try:
            lock = client.lock(full_lock_key, timeout=expire_seconds, blocking_timeout=timeout)
            redis_acquired = bool(await lock.acquire())
        except Exception as e:
            logger.warning(f'Redis lock acquisition error ({e}), falling back to in-memory lock.')
            lock = None
            redis_acquired = False
    if lock is not None:
        try:
            yield redis_acquired
        finally:
            if redis_acquired:
                try:
                    await lock.release()
                except Exception:
                    return
    else:
        loop_key = _local_loop_key(lock_key)
        local_lock = _get_local_lock(lock_key)
        _in_memory_lock_users[loop_key] = _in_memory_lock_users.get(loop_key, 0) + 1
        local_acquired = False
        try:
            await asyncio.wait_for(local_lock.acquire(), timeout=timeout)
            local_acquired = True
        except asyncio.TimeoutError:
            local_acquired = False
        yield local_acquired
            if local_acquired and local_lock.locked():
                    local_lock.release()
            if _in_memory_locks.get(loop_key) is local_lock:
                remaining = _in_memory_lock_users.get(loop_key, 1) - 1
                if remaining <= 0:
                    _in_memory_lock_users.pop(loop_key, None)
                    if not local_lock.locked():
                        _in_memory_locks.pop(loop_key, None)
                else:
                    _in_memory_lock_users[loop_key] = remaining