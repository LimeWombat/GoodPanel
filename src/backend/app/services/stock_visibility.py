# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/stock_visibility.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import html
import logging
from typing import Any, Dict, List, Optional
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.background import spawn
from app.core.i18n import tr
from app.db.session import async_session_factory
from app.models.inventory_item import InventoryItem
from app.models.marketplace_account import MarketplaceAccount
from app.models.product import Product
logger = logging.getLogger(__name__)
SWEEP_EVERY_SECONDS = 600
async def available_count(db: AsyncSession, product_id: int) -> int:
    res = await db.execute(select(func.count(InventoryItem.id)).where(InventoryItem.product_id == product_id, InventoryItem.status == 'available'))
    return int(res.scalar() or 0)
async def ever_stocked(db: AsyncSession, product_id: int) -> bool:
    res = await db.execute(select(InventoryItem.id).where(InventoryItem.product_id == product_id).limit(1))
    return res.first() is not None
async def _accounts(db: AsyncSession, marketplace: str, only_id: Optional[int]=None) -> List[MarketplaceAccount]:
    q = select(MarketplaceAccount).where(MarketplaceAccount.marketplace == marketplace, MarketplaceAccount.is_active == True)
    if only_id:
        q = q.where(MarketplaceAccount.id == only_id)
    return list((await db.execute(q)).scalars().all())
async def _set_funpay(db: AsyncSession, product: Product, on: bool) -> Optional[bool]:
    # irreducible cflow, using cdg fallback
    # ***<module>._set_funpay: Failure: Compilation Error
    if not product.funpay_lot_id:
        return
    else:
        from app.services.review_sync import funpay_connector
        accounts = await _accounts(db, 'funpay', product.funpay_account_id) or await _accounts(db, 'funpay')
        for acc in accounts:
                conn = await funpay_connector(acc)
                if await conn.toggle_offer_active(product.funpay_lot_id, on):
                    return True
            return False
                    except Exception as e:
                            logger.warning(f'[StockVisibility] FunPay lot {product.funpay_lot_id}: {e}')
                                pass
async def _set_ggsel(db: AsyncSession, product: Product, on: bool) -> Optional[bool]:
    # irreducible cflow, using cdg fallback
    # ***<module>._set_ggsel: Failure: Compilation Error
    if not product.ggsel_offer_id:
        return
    else:
        from app.services.review_sync import ggsel_client
        for acc in await _accounts(db, 'ggsel'):
                client = await ggsel_client(acc)
                res = await client.toggle_offers([product.ggsel_offer_id], on)
                if res and all((not reason for reason in res.values())):
                        return True
                        if res:
                            offer = await client.get_offer(product.ggsel_offer_id)
                            if offer and offer.get('status') == ('active' if on else 'paused'):
                                    return True
            return False
                            except Exception as e:
                                    logger.warning(f'[StockVisibility] GGSel offer {product.ggsel_offer_id}: {e}')
async def _set_plati(db: AsyncSession, product: Product, on: bool) -> Optional[bool]:
    # irreducible cflow, using cdg fallback
    # ***<module>._set_plati: Failure: Compilation Error
    if not product.digiseller_id:
        return
    else:
        from app.services.review_sync import plati_client
        for acc in await _accounts(db, 'digiseller'):
                if await plati_client(acc).set_products_status([int(product.digiseller_id)], on):
                    return True
            return False
                    except Exception as e:
                            logger.warning(f'[StockVisibility] Plati product {product.digiseller_id}: {e}')
