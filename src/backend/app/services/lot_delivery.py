# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/lot_delivery.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import json
from typing import Any, Dict, List, Optional
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.background import spawn
from app.core.crypto import decrypt_secret
from app.core.i18n import effective_lang, tr
from app.models.inventory_item import InventoryItem, ItemStatus
from app.models.marketplace_account import MarketplaceAccount
from app.models.product import Product
from app.plugins import catalog
from app.plugins.seller import SellerPlugin
from app.services import lot_delivery_guard, stock_visibility
from app.services.inventory_service import InventoryService
from app.services.lot_delivery_guard import open_orders
from app.services.stock_links import STOCK_MARKETPLACES, StockLinkError, link_lot, lot_column, unlink_lot
ITEMS_SHOWN = 20
class LotDeliveryError(Exception):
    def __init__(self, status: int, detail: str) -> None:
        super().__init__(detail)
        self.status = status
        self.detail = detail
def _plugin(plugin_id: Optional[str]) -> SellerPlugin:
    plugin = catalog.get(plugin_id or '')
    if plugin is None:
        raise LotDeliveryError(404, tr('Плагин не найден'))
    else:
        return plugin
async def _all_open_orders(db: AsyncSession, product: Optional[Product], account_id: Optional[int], lot_ids: List[str]) -> int:
    return await open_orders(db, product.id if product else None, account_id, lot_ids) + await lot_delivery_guard.open_unmatched_orders(db, product, account_id, lot_ids)
def _open_orders_error(count: int) -> LotDeliveryError:
    return LotDeliveryError(409, tr('У лота есть заказы, которые ещё не выданы ({count}): дождитесь выдачи или закройте их в «Заказах», потом меняйте выдачу', count=count))
async def _commit_unless_order_arrived(db: AsyncSession, product: Optional[Product], account_id: Optional[int], lot_ids: List[str]) -> None:
    await db.flush()
    count = await _all_open_orders(db, product, account_id, lot_ids)
    if count:
        await db.rollback()
        raise _open_orders_error(count)
    else:
        await db.commit()
def missing_required(plugin: SellerPlugin, config: Dict[str, Any]) -> List[str]:
    # irreducible cflow, using cdg fallback
    # ***<module>.missing_required: Failure: Different control flow
    en = effective_lang() == 'en'
    out = []
    for f in plugin.manifest.product_settings:
        if not f.required or f.kind == 'bool':
            continue
        value = config.get(f.key)
        if value is not None:
            if isinstance(value, str) and (not value.strip()):
                    out.append(f.label_en if en and f.label_en else f.label)
    return out
def check_plugin_for(plugin: SellerPlugin, marketplaces: List[str], config: Dict[str, Any]) -> None:
    if not plugin.manifest.is_open():
        raise LotDeliveryError(409, tr('Плагин ещё в разработке'))
    else:
        foreign = [m for m in marketplaces if m not in plugin.manifest.marketplaces]
        if foreign:
            raise LotDeliveryError(409, tr('Плагин «{plugin}» не работает на площадке {marketplace}: уберите оттуда лот этого товара', plugin=plugin.manifest.title, marketplace=', '.join(foreign)))
        else:
            missing = missing_required(plugin, config)
            if missing:
                raise LotDeliveryError(400, tr('Заполните обязательные поля товара: {fields}. Без них плагин не сможет выдать заказ', fields=', '.join(missing)))
            else:
                problem = plugin.validate_product_config(config)
                if problem:
                    raise LotDeliveryError(400, problem)
async def _restore_smm_hidden_variants(db: AsyncSession, product: Product, marketplace: Optional[str]=None, incoming: Optional[Dict[str, Any]]=None) -> None:
    from app.plugins.smm_variant_visibility import restore_smm_hidden_variants
    if not await restore_smm_hidden_variants(db, product, marketplace=marketplace, incoming=incoming):
        raise LotDeliveryError(409, tr('Площадка не вернула скрытые варианты лота — попробуйте ещё раз чуть позже'))
