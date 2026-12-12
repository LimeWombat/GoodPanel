# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/stock_links.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import logging
from typing import Any, Dict, Optional
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.crypto import decrypt_secret
from app.core.i18n import tr
from app.models.marketplace_account import MarketplaceAccount
from app.models.product import Product
from app.services.lot_delivery_guard import is_supplier_lot
logger = logging.getLogger(__name__)
STOCK_MARKETPLACES = ('funpay', 'ggsel', 'digiseller')
class StockLinkError(ValueError):
    pass
async def _funpay_lot_identity(account: MarketplaceAccount, lot_id: str) -> Dict[str, str]:
    from app.connectors.funpay import FunPayConnector
    golden_key = decrypt_secret(account.credentials_encrypted)
    if not golden_key:
        raise StockLinkError(tr('Аккаунт FunPay не подключён: нет ключа'))
    else:
        async with FunPayConnector(golden_key=golden_key) as connector:
            form = await connector.read_offer_form(lot_id)
        if form.get('error'):
            raise StockLinkError(tr('FunPay не отдал лот {lot_id}: {error}', lot_id=lot_id, error=form['error']))
        else:
            values = form.get('values') or {}
            node = str(values.get('node_id') or '').strip()
            title = str(values.get('fields[summary][ru]') or '').strip()
            if not node:
                raise StockLinkError(tr('Не удалось определить раздел лота FunPay {lot_id}', lot_id=lot_id))
            else:
                if not title:
                    raise StockLinkError(tr('У лотов этого раздела FunPay нет краткого описания: заказ нельзя узнать по названию, выдавайте их вручную или через автовыдачу FunPay'))
                else:
                    return {'node_id': node, 'title': title}
def lot_column(marketplace: str) -> Any:
    return {'funpay': Product.funpay_lot_id, 'ggsel': Product.ggsel_offer_id, 'digiseller': Product.digiseller_id}[marketplace]
async def link_lot(db: AsyncSession, account_id: int, lot_id: str, product_id: Optional[int]=None, name: Optional[str]=None, commit: bool=True) -> Product:
    lot_id = str(lot_id).strip()
    account = await db.get(MarketplaceAccount, account_id)
    if account is None:
        raise StockLinkError(tr('Аккаунт не найден'))
    else:
        marketplace = account.marketplace
        if marketplace not in STOCK_MARKETPLACES:
            raise StockLinkError(tr('Склад не поддерживается для {marketplace}', marketplace=marketplace))
        else:
            if not lot_id:
                raise StockLinkError(tr('Не указан лот'))
            else:
                if await is_supplier_lot(db, account_id, marketplace, lot_id):
                    raise StockLinkError(tr('Этот лот создан панелью и выдаётся через поставщика, склад к нему не нужен'))
                else:
                    funpay = {}
                    if marketplace == 'funpay':
                        funpay = await _funpay_lot_identity(account, lot_id)
                    existing_product = None
                    if product_id is not None:
                        existing_product = await db.get(Product, product_id)
                        if existing_product is None:
                            raise StockLinkError(tr('Товар склада не найден'))
                        else:
                            from app.plugins import catalog
                            plugin = catalog.get(catalog.plugin_id_of(existing_product) or '')
                            if plugin is not None and catalog.normalize_marketplace(marketplace) not in plugin.manifest.marketplaces:
                                raise StockLinkError(tr('Товар выдаёт плагин «{plugin}», он не работает на площадке {marketplace}: лот сюда не привязать', plugin=plugin.manifest.title, marketplace=marketplace))
                    column = lot_column(marketplace)
                    others = list((await db.execute(select(Product).where(column == lot_id))).scalars().all())
                    from app.plugins.smm_variant_visibility import restore_smm_hidden_variants
                    for other in others:
                        if (product_id is None or other.id != product_id) and (not await restore_smm_hidden_variants(db, other, marketplace=marketplace)):
                                raise StockLinkError(tr('Площадка не вернула скрытые варианты лота — попробуйте ещё раз чуть позже'))
                    if existing_product is not None:
                        old_lot = getattr(existing_product, column.key)
                        if old_lot and str(old_lot) != lot_id and (not await restore_smm_hidden_variants(db, existing_product, marketplace=marketplace)):
                            raise StockLinkError(tr('Площадка не вернула скрытые варианты лота — попробуйте ещё раз чуть позже'))
                    if existing_product is None:
                        product = Product(name=(name or '').strip()[:255] or funpay.get('title') or tr('Лот {lot_id}', lot_id=lot_id), category=tr('Свой склад'), auto_delivery=True, is_active=True)
                        db.add(product)
                    else:
                        product = existing_product
                    for other in others:
                        if other is not product:
                            setattr(other, column.key, None)
                            if marketplace == 'funpay':
                                other.funpay_node_id = other.funpay_title = other.funpay_account_id = None
                    setattr(product, column.key, lot_id)
                    product.own_stock = True
                    product.auto_delivery = True
                    if marketplace == 'funpay':
                        product.funpay_node_id = funpay['node_id']
                        product.funpay_title = funpay['title']
                        product.funpay_account_id = account_id
                    if not commit:
                        await db.flush()
                        return product
                    else:
                        await db.commit()
                        await db.refresh(product)
                        logger.info(f'[StockLinks] {marketplace} lot {lot_id} (account {account_id}) → stock product #{product.id}')
                        return product
async def unlink_lot(db: AsyncSession, account_id: int, lot_id: str, commit: bool=True) -> int:
    account = await db.get(MarketplaceAccount, account_id)
    if account is None or account.marketplace not in STOCK_MARKETPLACES:
        return 0
    else:
        column = lot_column(account.marketplace)
        rows = (await db.execute(select(Product).where(column == str(lot_id)))).scalars().all()
        for p in rows:
            setattr(p, column.key, None)
            if account.marketplace == 'funpay':
                p.funpay_node_id = p.funpay_title = p.funpay_account_id = None
        if commit:
            await db.commit()
            return len(rows)
        else:
            await db.flush()
            return len(rows)
async def funpay_stock_product(db: AsyncSession, account_id: Optional[int], details: Dict[str, Any]) -> Optional[Product]:
    node = str(details.get('node_id') or '').strip()
    summary = (details.get('summary') or '').strip()
    if not node or not summary:
        return None
    else:
        stmt = select(Product).where(Product.funpay_node_id == node, Product.funpay_title == summary, Product.is_active.is_not(False))
        if account_id is not None:
            stmt = stmt.where(or_(Product.funpay_account_id == account_id, Product.funpay_account_id.is_(None)))
        found = list((await db.execute(stmt)).scalars().all())
        if len(found) > 1:
            raise StockLinkError(tr('заказ подходит к {count} товарам склада ({items}): у лотов одинаковое название', count=len(found), items=', '.join(('#' + str(p.id) for p in found))))
        else:
            return found[0] if found else None