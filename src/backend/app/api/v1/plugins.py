# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/api/v1/plugins.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from app.api.v1 import plugins_ai, plugins_bundle, plugins_rbxcrate, plugins_smm
from app.api.v1.steam_rent import router as steam_rent_router
from app.core.background import spawn
from app.core.i18n import tr
from app.db.session import get_db
from app.models.plugin_event import PluginEvent
from app.models.product import Product
from app.plugins import balances, catalog
from app.plugins.buyer_wait import STATE_LEVEL
from app.plugins.messages import commands_off, custom_texts, messages_off
from app.plugins.seller import PLUGIN_PACK_MODULE, SellerPlugin
from app.services import licence, licence_balance, lot_delivery, lot_delivery_guard, stock_visibility
from app.services.lot_delivery import LotDeliveryError
router = APIRouter(prefix='/plugins', tags=['plugins'])
router.include_router(plugins_bundle.router)
router.include_router(plugins_ai.router)
router.include_router(steam_rent_router)
router.include_router(plugins_smm.router)
router.include_router(plugins_rbxcrate.router)
class PluginSettingsIn(BaseModel):
    values: Dict[str, Any] = Field(default_factory=dict)
    enabled: Optional[bool] = None
    messages: Optional[Dict[str, Any]] = None
    messages_off: Optional[List[str]] = None
    commands_off: Optional[List[str]] = None
    messages_send: Optional[Dict[str, bool]] = None
    commands_send: Optional[Dict[str, bool]] = None
class ProductSourceIn(BaseModel):
    source: str = 'stock'
    config: Dict[str, Any] = Field(default_factory=dict)
def _plugin(plugin_id: str) -> SellerPlugin:
    plugin = catalog.get(plugin_id)
    if plugin is None:
        raise HTTPException(status_code=404, detail=tr('Плагин не найден'))
    else:
        return plugin
def _missing_required(plugin: SellerPlugin, stored: Dict[str, Any], values: Dict[str, Any]) -> List[str]:
    secret = {f.key for f in plugin.manifest.settings if f.kind == 'secret'}
    merged = dict(stored)
    for key, value in values.items():
        if key in secret and value == '':
                continue
        merged[key] = value
    return [f.label for f in plugin.manifest.settings if f.required and str(merged.get(f.key) or '').strip() == '']
async def _card(db: AsyncSession, plugin: SellerPlugin, prices: Optional[Dict[str, int]]=None) -> Dict[str, Any]:
    # ***<module>._card: Failure: Different control flow
    manifest = plugin.manifest
    state = await catalog.load(db, plugin)
    secret = set(manifest.secret_keys)
    plain = {f.key for f in manifest.settings if f.kind != 'secret'}
    products = await db.execute(select(func.count(Product.id)).where(Product.delivery_source == manifest.source))
    return {**manifest.as_dict(), 'licensed': catalog.licensed(plugin), 'price_rub': (prices or {}).get(manifest.module), 'enabled': state.enabled, 'values': [k for k in state.plain.items() if k in plain], 'secrets_set': custom_texts(state.plain), 'messages_custom': messages_off(state.plain), 'commands_off': commands_off(state.plain, manifest.commands_switchable), 'products': int(products.scalar() or 0)}
async def _sync_lots(product_ids: List[int]) -> None:
    for pid in product_ids:
        await stock_visibility.sync_after_change(pid)
@router.get('')
async def list_plugins(db: AsyncSession=Depends(get_db)) -> Dict[str, Any]:
    prices = licence.plugin_prices()
    cards = [await _card(db, p, prices) for p in catalog.all_plugins()]
    bal = licence.status().get('balance') or {}
    return {'plugins': cards, 'pay_url': licence.links()['pay_url'], 'pack_price_rub': prices.get('plugin_pack'), 'bundle': licence_balance.plugin_bundle(), 'pack': licence_balance.plugin_pack(), 'balance_kop': bal.get('kop'), 'topup_url': str(bal.get('topup_url') or '')}
@router.post('/{plugin_id}/buy')
async def buy_plugin(plugin_id: str, db: AsyncSession=Depends(get_db)) -> Dict[str, Any]:
    plugin = None
    if plugin_id == 'pack':
        module = PLUGIN_PACK_MODULE
    else:
        plugin = _plugin(plugin_id)
        if not plugin.manifest.is_open():
            raise HTTPException(status_code=409, detail=tr('Плагин ещё в разработке'))
        else:
            module = plugin.manifest.module
    try:
        res = await licence_balance.buy_module(module)
    except licence_balance.HubDown as e:
        raise HTTPException(status_code=503, detail=str(e)) from None
    except licence.LicenceError as e:
        raise HTTPException(status_code=400, detail=str(e)) from None
    if not res.get('ok'):
        return res
    else:
        card = await _card(db, plugin, licence.plugin_prices()) if plugin is not None else None
        synced_sources = []
        if plugin is not None:
            if card is not None and card['enabled']:
                    synced_sources = [plugin.manifest.source]
        else:
            for p in catalog.all_plugins():
                if p.manifest.is_open():
                    if (await catalog.load(db, p)).enabled:
                        synced_sources.append(p.manifest.source)
        if synced_sources:
            ids = await db.execute(select(Product.id).where(Product.delivery_source.in_(synced_sources)))
            product_ids = list(ids.scalars().all())
            if product_ids:
                spawn(_sync_lots(product_ids), name=f'plugin_lots_{plugin_id}')
        return {**res, 'plugin': card}
