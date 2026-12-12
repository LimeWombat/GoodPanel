# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/shop_workers.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

global _running
import logging
from typing import Any, Callable
from app.services.browser.worker_supervisor import WorkerSupervisor
logger = logging.getLogger(__name__)
_running = False
async def _safe_stop(label: str, coro: Any) -> None:
    # irreducible cflow, using cdg fallback
    try:
        await coro
    except Exception as e:
        logger.error(f'[Shop] {label} stop failed: {e}', exc_info=True)
def running() -> bool:
    return _running
async def start() -> None:
    global _running
    if _running:
        return
    else:
        try:
            await _start_all()
            _running = True
            logger.info('[Shop] background work started')
        except Exception:
            _running = False
            await _safe_stop('workers started before the failure', _stop_started_workers())
            raise
async def _start_all() -> None:
    from app.services import purchase_guard
    purchase_guard.reopen()
    await WorkerSupervisor.start()
    from app.constants import ORDER_SYNC_DEFAULT_INTERVAL_SECONDS
    from app.services.order_sync_watcher import OrderSyncWatcher
    await OrderSyncWatcher.start(interval_seconds=ORDER_SYNC_DEFAULT_INTERVAL_SECONDS)
    from app.services.telegram_bot_service import TelegramBotService
    await TelegramBotService.start()
    from app.services.chat_sync_watcher import ChatSyncWatcher
    await ChatSyncWatcher.start(interval_seconds=20)
    from app.services.lot_raise_scheduler import LotRaiseScheduler
    await LotRaiseScheduler.start()
    from app.services.ads_stats_collector import AdsStatsCollector
    await AdsStatsCollector.start()
    from app.services.ggsel_session_keeper import GGselSessionKeeper
    await GGselSessionKeeper.start()
    from app.services.plati_session_keeper import PlatiSessionKeeper
    await PlatiSessionKeeper.start()
    from app.services.market_tracker import MarketTracker
    await MarketTracker.start()
    from app.services.steam_new_releases import SteamNewReleasesTracker
    await SteamNewReleasesTracker.start()
    from app.services.review_sync import ReviewSync
    await ReviewSync.start()
    from app.services.finance_sync import FinanceSync
    await FinanceSync.start()
    from app.services.funpay_auto_confirm import FunPayAutoConfirm
    await FunPayAutoConfirm.start()
    from app.services.stock_visibility import StockVisibility
    await StockVisibility.start()
    from app.services.steam_rent_timer import SteamRentTimer
    await SteamRentTimer.start()
    from app.services.kosell_rent_timer import KosellRentTimer
    await KosellRentTimer.start()
    from app.services.ads_reminder import AdsReminder
    await AdsReminder.start()
    from app.services.supplier_modules import available as suppliers_on
    if suppliers_on():
        from app.services.ggsel_price_guard import GGselPriceGuard
        await GGselPriceGuard.start()
    from app.services.lot_mirror import MirrorWorker
    await MirrorWorker.start()
    from app.services.ggsel_status_reconcile import GGselStatusReconcile
    await GGselStatusReconcile.start()
    from app.services.supplier_modules import start_supplier_workers
    await start_supplier_workers()
async def _stop_started_workers() -> None:
    # irreducible cflow, using cdg fallback
    # ***<module>._stop_started_workers: Failure: Compilation Error
    from app.services import purchase_guard
        async with purchase_guard.stop_watch() as drain_left:
            pass
        try:
                await _stop_all(drain_left)
        finally:
            purchase_guard.reopen()
async def stop() -> None:
    global _running
    if not _running:
        return
    else:
        _running = False
        from app.services import purchase_guard
        async with purchase_guard.stop_watch() as drain_left:
            await _stop_all(drain_left)
