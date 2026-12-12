# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/api/v1/plugins_smm.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import asyncio
from typing import Any, Dict, List, Sequence
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession
from app.connectors.smm_panel import SmmPanelRefused, SmmPanelUnknown
from app.core.i18n import tr
from app.core.search_text import Matcher
from app.db.session import get_db
from app.models.marketplace_account import MarketplaceAccount
from app.plugins import catalog, smm_lot_meta, smm_stats, smm_variant_visibility
from app.plugins.smm import SmmPlugin
from app.plugins.smm_panels import PANEL_SLOTS, Panel, panels_of
from app.plugins.smm_watch import panel_balance
router = APIRouter(prefix='/smm', tags=['plugins'])
MAX_SERVICES = 200
async def _panels(db: AsyncSession) -> tuple[SmmPlugin, Dict[str, Any], Dict[str, Panel]]:
    plugin = catalog.get('smm')
    if not isinstance(plugin, SmmPlugin) or not plugin.manifest.is_open():
        raise HTTPException(status_code=409, detail=tr('Плагин ещё в разработке'))
    else:
        if not catalog.licensed(plugin):
            raise HTTPException(status_code=409, detail=tr('Сначала купите плагин — кнопка «Купить» на его карточке'))
        else:
            state = await catalog.load(db, plugin)
            return (plugin, state.settings, panels_of(state.settings))
@router.get('/panels')
async def list_panels(db: AsyncSession=Depends(get_db)) -> Dict[str, Any]:
    plugin, settings, panels = await _panels(db)
    out = []
    for panel in panels.values():
        balance = await panel_balance(plugin, panel, settings)
        out.append({'id': panel.id, 'host': panel.url.split('//')[(-1)].split('/')[0], 'min_balance': panel.min_balance, 'balance': balance[0] if balance else None, 'currency': balance[1] if balance else None, 'ok': balance is not None, 'low': bool(balance and panel.min_balance > 0 and (balance[0] < panel.min_balance))})
    return {'panels': out}
def _filter_services(services: Sequence[Dict[str, Any]], q: str) -> List[Dict[str, Any]]:
    match = Matcher(q)
    raw_q = q.strip()
    found = [s for s in services if match(s['name'], s['category']) or raw_q == s['service']]
    found.sort(key=lambda s: s['service'] != raw_q)
    return found
@router.get('/services')
async def list_services(panel: str=Query('1'), q: str=Query(''), quantity: int=Query(1, ge=1), limit: int=Query(50, ge=1, le=MAX_SERVICES), db: AsyncSession=Depends(get_db)) -> Dict[str, Any]:
    # ***<module>.list_services: Failure: Different control flow
    from app.services.fx_rate_service import get_usd_rub_for_cost
    plugin, settings, panels = await _panels(db)
    chosen = panels.get(panel)
    if chosen is None:
        raise HTTPException(status_code=400, detail=tr('Панель {id} не настроена: заполните её адрес и ключ в настройках плагина', id=panel))
    else:
        client = plugin.client_of(settings, chosen)
        try:
            services = await client.services()
            balance = await panel_balance(plugin, chosen, settings)
        except (SmmPanelRefused, SmmPanelUnknown) as e:
            raise HTTPException(status_code=502, detail=tr('Панель не отдала список услуг: {error}', error=e)) from e
        currency = balance[1] if balance else 'USD'
        rate = await get_usd_rub_for_cost() if currency == 'USD' else 0.0
        found = await asyncio.to_thread(_filter_services, services, q)
        return {'panel': panel, 'currency': currency, 'total': len(found), 'rub_per_unit': rate or None if currency == 'RUB' else None, 'services': [{**s, 'cost_rub': round(s['rate'] * quantity / 1000.0 * rate, 2) if rate else None} for s in found[:limit]], 'slots': list(PANEL_SLOTS)}
@router.get('/stats')
async def stats(days: int=Query(30, ge=1, le=366), db: AsyncSession=Depends(get_db)) -> Dict[str, Any]:
    await _panels(db)
    return await smm_stats.stats(db, days)
@router.get('/lot-options')
async def lot_options(account_id: int=Query(..., ge=1), lot_id: str=Query(..., min_length=1), db: AsyncSession=Depends(get_db)) -> Dict[str, Any]:
    await _panels(db)
    account = await db.get(MarketplaceAccount, account_id)
    if account is None:
        raise HTTPException(status_code=404, detail=tr('Аккаунт не найден'))
    else:
        if account.marketplace not in ['ggsel', 'digiseller']:
            raise HTTPException(status_code=400, detail=tr('Опции лота поддерживаются только на GGSel и Plati'))
        else:
            try:
                options = await smm_variant_visibility.read_lot_options(db, account, lot_id.strip())
            except ValueError as e:
                raise HTTPException(status_code=400, detail=str(e)) from None
            except smm_variant_visibility.MarketplaceOptionsError as e:
                raise HTTPException(status_code=502, detail=str(e)) from None
            return {'account_id': account_id, 'lot_id': lot_id.strip(), 'marketplace': account.marketplace, 'options': options, **await smm_lot_meta.read_lot_meta(db, account, lot_id.strip())}