@router.get('/balances')
async def plugin_balances(refresh: str='', db: AsyncSession=Depends(get_db)) -> Dict[str, Any]:
    return {'balances': await balances.collect(db, refresh=refresh)}
@router.put('/{plugin_id}')
async def save_plugin(plugin_id: str, body: PluginSettingsIn, db: AsyncSession=Depends(get_db)) -> Dict[str, Any]:
    plugin = _plugin(plugin_id)
    if not plugin.manifest.is_open():
        raise HTTPException(status_code=409, detail=tr('Плагин ещё в разработке'))
    else:
        if body.enabled and (not catalog.licensed(plugin)):
            raise HTTPException(status_code=409, detail=tr('Сначала купите плагин — кнопка «Купить» на его карточке'))
        else:
            problem = plugin.validate_settings(body.values)
            if problem:
                raise HTTPException(status_code=400, detail=problem)
            else:
                state = await catalog.load(db, plugin)
                was = state.enabled
                if body.enabled is True or (body.enabled is None and was):
                    missing = _missing_required(plugin, state.settings, body.values)
                    if missing:
                        raise HTTPException(status_code=409, detail=tr('Сначала заполните настройки: {fields}', fields=', '.join(missing)))
                try:
                    await catalog.save(db, plugin, body.values, body.enabled, body.messages, body.messages_off, body.commands_off, body.messages_send, body.commands_send)
                except ValueError as e:
                    raise HTTPException(status_code=400, detail=str(e)) from e
                if body.enabled is not None and body.enabled != was:
                        ids = await db.execute(select(Product.id).where(Product.delivery_source == plugin.manifest.source))
                        spawn(_sync_lots(list(ids.scalars().all())), name=f'plugin_lots_{plugin_id}')
                return await _card(db, plugin)
@router.post('/{plugin_id}/check')
async def check_plugin(plugin_id: str, db: AsyncSession=Depends(get_db)) -> Dict[str, Any]:
    plugin = _plugin(plugin_id)
    if not plugin.manifest.is_open():
        raise HTTPException(status_code=409, detail=tr('Плагин ещё в разработке'))
    else:
        if not catalog.licensed(plugin):
            raise HTTPException(status_code=409, detail=tr('Сначала купите плагин — кнопка «Купить» на его карточке'))
        else:
            state = await catalog.load(db, plugin)
            missing = [f.label for f in plugin.manifest.settings if f.required and state.settings.get(f.key) in [None, '']]
            if missing:
                return {'ok': False, 'error': tr('Не заполнено: {fields}', fields=', '.join(missing))}
            else:
                error = await plugin.check_settings(state.settings)
                return {'ok': not error, 'error': error}
@router.get('/{plugin_id}/events')
async def plugin_events(plugin_id: str, limit: int=100, db: AsyncSession=Depends(get_db)) -> List[Dict[str, Any]]:
    _plugin(plugin_id)
    res = await db.execute(select(PluginEvent).where(PluginEvent.plugin_id == plugin_id, PluginEvent.level != STATE_LEVEL).order_by(PluginEvent.id.desc()).limit(max(1, min(limit, 500))))
    return [{'id': e.id, 'order_id': e.order_id, 'level': e.level, 'text': e.text, 'created_at': e.created_at.isoformat() if e.created_at else None} for e in res.scalars().all()]
@router.put('/products/{product_id}')
async def set_product_source(product_id: int, body: ProductSourceIn, db: AsyncSession=Depends(get_db)) -> Dict[str, Any]:
    product = await db.get(Product, product_id)
    if product is None:
        raise HTTPException(status_code=404, detail=tr('Товар не найден'))
    else:
        try:
            await lot_delivery.apply_source(db, product, body.source, body.config)
        except LotDeliveryError as e:
            raise HTTPException(status_code=e.status, detail=e.detail) from None
        spawn(stock_visibility.sync_after_change(product.id), name=f'stock_visibility_{product.id}')
        pid = catalog.plugin_id_of(product)
        plain_config, secrets_set = lot_delivery_guard.public_product_config(pid, product)
        return {'product_id': product.id, 'delivery_source': product.delivery_source, 'plugin_config': plain_config, 'plugin_secrets_set': secrets_set}