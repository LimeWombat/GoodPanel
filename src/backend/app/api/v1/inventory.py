# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/api/v1/inventory.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from typing import Dict, List, Literal, Optional, Tuple
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import case, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from app.api.v1.lot_delivery import router as lot_delivery_router
from app.core.crypto import decrypt_secret
from app.core.i18n import tr
from app.core.search_text import Matcher
from app.db.session import get_db
from app.models.inventory_item import InventoryItem, ItemStatus
from app.models.product import Product
from app.schemas.inventory import InventoryBatchImport, InventoryItemOut, ProductCreate, ProductOut, ProductPage, ProductUpdate, StockLinkRequest, StockSummary
from app.services.inventory_service import InventoryService
from app.services.stock_links import StockLinkError, link_lot, unlink_lot
router = APIRouter(prefix='/inventory', tags=['inventory'])
router.include_router(lot_delivery_router)
async def _stock_counts(db: AsyncSession) -> Dict[int, Tuple[int, int]]:
    res = await db.execute(select(InventoryItem.product_id, func.count(InventoryItem.id), func.sum(case((InventoryItem.status == ItemStatus.AVAILABLE.value, 1), else_=0))).join(Product, Product.id == InventoryItem.product_id).where(Product.own_stock.is_(True)).group_by(InventoryItem.product_id))
    return {row[0]: (row[1] or 0, row[2] or 0) for row in res.all()}
def _in_stock(p: ProductOut) -> bool:
    if p.delivery_source.startswith('plugin:'):
        return not p.hidden_by_stock
    else:
        return p.available_stock > 0
@router.get('/products', response_model=ProductPage)
async def list_products(q: str='', stock: Literal['all', 'available', 'empty']='all', category: Optional[str]=None, is_active: Optional[bool]=None, limit: int=Query(50, ge=1, le=500), offset: int=Query(0, ge=0), db: AsyncSession=Depends(get_db)):
    query = select(Product).where(Product.own_stock.is_(True)).order_by(Product.id.desc())
    if category:
        query = query.where(Product.category == category)
    if is_active is not None:
        query = query.where(Product.is_active == is_active)
    products = (await db.execute(query)).scalars().all()
    counts_by_id = await _stock_counts(db)
    match = Matcher(q)
    found = []
    for p in products:
        if not match(p.name, p.category):
            continue
        else:
            out = ProductOut.model_validate(p)
            out.total_stock, out.available_stock = counts_by_id.get(p.id, (0, 0))
            found.append(out)
    available = sum((1 for p in found if _in_stock(p)))
    counts = {'all': len(found), 'available': available, 'empty': len(found) - available}
    if stock != 'all':
        found = [p for p in found if _in_stock(p) == (stock == 'available')]
    return ProductPage(items=found[offset:offset + limit], total=len(found), counts=counts)
@router.post('/products', response_model=ProductOut)
async def create_product(product_in: ProductCreate, db: AsyncSession=Depends(get_db)):
    product = Product(**product_in.model_dump(), own_stock=True)
    db.add(product)
    await db.commit()
    await db.refresh(product)
    p_out = ProductOut.model_validate(product)
    p_out.available_stock = 0
    p_out.total_stock = 0
    return p_out
@router.put('/products/{product_id}', response_model=ProductOut)
async def update_product(product_id: int, product_in: ProductUpdate, db: AsyncSession=Depends(get_db)):
    product = await db.get(Product, product_id)
    if not product:
        raise HTTPException(status_code=404, detail=tr('Товар не найден — возможно, его удалили. Обновите страницу.'))
    else:
        update_data = product_in.model_dump(exclude_unset=True)
        from app.plugins.smm_variant_visibility import restore_smm_hidden_variants
        for field, mp in [('ggsel_offer_id', 'ggsel'), ('digiseller_id', 'digiseller')]:
            if field in update_data:
                old_val = getattr(product, field)
                if old_val and update_data[field] != old_val:
                        if not await restore_smm_hidden_variants(db, product, marketplace=mp):
                            raise HTTPException(status_code=409, detail=tr('Площадка не вернула скрытые варианты лота — попробуйте ещё раз чуть позже'))
        for field, value in update_data.items():
            setattr(product, field, value)
        await db.commit()
        await db.refresh(product)
        avail_stock = await InventoryService.get_available_count(db, product.id)
        p_out = ProductOut.model_validate(product)
        p_out.available_stock = avail_stock
        return p_out
@router.delete('/products/{product_id}')
async def delete_product(product_id: int, db: AsyncSession=Depends(get_db)):
    product = await db.get(Product, product_id)
    if not product:
        raise HTTPException(status_code=404, detail=tr('Товар не найден — возможно, его удалили. Обновите страницу.'))
    else:
        sold = await db.scalar(select(func.count(InventoryItem.id)).where(InventoryItem.product_id == product_id, InventoryItem.status == ItemStatus.SOLD.value))
        if sold:
            raise HTTPException(status_code=409, detail=tr('Этот товар уже продавался: удалите непроданные позиции и отвяжите лоты, а сам товар оставьте'))
        else:
            from app.plugins.smm_variant_visibility import restore_smm_hidden_variants
            if not await restore_smm_hidden_variants(db, product):
                raise HTTPException(status_code=409, detail=tr('Площадка не вернула скрытые варианты лота — попробуйте ещё раз чуть позже'))
            else:
                await db.delete(product)
                await db.commit()
                return {'message': 'Product and associated stock deleted'}
