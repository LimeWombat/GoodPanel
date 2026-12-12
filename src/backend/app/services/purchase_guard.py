# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/purchase_guard.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

global closing
import asyncio
import contextlib
import html
import logging
from typing import Any, AsyncIterator, Callable, Coroutine, TypeVar
import anyio
logger = logging.getLogger(__name__)
T = TypeVar('T')
STOP_ALERT_SECONDS = 60.0
STOP_LATE_ALERT_SECONDS = 240.0
ALERT_SEND_SECONDS = 10.0
STOP_DRAIN_SECONDS = 280.0
purchases: 'set[asyncio.Task[Any]]' = set()
_told: 'set[str]' = set()
closing = False
class StopInProgress(asyncio.CancelledError):
    pass
def gate(order_key: str) -> None:
    if closing:
        logger.warning(f'[Fulfillment] Stop in progress: no purchase for {order_key}, the order waits for the restart')
        raise StopInProgress(f'stop in progress: {order_key}')
def reopen() -> None:
    global closing
    closing = False
def track(cls: Any, coro: Coroutine[Any, Any, T]) -> 'asyncio.Task[T]':
    task = asyncio.ensure_future(coro)
    cls._active_fulfillments += 1
    purchases.add(task)
    task.add_done_callback(cls._purchase_done)
    return task
def done(cls: Any, task: 'asyncio.Task[Any]') -> None:
    purchases.discard(task)
    cls._active_fulfillments -= 1
    if cls._active_fulfillments <= 0 and cls._drain_event:
            cls._drain_event.set()
async def run(cls: Any, coro: Coroutine[Any, Any, T], order_ref: str) -> T:
    # irreducible cflow, using cdg fallback
    # ***<module>.run: Failure: Compilation Error
    task = cls._track_purchase(coro)
    task.set_name(f'purchase {order_ref}')
    held = None
            try:
                if held is None:
                    result = await asyncio.shield(task)
                else:
                    with anyio.CancelScope(shield=True):
                        result = await asyncio.shield(task)
            except asyncio.CancelledError as cancel:
                if task.done():
                    if not task.cancelled() and task.exception() is not None:
                            logger.error(f'[Fulfillment] Purchase of {order_ref} failed as its caller was cancelled', exc_info=task.exception())
                    raise
                else:
                    if held is None:
                        logger.warning(f'[Fulfillment] Stop waits for the purchase of {order_ref} in flight')
                    held = cancel
            except Exception:
                if held is None:
                    raise
                else:
                    logger.exception(f'[Fulfillment] Purchase of {order_ref} held through a cancel of its caller failed')
                    raise held from None
            else:
                if held is not None:
                    raise held
                else:
                    return result
async def wait_passes(passes: 'list[asyncio.Task[Any]]') -> None:
    every = asyncio.gather(*passes, return_exceptions=True)
    finished, _ = await asyncio.wait({every}, timeout=STOP_ALERT_SECONDS)
    if not finished and purchases:
            await _tell_slow_stop(STOP_ALERT_SECONDS)
    await every
@contextlib.asynccontextmanager
async def stop_watch() -> AsyncIterator[Callable[[], float]]:
    global closing
    closing = True
    loop = asyncio.get_running_loop()
    began = loop.time()
    _told.clear()
    async def alert_later() -> None:
        for at in (STOP_ALERT_SECONDS, STOP_LATE_ALERT_SECONDS):
            await asyncio.sleep(max(0.0, at - (loop.time() - began)))
            if purchases:
                await _tell_slow_stop(max(at, loop.time() - began))
    timer = asyncio.ensure_future(alert_later())
    try:
        yield (lambda: max(1.0, STOP_DRAIN_SECONDS - (loop.time() - began)))
    finally:
        timer.cancel()
async def _tell_slow_stop(waited: float) -> None:
    names = {t.get_name().removeprefix('purchase ') for t in purchases}
    if names <= _told:
        return
    else:
        _told.update(names)
        orders = ', '.join(sorted(names))
        logger.error(f'[Fulfillment] Stop waits over {waited:.0f} s for the purchase of {orders}')
        try:
            from app.core.i18n import tr
            from app.services.telegram_notifier import TOPIC_IMPORTANT, TelegramNotifier
            text = tr('⏳ <b>Остановка панели ждёт закупку</b>\n\nЗаказы: {orders}\nПрошло больше {seconds} с. Если процесс остановят по таймауту (5 мин), закупка оборвётся: после перезапуска проверьте эти заказы у поставщика и в панели.', orders=html.escape(orders), seconds=int(waited))
            await asyncio.wait_for(TelegramNotifier.send_message(text, topic=TOPIC_IMPORTANT, kind='delivery_stop'), ALERT_SEND_SECONDS)
        except Exception:
            logger.exception('[Fulfillment] The owner was not told about a stop held by a purchase')