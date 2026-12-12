# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/plugins/smm_lot_meta.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import asyncio
import logging
from typing import Any, Dict, Optional
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.models.product import Product
from app.services.lot_variants_live import ggsel_offer_id, plati_product_id
logger = logging.getLogger(__name__)
_OFFER_TIMEOUT = 15.0
def _positive_int(value: Any) -> Optional[int]:
    try:
        number = int(float(value))
    except (TypeError, ValueError):
        return None
    return number if number >= 1 else None
def _positive_float(value: Any) -> Optional[float]:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if number > 0 else None
async def read_lot_meta(db: AsyncSession, account: Any, lot_id: str) -> Dict[str, Any]:
    from app.services import review_sync
    min_qty = None
    price = None
    currency = None
    column = None
    key = ''
    try:
        if account.marketplace == 'ggsel':
            key, column = (ggsel_offer_id(lot_id), Product.ggsel_offer_id)
            if key:
                try:
                    client = await review_sync.ggsel_client(account, db)
                    offer = await asyncio.wait_for(client.get_offer(key), timeout=_OFFER_TIMEOUT)
                except Exception as e:
                    logger.warning(f'[AutoSMM] GGSel offer #{key} unreadable for the check: {e}', exc_info=True)
                    offer = None
                if isinstance(offer, dict):
                    min_qty = _positive_int(offer.get('min_quantity'))
                    price = _positive_float(offer.get('price'))
                    if price is not None:
                        currency = str(offer.get('currency') or 'RUB')
        else:
            if account.marketplace == 'digiseller':
                key, column = (plati_product_id(lot_id), Product.digiseller_id)
        if price is None and column is not None and key:
                    row = (await db.execute(select(Product.price, Product.currency).where(column == key).limit(1))).first()
                    if row is not None:
                        price = _positive_float(row[0])
                        currency = str(row[1] or 'RUB') if price is not None else None
    except Exception as e:
        logger.warning(f'[AutoSMM] lot meta for {lot_id} unreadable: {e}', exc_info=True)
    return {'lot_min_qty': min_qty, 'lot_price': price, 'lot_currency': currency}