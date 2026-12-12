# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/account_pass_lock.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from __future__ import annotations
import asyncio
import functools
from typing import Any, Awaitable, Callable, Dict, List
_locks: Dict[Any, List[Any]] = {}
def one_pass_per_account(fn: Callable[..., Awaitable[int]]) -> Callable[..., Awaitable[int]]:
    # ***<module>.one_pass_per_account: Failure: Different bytecode
    @functools.wraps(fn)
    async def wrapper(cls: Any, db: Any, account: Any, *args: Any, **kwargs: Any) -> int:
        # irreducible cflow, using cdg fallback
        # ***<module>.one_pass_per_account.wrapper: Failure: Compilation Error
        key = (fn.__qualname__, account.id)
        entry = _locks.setdefault(key, [asyncio.Lock(), 0])
        entry[1] += 1
            async with entry[0]:
                return await fn(cls, db, account, *args, **kwargs)
                        entry[1] -= 1
                                del _locks[key]
                                del _locks[key]
    return wrapper