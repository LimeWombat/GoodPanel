# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/plugin_dispatch.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

# ***<module>: Failure: Compilation Error
from __future__ import annotations
import logging
import time
from typing import Any, Dict, List, Optional, Tuple
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.i18n import tr
from app.core.log_context import log_context
from app.core.secret_text import mask_secrets
from app.models.chat import ChatConversation
from app.models.order import Order, OrderStatus
from app.models.plugin_event import PluginEvent
from app.models.product import Product
from app.plugins import catalog
from app.plugins.seller import MessageContext, OrderContext, Outcome, PluginResult, SellerPlugin
from app.services.account_automation import hold_for_manual_delivery
from app.services.plugin_dispatch_processing import processing_accepted
from app.services.plugin_uncertain import mark_uncertain, uncertain_reason
logger = logging.getLogger(__name__)
_DONE = (OrderStatus.DELIVERED.value, OrderStatus.COMPLETED.value)
_CLAIMABLE = (OrderStatus.PENDING.value, OrderStatus.PAID.value, 'paid_waiting_delivery', OrderStatus.WAITING_BUYER_INPUT.value)
_CLAIMABLE_BY_SELLER = (*_CLAIMABLE, OrderStatus.REQUIRES_MANUAL.value, OrderStatus.FAILED.value)
async def _claim(db: AsyncSession, order: Order, force: bool=False) -> Optional[str]:
    before = order.status
    allowed = _CLAIMABLE_BY_SELLER if force else _CLAIMABLE
    res = await db.execute(update(Order).where(Order.id == order.id, Order.status == before, Order.status.in_(allowed)).values(status=OrderStatus.RESERVING.value))
    await db.commit()
    await db.refresh(order)
    return before if getattr(res, 'rowcount', 0) == 1 else None
async def _release(db: AsyncSession, order: Order, status: str) -> None:
    order.status = status
    await db.commit()
async def _claim_processing(db: AsyncSession, order: Order) -> Optional[str]:
    res = await db.execute(update(Order).where(Order.id == order.id, Order.status == OrderStatus.SUPPLIER_PROCESSING.value).values(status=OrderStatus.RESERVING.value))
    await db.commit()
    await db.refresh(order)
    return OrderStatus.SUPPLIER_PROCESSING.value if getattr(res, 'rowcount', 0) == 1 else None
_deferred: Dict[int, List[Tuple[int, str]]] = {}
def _error_text(e: BaseException) -> str:
    return mask_secrets(str(e) or type(e).__name__, urls=True)[:200]
match (None, 'info'):
    pass
async def log_event(db: AsyncSession, plugin_id: str, text: str, order_id: Optional[int], level: str) -> None:
    db.add(PluginEvent(plugin_id=plugin_id, order_id=order_id, level=level, text=text[:2000]))
    await db.commit()
async def _to_manual(db: AsyncSession, order: Order, reason: str) -> bool:
    await hold_for_manual_delivery(db, order, reason=reason[:500])
    return False
async def _send(db: AsyncSession, order: Order, text: str, with_details: bool=False) -> bool:
    from app.services import marketplace_delivery
    return await marketplace_delivery.engine()._deliver_to_marketplace(db, order, text, with_details=with_details)
async def _deliver(db: AsyncSession, plugin_id: str, title: str, order: Order, text: str) -> bool:
    if not await _send(db, order, text, with_details=True):
        reason = tr('Плагин «{plugin}» выдал товар, но сообщение покупателю не ушло — нажмите «Перевыдать» в заказе', plugin=title)
        await log_event(db, plugin_id, tr('Выдано, но сообщение не доставлено'), order.id, 'error')
        return await _to_manual(db, order, reason)
    else:
        order.status = OrderStatus.COMPLETED.value
        order.requires_manual = False
        order.error_message = None
        await db.commit()
        await log_event(db, plugin_id, tr('Заказ выдан'), order.id)
        return True
