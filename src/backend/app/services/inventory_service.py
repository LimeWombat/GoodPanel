# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/inventory_service.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import logging
from datetime import datetime, timezone
from typing import List, Tuple
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.crypto import decrypt_secret, encrypt_secret
from app.core.redis import distributed_lock
from app.models.inventory_item import InventoryItem, ItemStatus, ItemType
from app.models.product import Product
logger = logging.getLogger(__name__)
async def _mark_own_stock(db: AsyncSession, product_id: int) -> None:
    await db.execute(update(Product).where(Product.id == product_id).values(own_stock=True, auto_delivery=True))
class InventoryService:
    @staticmethod
    async def get_available_count(db: AsyncSession, product_id: int) -> int:
        res = await db.execute(select(func.count(InventoryItem.id)).where(InventoryItem.product_id == product_id, InventoryItem.status == ItemStatus.AVAILABLE.value))
        return res.scalar() or 0
    @staticmethod
    async def batch_import_items(db: AsyncSession, product_id: int, items_raw_text: str, item_type: str=ItemType.KEY.value, is_reusable: bool=False) -> int:
        lines = [line.strip() for line in items_raw_text.splitlines() if line.strip()]
        if not lines:
            return 0
        else:
            new_items = []
            for line in lines:
                encrypted_payload = encrypt_secret(line)
                item = InventoryItem(product_id=product_id, item_type=item_type, data_encrypted=encrypted_payload or '', is_reusable=is_reusable, status=ItemStatus.AVAILABLE.value)
                new_items.append(item)
            db.add_all(new_items)
            await _mark_own_stock(db, product_id)
            await db.commit()
            return len(new_items)
    @staticmethod
    async def add_reusable_item(db: AsyncSession, product_id: int, text: str) -> int:
        if not text.strip():
            return 0
        else:
            db.add(InventoryItem(product_id=product_id, item_type=ItemType.TEXT.value, data_encrypted=encrypt_secret(text.strip()) or '', is_reusable=True, status=ItemStatus.AVAILABLE.value))
            await _mark_own_stock(db, product_id)
            await db.commit()
            return 1
    @staticmethod
    async def reserve_and_consume_items(db: AsyncSession, product_id: int, count: int=1, *, commit: bool=True) -> Tuple[List[InventoryItem], str | None]:
        # irreducible cflow, using cdg fallback
        # ***<module>.InventoryService.reserve_and_consume_items: Failure: Different control flow
        lock_key = f'product_stock:{product_id}'
        async with distributed_lock(lock_key, expire_seconds=10, timeout=5.0) as acquired:
            if not acquired:
                logger.error(f'Failed to acquire distributed lock for product {product_id}')
                return ([], None)
                query = select(InventoryItem).where(InventoryItem.product_id == product_id, InventoryItem.status == ItemStatus.AVAILABLE.value, InventoryItem.is_reusable.is_(False)).order_by(InventoryItem.id.asc()).limit(count)
                if db.bind and db.bind.dialect.name == 'postgresql':
                        query = query.with_for_update()
                result = await db.execute(query)
                items = list(result.scalars().all())
                if len(items) < count:
                    reusable = (await db.execute(select(InventoryItem).where(InventoryItem.product_id == product_id, InventoryItem.status == ItemStatus.AVAILABLE.value, InventoryItem.is_reusable.is_(True)).order_by(InventoryItem.id.asc()).limit(1))).scalars().first()
                    text = decrypt_secret(reusable.data_encrypted) if reusable else None
                    if reusable and text:
                        reusable.reserved_at = datetime.now(timezone.utc)
                        if commit:
                            await db.commit()
                        return ([reusable], text)
                        logger.warning(f'Product {product_id} has insufficient stock: requested {count}, found {len(items)}')
                        return ([], None)
                    now = datetime.now(timezone.utc)
                    non_reusable_ids = [item.id for item in items]
                    if non_reusable_ids:
                        claim_stmt = update(InventoryItem).where(InventoryItem.id.in_(non_reusable_ids), InventoryItem.status == ItemStatus.AVAILABLE.value).values(status=ItemStatus.SOLD.value, sold_at=now)
                        claim_res = await db.execute(claim_stmt)
                        if claim_res.rowcount != len(non_reusable_ids):
                            await db.rollback()
                            logger.warning(f'Stock conflict detected on product {product_id}, rolling back claim.')
                            return ([], None)
                            plain_data_list = []
                            for item in items:
                                decrypted = decrypt_secret(item.data_encrypted)
                                if decrypted:
                                    plain_data_list.append(decrypted)
                            if len(plain_data_list) != len(items):
                                await db.rollback()
                                logger.error(f'Stock decrypt failed for product {product_id}: decrypted {len(plain_data_list)}/{len(items)} items; claim rolled back.')
                                return ([], None)
                                if commit:
                                    await db.commit()
                                return (items, '\n'.join(plain_data_list))
    @staticmethod
    async def reserve_and_consume_item(db: AsyncSession, product_id: int) -> Tuple[InventoryItem | None, str | None]:
        items, plain = await InventoryService.reserve_and_consume_items(db, product_id, count=1)
        if items:
            return (items[0], plain)
        else:
            return (None, None)