async def apply_source(db: AsyncSession, product: Product, source: str, config: Dict[str, Any], commit: bool=True, check_open: bool=True) -> None:
    was_plugin = catalog.plugin_id_of(product) is not None
    changing = False
    if source in ['', 'stock']:
        changing = was_plugin
        if was_plugin and check_open:
            count = await _all_open_orders(db, product, None, [])
            if count:
                raise _open_orders_error(count)
        await _restore_smm_hidden_variants(db, product)
        product.own_stock = True
        product.delivery_source = 'stock'
        product.plugin_config = stock_visibility.AFTER_PLUGIN if was_plugin and product.hidden_by_stock else None
    else:
        plugin = _plugin(source)
        existing = catalog.product_settings(product) if catalog.plugin_id_of(product) == plugin.manifest.id else {}
        merged = lot_delivery_guard.merge_product_config(plugin, existing, config)
        check_plugin_for(plugin, catalog.product_marketplaces(product), merged)
        changing = (product.delivery_source or 'stock') != plugin.manifest.source
        if changing and check_open:
            count = await _all_open_orders(db, product, None, [])
            if count:
                raise _open_orders_error(count)
        if changing:
            await _restore_smm_hidden_variants(db, product)
        else:
            if plugin.manifest.id == 'smm' and existing:
                    await _restore_smm_hidden_variants(db, product, incoming=config)
                    merged = lot_delivery_guard.merge_product_config(plugin, catalog.product_settings(product), config)
        product.own_stock = True
        product.delivery_source = plugin.manifest.source
        product.plugin_config = json.dumps(merged, ensure_ascii=False)
    if not commit:
        await db.flush()
    else:
        if changing:
            await _commit_unless_order_arrived(db, product, None, [])
        else:
            await db.commit()
async def _supplier_lot(db: AsyncSession, account_id: int, marketplace: str, lot_id: str) -> bool:
    return await lot_delivery_guard.is_supplier_lot(db, account_id, marketplace, lot_id)
def _lot_ids(product: Product) -> List[str]:
    return [i for i in [product.funpay_lot_id, product.ggsel_offer_id, product.digiseller_id] if i]
async def _account(db: AsyncSession, account_id: int) -> MarketplaceAccount:
    account = await db.get(MarketplaceAccount, account_id)
    if account is None:
        raise LotDeliveryError(404, tr('Аккаунт не найден'))
    else:
        if account.marketplace not in STOCK_MARKETPLACES:
            raise LotDeliveryError(409, tr('Склад не поддерживается для {marketplace}', marketplace=account.marketplace))
        else:
            return account
async def _lot_product(db: AsyncSession, marketplace: str, lot_id: str) -> Optional[Product]:
    rows = await db.execute(select(Product).where(lot_column(marketplace) == lot_id, Product.own_stock.is_(True)))
    return rows.scalars().first()
def _mask(data: str) -> str:
    if len(data) > 8:
        return f'{data[:4]}****{data[(-4):]}'
    else:
        return data
async def _items(db: AsyncSession, product_id: int) -> List[Dict[str, Any]]:
    rows = await db.execute(select(InventoryItem).where(InventoryItem.product_id == product_id, InventoryItem.status == ItemStatus.AVAILABLE.value).order_by(InventoryItem.id.desc()).limit(ITEMS_SHOWN))
    return [{'id': i.id, 'preview': _mask(decrypt_secret(i.data_encrypted) or '')} for i in rows.scalars().all()]
async def _plugins_for(db: AsyncSession, marketplace: str) -> List[Dict[str, Any]]:
    out = []
    for plugin in catalog.all_plugins():
        m = plugin.manifest
        if not m.is_open() or catalog.normalize_marketplace(marketplace) not in m.marketplaces:
            continue
        else:
            state = await catalog.load(db, plugin)
            out.append({'id': m.id, 'title': m.title, 'title_en': m.title_en, 'licensed': catalog.licensed(plugin), 'enabled': state.enabled, 'product_settings': [f.as_dict() for f in m.product_settings]})
    return out
async def get_state(db: AsyncSession, account_id: int, lot_id: str) -> Dict[str, Any]:
    account = await _account(db, account_id)
    lot_id = str(lot_id).strip()
    state = {'account_id': account_id, 'lot_id': lot_id, 'marketplace': account.marketplace, 'mode': 'manual', 'product_id': None, 'name': None, 'available': 0, 'hidden': False, 'items': [], 'plugin_id': None, 'plugin_config': {}, 'plugin_secrets_set': [], 'plugins': await _plugins_for(db, account.marketplace), 'open_orders': 0, 'can_switch': True, 'blocked_reason': ''}
    if await _supplier_lot(db, account_id, account.marketplace, lot_id):
        state.update(mode='supplier', can_switch=False, blocked_reason=tr('Этот лот создан панелью и выдаётся через поставщика, склад к нему не нужен'))
        return state
    else:
        product = await _lot_product(db, account.marketplace, lot_id)
        count = await _all_open_orders(db, product, account_id, [lot_id])
        state['open_orders'] = count
        if count:
            state.update(can_switch=False, blocked_reason=_open_orders_error(count).detail)
        if product is not None:
            plugin_id = catalog.plugin_id_of(product)
            plain_config, secrets_set = lot_delivery_guard.public_product_config(plugin_id, product)
            state.update(mode='plugin' if plugin_id else 'stock', product_id=product.id, name=product.name, hidden=bool(product.hidden_by_stock), available=await InventoryService.get_available_count(db, product.id), items=await _items(db, product.id), plugin_id=plugin_id, plugin_config=plain_config, plugin_secrets_set=secrets_set)
        return state
