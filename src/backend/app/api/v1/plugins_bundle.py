# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/api/v1/plugins_bundle.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from __future__ import annotations
from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.background import spawn
from app.core.i18n import tr
from app.db.session import get_db
from app.models.product import Product
from app.plugins import catalog
from app.plugins.seller import SellerPlugin
from app.services import licence, licence_balance, plugin_inflight, stock_visibility
router = APIRouter(tags=['plugins'])
class BundleIn(BaseModel):
    plugins: List[str] = Field(default_factory=list, max_length=20)
    expect_kop: Optional[int] = None
class SwapIn(BaseModel):
    target: str = Field(min_length=1, max_length=64)
def _open_plugin(plugin_id: str) -> SellerPlugin:
    plugin = catalog.get(plugin_id)
    if plugin is None:
        raise HTTPException(status_code=404, detail=tr('Плагин не найден'))
    else:
        if not plugin.manifest.is_open():
            raise HTTPException(status_code=409, detail=tr('Плагин ещё в разработке'))
        else:
            return plugin
async def _sync_sources(db: AsyncSession, sources: List[str], *, wait: bool) -> None:
    if not sources:
        return
    else:
        ids = list((await db.execute(select(Product.id).where(Product.delivery_source.in_(sources)))).scalars().all())
        if not ids:
            return
        else:
            if wait:
                for pid in ids:
                    await stock_visibility.sync_after_change(pid)
                return
            else:
                async def _run() -> None:
                    for pid in ids:
                        await stock_visibility.sync_after_change(pid)
                spawn(_run(), name='plugin_bundle_sync')
def _raise_hub_error(e: Exception) -> None:
    if isinstance(e, licence_balance.HubConflict):
        raise HTTPException(status_code=409, detail=str(e)) from None
    else:
        if isinstance(e, licence_balance.HubDown):
            raise HTTPException(status_code=503, detail=str(e)) from None
        else:
            raise HTTPException(status_code=400, detail=str(e)) from None
@router.post('/bundle/quote')
async def quote_bundle(body: BundleIn) -> Dict[str, Any]:
    modules = [_open_plugin(pid).manifest.module for pid in body.plugins]
    try:
        return await licence_balance.quote_modules(modules)
    except licence.LicenceError as e:
        _raise_hub_error(e)
        raise
@router.post('/bundle/buy')
async def buy_bundle(body: BundleIn, db: AsyncSession=Depends(get_db)) -> Dict[str, Any]:
    plugins = [_open_plugin(pid) for pid in body.plugins]
    modules = [p.manifest.module for p in plugins]
    try:
        res = await licence_balance.buy_modules(modules, expect_kop=body.expect_kop)
    except licence.LicenceError as e:
        _raise_hub_error(e)
        raise
    if not res.get('ok'):
        return res
    else:
        enabled_sources = [p.manifest.source for p in plugins if (await catalog.load(db, p)).enabled]
        await _sync_sources(db, enabled_sources, wait=False)
        return res
@router.post('/{plugin_id}/swap')
async def swap_plugin(plugin_id: str, body: SwapIn, db: AsyncSession=Depends(get_db)) -> Dict[str, Any]:
    drop = _open_plugin(plugin_id)
    add = _open_plugin(body.target)
    busy = await plugin_inflight.inflight_reason(db, drop.manifest.id)
    if busy:
        raise HTTPException(status_code=409, detail=busy)
    else:
        try:
            res = await licence_balance.swap_module(drop.manifest.module, add.manifest.module)
        except licence.LicenceError as e:
            _raise_hub_error(e)
            raise
        sync_list = [drop.manifest.source]
        if (await catalog.load(db, add)).enabled:
            sync_list.append(add.manifest.source)
        await _sync_sources(db, sync_list, wait=True)
        return res