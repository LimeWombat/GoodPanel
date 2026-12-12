# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/core/background.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import asyncio
import logging
from collections.abc import Coroutine
from typing import Any
logger = logging.getLogger(__name__)
_running: set[asyncio.Task[Any]] = set()
def _on_done(task: asyncio.Task[Any]) -> None:
    _running.discard(task)
    if task.cancelled():
        return
    else:
        exc = task.exception()
        if exc is not None:
            logger.error('Background task %s failed', task.get_name(), exc_info=exc)
def spawn(coro: Coroutine[Any, Any, Any], *, name: str) -> asyncio.Task[Any]:
    task = asyncio.create_task(coro, name=name)
    _running.add(task)
    task.add_done_callback(_on_done)
    return task