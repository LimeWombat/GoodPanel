# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/order_sync_watcher_plugins.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from __future__ import annotations
global _poll_task
global _last_prune
global _starting
import asyncio
import json
import logging
import time
from typing import Any, Optional
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.background import spawn
from app.core.crypto import encrypt_secret
from app.core.i18n import tr
from app.db.session import async_session_factory
from app.models.order import Order, OrderStatus
from app.models.product import Product
from app.plugins import catalog
from app.services import plugin_dispatch
from app.services.telegram_notifier import TelegramNotifier
logger = logging.getLogger(__name__)
def restart_reason(plugin_id: Optional[str], delivered: bool) -> str:
    if plugin_id and delivered:
        return tr('Сервис перезапустился во время отправки товара плагина «{plugin}»: товар выдан, но мог не дойти до покупателя — нажмите «Перевыдать»', plugin=plugin_id)
    else:
        if plugin_id:
            return tr('Сервис перезапустился, пока плагин «{plugin}» выполнял заказ: покупка у поставщика могла пройти, проверь его кабинет', plugin=plugin_id)
        else:
            return tr('Сервис перезапустился во время выдачи: запрос в Nova мог уйти, проверь заказы и баланс в кабинете Nova')
_poll_task: Optional['asyncio.Task[Any]'] = None
_starting = False
_last_prune: Optional[float] = None
PRUNE_EVERY_SECONDS = 3600
async def stop_poll() -> None:
    global _poll_task
    task, _poll_task = (_poll_task, None)
    if task is not None and (not task.done()):
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
async def _prune_events() -> None:
    # irreducible cflow, using cdg fallback
    global _last_prune
    # ***<module>._prune_events: Failure: Compilation Error
    if _last_prune is not None and time.monotonic() - _last_prune < PRUNE_EVERY_SECONDS:
        return
    else:
        _last_prune = time.monotonic()
        async with async_session_factory() as db:
            await plugin_dispatch.prune_events(db)
            except Exception as e:
                    logger.warning(f'[OrderSyncWatcher] plugin journal not pruned: {e}', exc_info=True)
async def _run_poll() -> None:
    # irreducible cflow, using cdg fallback
    # ***<module>._run_poll: Failure: Compilation Error
    async with async_session_factory() as db:
        await plugin_dispatch.poll_processing(db)
        except Exception as e:
                logger.error(f'[OrderSyncWatcher] plugin order tracking error: {e}', exc_info=True)
async def poll_plugin_orders(results: dict) -> None:
    # irreducible cflow, using cdg fallback
    global _poll_task
    global _starting
    # ***<module>.poll_plugin_orders: Failure: Compilation Error
    if _starting or (_poll_task is not None and (not _poll_task.done())):
        results['plugins_processing'] = 0
        return
    else:
        _starting = True
        await _prune_events()
        async with async_session_factory() as db:
            waiting = await plugin_dispatch.count_processing(db)
        results['plugins_processing'] = waiting
        if waiting:
            _poll_task = spawn(_run_poll(), name='plugin_orders_poll')
            _starting = False
            except Exception as e:
                    logger.error(f'[OrderSyncWatcher] plugin order tracking error: {e}', exc_info=True)
                        return
async def try_plugin_delivery(db: AsyncSession, order: Order, product: Product, *, marketplace: str, quantity: int, **extra: Any) -> Optional[bool]:
    if order.product_id is None:
        order.product_id = product.id
    return await plugin_dispatch.handle_order(db, order, product, marketplace=marketplace, quantity=quantity, **extra)
async def recover_orphaned_reservations() -> int:
    # irreducible cflow, using cdg fallback
    # ***<module>.recover_orphaned_reservations: Failure: Compilation Error
    recovered = 0
        async with async_session_factory() as db:
            res = await db.execute(select(Order, Product.delivery_source).outerjoin(Product, Product.id == Order.product_id).where(Order.status == OrderStatus.RESERVING.value))
            for o, source in res.all():
                plugin_id = source.removeprefix('plugin:') if (source or '').startswith('plugin:') else None
                plugin_id = plugin_id or catalog.plugin_id_of_supplier(o.supplier_order_id)
                if plugin_id and o.supplier_order_id and (not o.delivery_payload_delivered):
                            o.status = OrderStatus.SUPPLIER_PROCESSING.value
                            continue
                if o.delivery_payload_delivered and plugin_id is None:
                        continue
                delivered = bool(o.delivery_payload_delivered)
                reason = restart_reason(plugin_id, delivered)
                if not (plugin_id and delivered) and (not getattr(o, 'supplier_payload_encrypted', None)):
                        o.supplier_payload_encrypted = encrypt_secret(json.dumps({'state': 'uncertain', 'error': reason}))
                o.requires_manual = True
                o.status = OrderStatus.REQUIRES_MANUAL.value
                o.error_message = reason
                recovered += 1
                try:
                    await TelegramNotifier.notify_manual_fulfillment_required(marketplace=o.marketplace, order_id=o.external_order_id or str(o.id), product_name=o.product_name or tr('Товар'), reason=tr('{reason}. Повторная покупка заблокирована.', reason=reason))
                except Exception:
                    logger.warning('[OrderSyncWatcher] Telegram about an orphaned reservation failed', exc_info=True)
                else:
                    pass
            await db.commit()
            if recovered:
                logger.warning(f'[OrderSyncWatcher] {recovered} orders left in RESERVING sent to manual delivery')
                    return recovered
                        return recovered
            except Exception as e:
                    logger.error(f'[OrderSyncWatcher] Error in recover_orphaned_reservations: {e}', exc_info=True)