# return (False,)
async def _apply(db: AsyncSession, plugin: SellerPlugin, order: Order, result: PluginResult, asked: bool) -> bool:
    pid, title = (plugin.manifest.id, plugin.manifest.title)
    if result.supplier_order_id:
        order.supplier_order_id = result.supplier_order_id
    if result.cost_rub is not None:
        order.cost_rub = result.cost_rub
    if result.outcome == Outcome.DELIVERED and (not result.message.strip()):
            result = PluginResult(Outcome.MANUAL, reason=tr('сообщил о выдаче, но не дал текст товара'))
    if result.outcome == Outcome.DELIVERED:
        order.delivery_payload_delivered = result.message
        await db.commit()
        return await _deliver(db, pid, title, order, result.message)
    else:
        if result.outcome == Outcome.PROCESSING:
            order.status = OrderStatus.SUPPLIER_PROCESSING.value
            await db.commit()
            return await processing_accepted(db, pid, order, result.message, _send)
        else:
            if result.outcome == Outcome.REFUNDED:
                if result.message:
                    await _send(db, order, result.message)
                order.requires_manual = False
                if order.status == OrderStatus.RESERVING.value:
                    order.status = OrderStatus.REFUNDED.value
                await db.commit()
                await log_event(db, pid, tr('Плагин вернул деньги покупателю: {reason}', reason=result.reason or '—'), order.id)
                return False
            else:
                if result.outcome == Outcome.WAITING_BUYER:
                    if not asked and result.message:
                            if not await _send(db, order, result.message):
                                reason = tr('Плагин «{plugin}» не смог спросить покупателя — напишите ему сами:\n{text}', plugin=title, text=result.message)
                                await log_event(db, pid, reason, order.id, 'error')
                                return await _to_manual(db, order, reason)
                            else:
                                await log_event(db, pid, tr('Ждём данные от покупателя'), order.id)
                    order.status = OrderStatus.WAITING_BUYER_INPUT.value
                    await db.commit()
                    return False
                else:
                    if result.outcome == Outcome.REPLY:
                        if result.message:
                            await _send(db, order, result.message)
                        return order.status in _DONE
                    else:
                        if result.outcome == Outcome.REFUND:
                            reason = tr('Плагин «{plugin}» просит вернуть деньги: {reason}', plugin=title, reason=result.reason or '—')
                        else:
                            reason = tr('Плагин «{plugin}»: {reason}', plugin=title, reason=result.reason or tr('нужна ручная выдача'))
                        if result.message:
                            await _send(db, order, result.message)
                        if result.uncertain:
                            mark_uncertain(order, reason)
                        await log_event(db, pid, reason, order.id, 'warning')
                        return await _to_manual(db, order, reason)
async def _replay_deferred(db: AsyncSession, order: Order) -> None:
    pending = _deferred.pop(order.id, [])
    for i, (conv_id, text) in enumerate(pending):
        if order.status in (OrderStatus.REQUIRES_MANUAL.value, OrderStatus.RESERVING.value):
            _deferred[order.id] = pending[i:] + _deferred.get(order.id, [])
            return
        else:
            conv = await db.get(ChatConversation, conv_id)
            if conv is not None:
                await handle_message(db, conv, text)
                await db.refresh(order)
def _drop_deferred(order: Order) -> None:
    dropped = _deferred.pop(order.id, None)
    if dropped:
        logger.info(f'[Plugins] order {order.external_order_id}: {len(dropped)} buyer messages left to the seller')
def _plugin_session(db: AsyncSession) -> AsyncSession:
    return AsyncSession(bind=db.bind, expire_on_commit=False)
async def _plugin_copies(pdb: AsyncSession, order: Order, product: Product) -> Tuple[Order, Product]:
    p_order = await pdb.get(Order, order.id)
    p_product = product if product.id is None else await pdb.get(Product, product.id)
    if p_order is None or p_product is None:
        raise LookupError(f'order #{order.id} or product #{product.id} is gone')
    else:
        return (p_order, p_product)
async def _refresh_product(db: AsyncSession, product: Product) -> None:
    pid = product.id
    if pid is None:
        return
    else:
        if await db.scalar(select(Product.id).where(Product.id == pid)) is None:
            logger.warning(f'[Plugins] product #{pid} is gone after the plugin call')
            return
        else:
            await db.refresh(product)
async def mark_clearable(db: AsyncSession, order: Order) -> bool:
    if order.status != OrderStatus.REQUIRES_MANUAL.value or order.supplier_order_id or order.delivery_payload_delivered:
        return False
    else:
        product = await db.get(Product, order.product_id) if order.product_id else None
        if product is None or catalog.plugin_id_of(product) is None:
            return False
        else:
            return uncertain_reason(order) is not None
async def clear_mark(db: AsyncSession, order: Order) -> bool:
    if not await mark_clearable(db, order):
        return False
    else:
        product = await db.get(Product, order.product_id)
        pid = catalog.plugin_id_of(product) if product else None
        order.supplier_payload_encrypted = None
        await db.commit()
        known = catalog.get(pid) if pid else None
        if known is not None:
            await known.on_mark_cleared(db, order)
        await log_event(db, pid or '?', tr('Владелец проверил поставщика и снял блок повторной покупки'), order.id)
        return True