@router.post('/link-lot', response_model=ProductOut)
async def link_lot_to_stock(req: StockLinkRequest, db: AsyncSession=Depends(get_db)):
    # irreducible cflow, using cdg fallback
    try:
        product = await link_lot(db, req.account_id, req.lot_id, product_id=req.product_id, name=req.name)
    except StockLinkError as e:
        raise HTTPException(status_code=400, detail=str(e)) from None
    p_out = ProductOut.model_validate(product)
    p_out.available_stock = await InventoryService.get_available_count(db, product.id)
    return p_out
@router.delete('/link-lot')
async def unlink_lot_from_stock(account_id: int, lot_id: str, db: AsyncSession=Depends(get_db)):
    from app.models.marketplace_account import MarketplaceAccount
    from app.plugins.smm_variant_visibility import restore_smm_hidden_variants
    from app.services.stock_links import STOCK_MARKETPLACES, lot_column
    acc = await db.get(MarketplaceAccount, account_id)
    if acc is not None and acc.marketplace in STOCK_MARKETPLACES:
        col = lot_column(acc.marketplace)
        prod = (await db.execute(select(Product).where(col == str(lot_id).strip(), Product.own_stock.is_(True)))).scalars().first()
        if prod is not None and (not await restore_smm_hidden_variants(db, prod, marketplace=acc.marketplace)):
            raise HTTPException(status_code=409, detail=tr('Площадка не вернула скрытые варианты лота — попробуйте ещё раз чуть позже'))
    removed = await unlink_lot(db, account_id, lot_id)
    return {'ok': True, 'removed': removed}
@router.post('/import')
async def batch_import_inventory(import_data: InventoryBatchImport, db: AsyncSession=Depends(get_db)):
    product = await db.get(Product, import_data.product_id)
    if not product:
        raise HTTPException(status_code=404, detail=tr('Товар не найден — возможно, его удалили. Обновите страницу.'))
    else:
        count = await InventoryService.batch_import_items(db=db, product_id=import_data.product_id, items_raw_text=import_data.items_raw_text, item_type=import_data.item_type, is_reusable=import_data.is_reusable)
        from app.core.background import spawn
        from app.services.stock_visibility import sync_after_change
        spawn(sync_after_change(import_data.product_id), name='stock_visibility_refill')
        return {'message': f'Successfully imported {count} items into product \'{product.name}\'', 'imported_count': count}
@router.get('/items', response_model=List[InventoryItemOut])
async def list_inventory_items(product_id: Optional[int]=None, status_filter: Optional[str]=Query(None, alias='status'), limit: int=100, offset: int=0, db: AsyncSession=Depends(get_db)):
    query = select(InventoryItem).order_by(InventoryItem.id.desc()).offset(offset).limit(limit)
    if product_id:
        query = query.where(InventoryItem.product_id == product_id)
    if status_filter:
        query = query.where(InventoryItem.status == status_filter)
    result = await db.execute(query)
    items = result.scalars().all()
    outs = []
    for item in items:
        decrypted = decrypt_secret(item.data_encrypted) or ''
        if len(decrypted) > 8:
            preview = f'{decrypted[:4]}****{decrypted[(-4):]}'
        else:
            preview = decrypted
        outs.append(InventoryItemOut(id=item.id, product_id=item.product_id, item_type=item.item_type, status=item.status, is_reusable=item.is_reusable, data_preview=preview, reserved_at=item.reserved_at, sold_at=item.sold_at, created_at=item.created_at))
    return outs
@router.get('/summary', response_model=StockSummary)
async def get_stock_summary(db: AsyncSession=Depends(get_db)):
    available_items_res = await db.execute(select(func.count(InventoryItem.id)).where(InventoryItem.status == ItemStatus.AVAILABLE.value))
    available_items = available_items_res.scalar() or 0
    sold_items_res = await db.execute(select(func.count(InventoryItem.id)).where(InventoryItem.status == ItemStatus.SOLD.value))
    sold_items = sold_items_res.scalar() or 0
    products = (await db.execute(select(Product.id, Product.min_stock_alert).where(Product.own_stock.is_(True)))).all()
    counts_by_id = await _stock_counts(db)
    low_stock_count = sum((1 for pid, alert in products if counts_by_id.get(pid, (0, 0))[1] <= (alert or 0)))
    return StockSummary(total_products=len(products), total_available_items=available_items, total_sold_items=sold_items, low_stock_products_count=low_stock_count)