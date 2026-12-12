# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/supplier_modules.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import logging
from typing import Any, Dict, Optional
from app.core.config import settings
from app.core.env_file import persist_env_var
from app.core.i18n import tr
from app.services import licence
logger = logging.getLogger(__name__)
NOVA = 'nova'
DESSLYHUB = 'desslyhub'
SUPPLIER_IDS = (NOVA, DESSLYHUB)
def available() -> bool:
    return bool(settings.SUPPLIERS_AVAILABLE)
def require_available() -> None:
    if not available():
        from fastapi import HTTPException
        raise HTTPException(status_code=404, detail='Not Found')
def nova_on() -> bool:
    return available() and bool((settings.NOVA_GIFTS_API_KEY or '').strip()) and licence.allows('nova')
def is_owner_panel() -> bool:
    return not settings.LICENCE_REQUIRED
def dessly_on() -> bool:
    return available() and bool((settings.DESSLYHUB_TOKEN or '').strip() and (settings.DESSLYHUB_SECRET or '').strip()) and licence.allows('dessly')
def any_supplier_on() -> bool:
    return nova_on() or dessly_on()
def _mask(value: str) -> str:
    value = (value or '').strip()
    if not value:
        return ''
    else:
        return '••••' + value[(-4):] if len(value) > 8 else '••••'
def status() -> Dict[str, Any]:
    return {NOVA: {'configured': nova_on(), 'masked_key': _mask(settings.NOVA_GIFTS_API_KEY), 'licensed': licence.allows('nova')}, DESSLYHUB: {'configured': dessly_on(), 'licensed': licence.allows('dessly'), 'masked_key': _mask(settings.DESSLYHUB_TOKEN), 'has_secret': bool((settings.DESSLYHUB_SECRET or '').strip())}, 'any': any_supplier_on(), 'available': available()}
async def check_balance(supplier: str, key: Optional[str]=None, secret: Optional[str]=None) -> Dict[str, Any]:
    if supplier == NOVA:
        from app.connectors.nova_gifts_client import NovaGiftsClient
        api_key = (key if key is not None else settings.NOVA_GIFTS_API_KEY or '').strip()
        if not api_key:
            return {'ok': False, 'error': tr('Ключ API не указан')}
        else:
            res = await NovaGiftsClient(api_key=api_key, timeout=15.0).get_balance()
    else:
        if supplier == DESSLYHUB:
            from app.connectors.desslyhub_client import DesslyHubClient
            token = (key if key is not None else settings.DESSLYHUB_TOKEN or '').strip()
            sec = (secret if secret is not None else settings.DESSLYHUB_SECRET or '').strip()
            if not token or not sec:
                return {'ok': False, 'error': tr('Нужны и токен, и секрет')}
            else:
                res = await DesslyHubClient(api_key=token, secret=sec, timeout=15.0).get_balance()
        else:
            return {'ok': False, 'error': tr('Неизвестный поставщик {supplier}', supplier=supplier)}
    if not res.get('ok'):
        return {'ok': False, 'error': _plain_error(str(res.get('error') or ''))}
    else:
        return {'ok': True, 'balance': float(res.get('balance') or 0.0), 'currency': res.get('currency') or 'USD'}
def _plain_error(error: str) -> str:
    if '401' in error or '403' in error or 'Unauthorized' in error:
        return tr('Поставщик не принял ключ: проверьте, что он скопирован целиком')
    else:
        if not error:
            return tr('Поставщик не ответил')
        else:
            return tr('Поставщик не ответил: {item}', item=error[:200])
def save_keys(supplier: str, key: str, secret: str='') -> None:
    key, secret = ((key or '').strip(), (secret or '').strip())
    if supplier == NOVA:
        settings.NOVA_GIFTS_API_KEY = key
        persist_env_var('NOVA_GIFTS_API_KEY', key)
    else:
        if supplier == DESSLYHUB:
            settings.DESSLYHUB_TOKEN = key
            settings.DESSLYHUB_SECRET = secret if key else ''
            persist_env_var('DESSLYHUB_TOKEN', key)
            persist_env_var('DESSLYHUB_SECRET', settings.DESSLYHUB_SECRET)
        else:
            raise ValueError(f'unknown supplier {supplier}')
async def start_supplier_workers() -> None:
    if not settings.BACKGROUND_WORKERS_ENABLED or not available():
        return None
    else:
        if nova_on():
            from app.constants import WATCHDOG_DEFAULT_INTERVAL_SECONDS
            from app.services.catalog_demand_service import CatalogDemandCollector
            from app.services.nova_reconciliation import NovaReconciliation
            from app.services.nova_watchdog_service import NovaWatchdogService
            await NovaWatchdogService.start_watchdog(interval_seconds=WATCHDOG_DEFAULT_INTERVAL_SECONDS)
            await CatalogDemandCollector.start()
            await NovaReconciliation.start()
            from app.services.supplier_catalog_sync import SupplierCatalogSync
            await SupplierCatalogSync.start()
        if any_supplier_on():
            from app.services.funpay_repricer import FunPayRepricer
            from app.services.ggsel_repricer import GGselRepricer
            from app.services.ggsel_variant_sync import GGselVariantSync
            from app.services.plati_keeper import PlatiKeeper
            await GGselRepricer.start()
            await GGselVariantSync.start()
            await FunPayRepricer.start()
            await PlatiKeeper.start()
        if not nova_on() and (not any_supplier_on()):
                logger.info('[Suppliers] no supplier connected: supplier workers stay off')
async def stop_nova_workers() -> None:
    if not available():
        return
    else:
        from app.services.catalog_demand_service import CatalogDemandCollector
        from app.services.nova_reconciliation import NovaReconciliation
        from app.services.nova_watchdog_service import NovaWatchdogService
        await NovaWatchdogService.stop_watchdog()
        await CatalogDemandCollector.stop()
        await NovaReconciliation.stop()
        from app.services.supplier_catalog_sync import SupplierCatalogSync
        await SupplierCatalogSync.stop()
        if not any_supplier_on():
            from app.services.funpay_repricer import FunPayRepricer
            from app.services.ggsel_repricer import GGselRepricer
            from app.services.ggsel_variant_sync import GGselVariantSync
            from app.services.plati_keeper import PlatiKeeper
            for worker in [GGselRepricer, GGselVariantSync, FunPayRepricer, PlatiKeeper]:
                await worker.stop()