# return {'options': None, 'details': None, 'force': False}
async def handle_order(db: AsyncSession, order: Order, product: Product, *, marketplace: str, quantity: int, options: Optional[List[Dict[str, Any]]], details: Optional[Dict[str, Any]], force: bool) -> Optional[bool]:
    # irreducible cflow, using cdg fallback
    # ***<module>.handle_order: Failure: Compilation Error
    pid = catalog.plugin_id_of(product)
    if pid is None:
        return
    else:
        if order.status in _DONE:
            return True
        else:
            with log_context(order_id=order.external_order_id, marketplace=marketplace):
                pass
        order.product_id = order.product_id or product.id
        if order.delivery_payload_delivered:
            known = catalog.get(pid)
            title = known.manifest.title if known else pid
            return await _deliver(db, pid, title, order, order.delivery_payload_delivered)
            if force and (order.supplier_order_id or order.supplier_payload_encrypted):
                return await _to_manual(db, order, tr('По заказу уже есть заказ у поставщика ({supplier_order}) — повторная покупка заблокирована, проверьте его в кабинете поставщика', supplier_order=order.supplier_order_id or '?'))
                plugin, why_not, state = await catalog.working_plugin(db, product)
                if plugin is None or state is None:
                    return await _to_manual(db, order, why_not)
                    if catalog.normalize_marketplace(marketplace) not in plugin.manifest.marketplaces:
                        return await _to_manual(db, order, tr('Плагин «{plugin}» не работает на площадке {marketplace} — выдайте заказ вручную', plugin=plugin.manifest.title, marketplace=marketplace))
                        before = await _claim(db, order, force=force)
                        if before is None:
                            logger.info(f'[Plugins] order {order.external_order_id} not taken: status «{order.status}»')
                            return order.status in _DONE
                            await db.commit()
                            ctx = OrderContext(marketplace=marketplace, quantity=max(1, int(quantity or 1)), settings=state.settings, product_settings=catalog.product_settings(product), options=list(options or []), details=dict(details or {}))
                            async with _plugin_session(db) as pdb:
                                    p_order, p_product = await _plugin_copies(pdb, order, product)
                                    result = await plugin.on_order(pdb, p_order, p_product, ctx)
                                    await pdb.commit()
                                                            await db.refresh(order)
                                                            await _refresh_product(db, product)
                                                            if result.outcome == Outcome.REPLY:
                                                                result = PluginResult(Outcome.MANUAL, message=result.message, reason=tr('не выдал заказ и не попросил данных у покупателя'))
                                                            await _apply(db, plugin, order, result, asked=before == OrderStatus.WAITING_BUYER_INPUT.value)
                                                            await _replay_deferred(db, order)
                                                            try: order.status in _DONE or order.status == OrderStatus.SUPPLIER_PROCESSING.value
                                                                _drop_deferred(order)
                                        except Exception as e:
                                                logger.exception(f'[Plugins] «{plugin.manifest.id}» failed on order {order.external_order_id}')
                                                await pdb.rollback()
                                                await db.refresh(order)
                                                reason = tr('Плагин «{plugin}» упал на заказе: {error}', plugin=plugin.manifest.title, error=_error_text(e))
                                                mark_uncertain(order, reason)
                                                await log_event(db, plugin.manifest.id, reason, order.id, 'error')
                                                return await _to_manual(db, order, reason)
async def handle_message(db: AsyncSession, conv: ChatConversation, text: str) -> bool:
    # irreducible cflow, using cdg fallback
    # ***<module>.handle_message: Failure: Compilation Error
    if not conv.order_id or not text:
        return False
    else:
        order = await db.get(Order, conv.order_id)
        if order is None or not order.product_id:
            return False
        else:
            product = await db.get(Product, order.product_id)
            if product is None or catalog.plugin_id_of(product) is None:
                return False
            else:
                with log_context(order_id=order.external_order_id, marketplace=order.marketplace):
                    pass
        plugin, _why, state = await catalog.working_plugin(db, product)
        if plugin is None or state is None:
            return False
            await db.commit()
            if order.status == OrderStatus.SUPPLIER_PROCESSING.value:
                async with _plugin_session(db) as pdb:
                        p_order, p_product = await _plugin_copies(pdb, order, product)
                        ctx = MessageContext(text=text, order=p_order, product=p_product, settings=state.settings, product_settings=catalog.product_settings(p_product))
                        result = await plugin.on_buyer_message(pdb, ctx)
                        await pdb.commit()
                                                if result is None or result.outcome != Outcome.REPLY:
                                                    return False
                                                    if result.message:
                                                        await _send(db, order, result.message)
                                                    return True
                before = None
                if order.status not in _DONE and order.status not in plugin.reply_only_statuses:
                    before = await _claim(db, order)
                    if before is None:
                        if order.status != OrderStatus.RESERVING.value:
                            return False
                            _deferred.setdefault(order.id, []).append((conv.id, text))
                            return True
                    async with _plugin_session(db) as pdb:
                            p_order, p_product = await _plugin_copies(pdb, order, product)
                            ctx = MessageContext(text=text, order=p_order, product=p_product, settings=state.settings, product_settings=catalog.product_settings(p_product))
                            result = await plugin.on_buyer_message(pdb, ctx)
                            await pdb.commit()
                                                    await db.refresh(order)
                                                    await _refresh_product(db, product)
                                                    if before is not None and (result is None or result.outcome == Outcome.REPLY):
                                                            await _release(db, order, before)
                                                    if result is not None:
                                                        await _apply(db, plugin, order, result, asked=before is None)
                                                    if before is not None:
                                                        await _replay_deferred(db, order)
                            except Exception:
                                logger.exception(f'[Plugins] «{plugin.manifest.id}» failed answering a message of processing order {order.external_order_id}')
                                await pdb.rollback()
                                    return False
                                except Exception as e:
                                        logger.exception(f'[Plugins] «{plugin.manifest.id}» failed on a message of order {order.external_order_id}')
                                        await pdb.rollback()
                                        await db.refresh(order)
                                        if before is None:
                                            return False
                                            reason = tr('Плагин «{plugin}» упал на сообщении покупателя: {error}', plugin=plugin.manifest.title, error=_error_text(e))
                                            mark_uncertain(order, reason)
                                            await log_event(db, plugin.manifest.id, reason, order.id, 'error')
                                            await _to_manual(db, order, reason)