async def _stop_all(drain_left: 'Callable[[], float]') -> None:
    from app.services import marketplace_delivery
    from app.services.chat_sync_watcher import ChatSyncWatcher
    from app.services.lot_raise_scheduler import LotRaiseScheduler
    from app.services.order_sync_watcher import OrderSyncWatcher
    from app.services.telegram_bot_service import TelegramBotService
    await _safe_stop('LotRaiseScheduler', LotRaiseScheduler.stop())
    from app.services.ads_stats_collector import AdsStatsCollector
    await _safe_stop('AdsStatsCollector', AdsStatsCollector.stop())
    from app.services.ggsel_session_keeper import GGselSessionKeeper
    await _safe_stop('GGselSessionKeeper', GGselSessionKeeper.stop())
    from app.services.plati_session_keeper import PlatiSessionKeeper
    await _safe_stop('PlatiSessionKeeper', PlatiSessionKeeper.stop())
    from app.services.market_tracker import MarketTracker
    await _safe_stop('MarketTracker', MarketTracker.stop())
    from app.services.steam_new_releases import SteamNewReleasesTracker
    await _safe_stop('SteamNewReleasesTracker', SteamNewReleasesTracker.stop())
    from app.services.supplier_modules import available as suppliers_available
    if suppliers_available():
        from app.services.catalog_demand_service import CatalogDemandCollector
        await _safe_stop('CatalogDemandCollector', CatalogDemandCollector.stop())
    from app.services.review_sync import ReviewSync
    await _safe_stop('ReviewSync', ReviewSync.stop())
    from app.services.lot_mirror import MirrorWorker
    await _safe_stop('MirrorWorker', MirrorWorker.stop())
    from app.services.ggsel_status_reconcile import GGselStatusReconcile
    await _safe_stop('GGselStatusReconcile', GGselStatusReconcile.stop())
    from app.services.finance_sync import FinanceSync
    from app.services.stock_visibility import StockVisibility
    await _safe_stop('FinanceSync', FinanceSync.stop())
    await _safe_stop('StockVisibility', StockVisibility.stop())
    from app.services.steam_rent_timer import SteamRentTimer
    await _safe_stop('SteamRentTimer', SteamRentTimer.stop())
    from app.services.kosell_rent_timer import KosellRentTimer
    await _safe_stop('KosellRentTimer', KosellRentTimer.stop())
    from app.services.ads_reminder import AdsReminder
    await _safe_stop('AdsReminder', AdsReminder.stop())
    if suppliers_available():
        from app.services.ggsel_price_guard import GGselPriceGuard
        await _safe_stop('GGselPriceGuard', GGselPriceGuard.stop())
    from app.services.funpay_auto_confirm import FunPayAutoConfirm
    await _safe_stop('FunPayAutoConfirm', FunPayAutoConfirm.stop())
    if suppliers_available():
        from app.services.funpay_repricer import FunPayRepricer
        from app.services.ggsel_repricer import GGselRepricer
        from app.services.ggsel_variant_sync import GGselVariantSync
        from app.services.nova_reconciliation import NovaReconciliation
        from app.services.plati_keeper import PlatiKeeper
        from app.services.supplier_catalog_sync import SupplierCatalogSync
        await _safe_stop('GGselRepricer', GGselRepricer.stop())
        await _safe_stop('GGselVariantSync', GGselVariantSync.stop())
        await _safe_stop('FunPayRepricer', FunPayRepricer.stop())
        await _safe_stop('PlatiKeeper', PlatiKeeper.stop())
        await _safe_stop('NovaReconciliation', NovaReconciliation.stop())
        await _safe_stop('SupplierCatalogSync', SupplierCatalogSync.stop())
    await _safe_stop('ChatSyncWatcher', ChatSyncWatcher.stop())
    await _safe_stop('TelegramBotService', TelegramBotService.stop())
    await _safe_stop('OrderSyncWatcher', OrderSyncWatcher.stop())
    await _safe_stop('MarketplaceDelivery.drain', marketplace_delivery.engine().drain(timeout=drain_left()))
    if suppliers_available():
        from app.services.nova_watchdog_service import NovaWatchdogService
        await _safe_stop('NovaWatchdogService', NovaWatchdogService.stop_watchdog())
    await _safe_stop('WorkerSupervisor', WorkerSupervisor.stop())
    logger.info('[Shop] background work stopped')