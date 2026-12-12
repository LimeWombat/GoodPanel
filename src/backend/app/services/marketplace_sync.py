# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/marketplace_sync.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import asyncio
import logging
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from app.connectors.digiseller_client import DigisellerClient
from app.connectors.ggsel_client import GGselClient
from app.core.crypto import decrypt_data
from app.models.inventory_item import InventoryItem
from app.models.marketplace_account import MarketplaceAccount
from app.models.product import Product
logger = logging.getLogger(__name__)
class MarketplaceStockSynchronizer:
    @staticmethod
    async def sync_product_stock_across_all_marketplaces(db: AsyncSession, product_id: int) -> None:
        # ***<module>.MarketplaceStockSynchronizer.sync_product_stock_across_all_marketplaces: Failure: Different control flow
        result = await db.execute(select(Product).where(Product.id == product_id))
        product = result.scalar_one_or_none()
        if not product:
            return
        else:
            count_res = await db.execute(select(func.count(InventoryItem.id)).where(InventoryItem.product_id == product_id, InventoryItem.status == 'available'))
            remaining_stock = count_res.scalar() or 0
            logger.info(f'Triggering cross-platform stock sync for Product #{product_id} (\'{product.name}\'): {remaining_stock} available')
            acc_res = await db.execute(select(MarketplaceAccount).where(MarketplaceAccount.is_active == True))
            accounts = acc_res.scalars().all()
            sync_tasks = []
            for acc in accounts:
                try:
                    raw_creds = decrypt_data(acc.credentials_encrypted)
                except Exception as e:
                    logger.error(f'Failed to decrypt credentials for account {acc.name}: {e}')
                    pass
                else:
                    if acc.marketplace == 'ggsel' and product.ggsel_offer_id:
                        client = GGselClient(api_key=raw_creds)
                        sync_tasks.append(client.update_offer_stock(product.ggsel_offer_id, remaining_stock))
                    else:
                        if acc.marketplace == 'digiseller' and product.digiseller_id:
                                try:
                                    seller_id = int(acc.seller_id or 0)
                                    client = DigisellerClient(seller_id=seller_id, api_key=raw_creds)
                                    sync_tasks.append(client.update_stock_count(int(product.digiseller_id), remaining_stock))
                                except Exception as ex:
                                    logger.error(f'Digiseller config error for account {acc.name}: {ex}')
                                else:
                                    pass
            if sync_tasks:
                results = await asyncio.gather(*sync_tasks, return_exceptions=True)
                logger.info(f'Cross-platform stock sync finished with results: {results}')