AFTER_PLUGIN = '{\"after_plugin\": true}'
async def sync_product(db: AsyncSession, product_id: int) -> str:
    # ***<module>.sync_product: Failure: Different control flow
    product = await db.get(Product, product_id)
    if product is None or not product.auto_delivery or product.is_active is False:
        return ''
    else:
        plugin_title = ''
        if (product.delivery_source or 'stock') != 'stock':
            from app.plugins import catalog
            from app.services import plugin_dispatch
            pid = catalog.plugin_id_of(product) or ''
            known = catalog.get(pid)
            plugin_title = known.manifest.title if known else pid
            plugin_left = await plugin_dispatch.availability(db, product)
            if plugin_left is None:
                if not product.hidden_by_stock:
                    return ''
                else:
                    plugin_left = 1
            left = plugin_left
        else:
            if not await ever_stocked(db, product_id):
                if product.plugin_config != AFTER_PLUGIN:
                    return ''
                else:
                    if not product.hidden_by_stock:
                        product.plugin_config = None
                        await db.commit()
                        return ''
                    else:
                        left = 1
            else:
                if product.plugin_config == AFTER_PLUGIN:
                    product.plugin_config = None
                    await db.commit()
                left = await available_count(db, product_id)
        if left == 0 and (not product.hidden_by_stock):
            on, verb = (False, 'hidden')
        else:
            if left > 0 and product.hidden_by_stock:
                on, verb = (True, 'shown')
            else:
                return ''
        results = [await f(db, product, on) for f in [_set_funpay, _set_ggsel, _set_plati]]
        done = [r for r in results if r is not None]
        if not done:
            return ''
        else:
            if any(done):
                product.hidden_by_stock = not on
                if on and product.plugin_config == AFTER_PLUGIN:
                        product.plugin_config = None
                await db.commit()
                logger.info(f'[StockVisibility] «{product.name}»: lots {verb} ({left} in stock)')
            if not all(done):
                logger.warning(f'[StockVisibility] «{product.name}»: not every marketplace took the change, the sweep retries')
                if not any(done):
                    return ''
            if on is False and any(done):
                try:
                    from app.services.telegram_notifier import TelegramNotifier
                    if plugin_title:
                        known = catalog.get(catalog.plugin_id_of(product) or '')
                        reason = known.hold_reason(product.id) if known else ''
                        notice = tr('📦 Плагин «{plugin}» сейчас не может выдать «{value}» — лоты скрыты. Они вернутся сами, когда плагин снова сможет выдавать.', plugin=html.escape(plugin_title), value=html.escape(product.name))
                        if reason:
                            notice += '\n' + tr('Причина: {reason}', reason=html.escape(reason))
                    else:
                        notice = tr('📦 Склад «{value}» закончился — лоты скрыты. Пополните склад, и они вернутся сами.', value=html.escape(product.name))
                    await TelegramNotifier.send_message(notice)
                except Exception as e:
                    logger.debug(f'[StockVisibility] notice not sent: {e}')
                return verb
async def sync_after_change(product_id: int) -> None:
    # irreducible cflow, using cdg fallback
    # ***<module>.sync_after_change: Failure: Compilation Error
    async with async_session_factory() as db:
        await sync_product(db, product_id)
        except Exception as e:
                logger.warning(f'[StockVisibility] product #{product_id}: {e}')
async def sweep() -> Dict[str, Any]:
    # irreducible cflow, using cdg fallback
    # ***<module>.sweep: Failure: Compilation Error
    stats = {'hidden': 0, 'shown': 0}
    async with async_session_factory() as db:
        ids = (await db.execute(select(Product.id).where(Product.auto_delivery.is_(True), or_(Product.own_stock.is_(True), Product.hidden_by_stock.is_(True))))).scalars().all()
        for pid in ids:
            try:
                verb = await sync_product(db, pid)
            except Exception as e:
                logger.warning(f'[StockVisibility] product #{pid}: {e}')
                await db.rollback()
            else:
                if verb:
                    stats[verb] += 1
            return stats
                return stats
class StockVisibility:
    _task: Optional[Any] = None
    @classmethod
    async def _loop(cls) -> None:
        # irreducible cflow, using cdg fallback
        # ***<module>.StockVisibility._loop: Failure: Compilation Error
        import asyncio
        await asyncio.sleep(120)
            try:
                await sweep()
            except Exception as e:
                logger.warning(f'[StockVisibility] sweep: {e}')
                await asyncio.sleep(SWEEP_EVERY_SECONDS)
    @classmethod
    async def start(cls) -> None:
        if cls._task is None or cls._task.done():
            cls._task = spawn(cls._loop(), name='stock_visibility')
    @classmethod
    async def stop(cls) -> None:
        if cls._task is not None and (not cls._task.done()):
                cls._task.cancel()
        cls._task = None