async def _bring_back(db: AsyncSession, product: Product, marketplace: str) -> None:
    if not product.hidden_by_stock:
        return
    else:
        setter = {'funpay': stock_visibility._set_funpay, 'ggsel': stock_visibility._set_ggsel, 'digiseller': stock_visibility._set_plati}[marketplace]
        done = await setter(db, product, True)
        if done is False:
            raise LotDeliveryError(409, tr('Площадка не вернула лот в продажу — он скрыт из-за пустого склада. Попробуйте ещё раз чуть позже'))
async def switch(db: AsyncSession, account_id: int, lot_id: str, mode: str, plugin_id: Optional[str]=None, config: Optional[Dict[str, Any]]=None, name: Optional[str]=None) -> Dict[str, Any]:
    account = await _account(db, account_id)
    lot_id = str(lot_id).strip()
    if not lot_id:
        raise LotDeliveryError(400, tr('Не указан лот'))
    else:
        if await _supplier_lot(db, account_id, account.marketplace, lot_id):
            raise LotDeliveryError(409, tr('Этот лот создан панелью и выдаётся через поставщика, склад к нему не нужен'))
        else:
            config = config or {}
            marketplace = account.marketplace
            product = await _lot_product(db, marketplace, lot_id)
            current = 'manual' if product is None else 'plugin' if catalog.plugin_id_of(product) else 'stock'
            plugin = None
            same_plugin = False
            if mode == 'plugin':
                plugin = _plugin(plugin_id)
                same_plugin = product is not None and catalog.plugin_id_of(product) == plugin.manifest.id
                existing_cfg = catalog.product_settings(product) if same_plugin and product is not None else {}
                merged_cfg = lot_delivery_guard.merge_product_config(plugin, existing_cfg, config)
                check_plugin_for(plugin, [catalog.normalize_marketplace(marketplace)], merged_cfg)
            if mode != current or (mode == 'plugin' and (not same_plugin)):
                count = await _all_open_orders(db, product, account_id, [lot_id])
                if count:
                    raise _open_orders_error(count)
            changing = mode != current or (mode == 'plugin' and (not same_plugin))
            try:
                if mode == 'manual':
                    if product is not None:
                        await _restore_smm_hidden_variants(db, product, marketplace=marketplace)
                        await _bring_back(db, product, marketplace)
                        await unlink_lot(db, account_id, lot_id, commit=False)
                        if not _lot_ids(product):
                            product.hidden_by_stock = False
                            if product.plugin_config == stock_visibility.AFTER_PLUGIN:
                                product.plugin_config = None
                else:
                    if mode == 'stock':
                        if product is None:
                            product = await link_lot(db, account_id, lot_id, name=name, commit=False)
                        else:
                            if current == 'plugin':
                                await apply_source(db, product, 'stock', {}, commit=False, check_open=False)
                    else:
                        assert plugin is not None
                        if product is None:
                            product = await link_lot(db, account_id, lot_id, name=name, commit=False)
                        await apply_source(db, product, plugin.manifest.id, config, commit=False, check_open=False)
                if changing:
                    await _commit_unless_order_arrived(db, product, account_id, [lot_id])
                else:
                    await db.commit()
            except StockLinkError as e:
                await db.rollback()
                raise LotDeliveryError(409, str(e)) from None
            except LotDeliveryError:
                await db.rollback()
                raise
            if product is not None and mode != 'manual':
                    spawn(stock_visibility.sync_after_change(product.id), name=f'stock_visibility_{product.id}')
            return await get_state(db, account_id, lot_id)
async def delete_item(db: AsyncSession, account_id: int, lot_id: str, item_id: int) -> Dict[str, Any]:
    account = await _account(db, account_id)
    lot_id = str(lot_id).strip()
    product = await _lot_product(db, account.marketplace, lot_id)
    item = await db.get(InventoryItem, item_id)
    if product is None or item is None or item.product_id != product.id:
        raise LotDeliveryError(404, tr('Позиция не найдена — возможно, её уже удалили. Обновите страницу.'))
    else:
        result = await db.execute(delete(InventoryItem).where(InventoryItem.id == item_id, InventoryItem.product_id == product.id, InventoryItem.status == ItemStatus.AVAILABLE.value))
        if not getattr(result, 'rowcount', 0):
            raise LotDeliveryError(409, tr('Эту позицию удалить нельзя: она зарезервирована под заказ или уже продана'))
        else:
            await db.commit()
            spawn(stock_visibility.sync_after_change(product.id), name=f'stock_visibility_{product.id}')
            return await get_state(db, account_id, lot_id)