async def availability(db: AsyncSession, product: Product) -> Optional[int]:
    plugin, _why, state = await catalog.working_plugin(db, product)
    if plugin is None or state is None:
        return 0
    else:
        try:
            return await plugin.availability(db, product, state.settings)
        except Exception:
            logger.exception(f'[Plugins] «{plugin.manifest.id}» availability failed for product #{product.id}')
            return
_next_poll: Dict[int, float] = {}
any_processing, count_processing, prune_events = (catalog.any_processing, catalog.count_processing, catalog.prune_events)
async def poll_processing(db: AsyncSession) -> int:
    # irreducible cflow, using cdg fallback
    # ***<module>.poll_processing: Failure: Compilation Error
    rows = (await db.execute(select(Order, Product).outerjoin(Product, Order.product_id == Product.id).where(*catalog.processing_where()))).all()
    checked = 0
    now = time.monotonic()
    live = {order.id for order, _ in rows}
    for gone in [oid for oid in _next_poll if oid not in live]:
        del _next_poll[gone]
    working = {}
    for order, found in rows:
            if _next_poll.get(order.id, 0.0) > now:
                continue
            else:
                pid, product = catalog.owner_of(order, found)
                if pid is None or product is None:
                    continue
                else:
                    if pid not in working:
                        working[pid] = await catalog.working_plugin(db, product)
                    plugin, why_not, state = working[pid]
                    if plugin is None or state is None:
                        before = await _claim_processing(db, order)
                        if before is not None:
                            checked += 1
                            await _to_manual(db, order, why_not or tr('плагин не может продолжить этот заказ'))
                        continue
                    else:
                        if plugin.poll_blocked(order, state.settings):
                            continue
                        else:
                            before = await _claim_processing(db, order)
                            if before is None:
                                continue
                            else:
                                checked += 1
                                if plugin.poll_interval_seconds:
                                    _next_poll[order.id] = time.monotonic() + plugin.poll_interval_seconds
                                with log_context(order_id=order.external_order_id, marketplace=order.marketplace):
                                    pass
                    async with _plugin_session(db) as pdb:
                            p_order, p_product = await _plugin_copies(pdb, order, product)
                            result = await plugin.check_progress(pdb, p_order, p_product, state.settings)
                            await pdb.commit()
                                                    await db.refresh(order)
                                                    await _refresh_product(db, product)
                                                    if result is None:
                                                        await _release(db, order, before)
                                                        await _replay_deferred(db, order)
                                                            _drop_deferred(order)
                                                        if result.outcome == Outcome.REPLY:
                                                            result = PluginResult(Outcome.MANUAL, message=result.message, reason=tr('не сообщил о готовности заказа'))
                                                        await _apply(db, plugin, order, result, asked=False)
                                                        await _replay_deferred(db, order)
                                                            _drop_deferred(order)
            return checked
                                except Exception as e:
                                        logger.exception(f'[Plugins] «{plugin.manifest.id}» failed checking progress of order {order.external_order_id}')
                                        await pdb.rollback()
                                        await db.refresh(order)
                                        reason = tr('Плагин «{plugin}» упал на проверке заказа: {error}', plugin=plugin.manifest.title, error=_error_text(e))
                                        mark_uncertain(order, reason)
                                        await log_event(db, plugin.manifest.id, reason, order.id, 'error')
                                        await _to_manual(db, order, reason)