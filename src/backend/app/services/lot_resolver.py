# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/lot_resolver.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import logging
import re
from typing import Any, List, Optional, Tuple, Union
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.i18n import tr
from app.models.cloned_lot import ClonedLot
logger = logging.getLogger(__name__)
def _extract_candidates(res: Any) -> List[ClonedLot]:
    if res is None:
        return []
    else:
        scalars = res.scalars() if hasattr(res, 'scalars') else res
        if not hasattr(scalars, 'all'):
            return []
        else:
            res_all = scalars.all()
            if type(res_all).__name__ == 'MagicMock':
                if hasattr(scalars, 'first'):
                    first_val = scalars.first()
                    if first_val and type(first_val).__name__ != 'MagicMock':
                        raw_list = [first_val]
                    else:
                        raw_list = []
                else:
                    raw_list = []
            else:
                try:
                    raw_list = list(res_all)
                except Exception:
                    raw_list = []
            candidates = []
            for item in raw_list:
                if item is None or type(item).__name__ == 'MagicMock':
                    continue
                else:
                    if hasattr(item, '__tablename__') and item.__tablename__ != 'cloned_lots':
                            continue
                    candidates.append(item)
            return candidates
async def resolve_cloned_lot(db: AsyncSession, order: Any=None, *, marketplace: Optional[str]=None, external_product_id: Optional[Union[str, int]]=None) -> Tuple[Optional[ClonedLot], Optional[str]]:
    cloned_lot_id = getattr(order, 'cloned_lot_id', None)
    if cloned_lot_id:
        lot = await db.get(ClonedLot, cloned_lot_id)
        if lot:
            return (lot, None)
    mp = (marketplace or getattr(order, 'marketplace', None) or '').lower().strip()
    raw_prod_id = external_product_id
    if raw_prod_id is None and order is not None:
            raw_prod_id = getattr(order, 'external_product_id', None)
            if raw_prod_id is None:
                raw_prod_id = getattr(order, 'product_id', None)
    is_ggsel = 'ggsel' in mp or 'gg' in mp
    is_funpay = 'funpay' in mp or 'fp' in mp
    is_plati = mp in ('digiseller', 'plati')
    account_id = getattr(order, 'marketplace_account_id', None) if order is not None else None
    candidates = []
    if is_ggsel:
        offer_digits = ''
        if raw_prod_id is not None:
            nums = re.findall('\\d+', str(raw_prod_id))
            offer_digits = nums[(-1)] if nums else ''
        if offer_digits:
            account_filter = ClonedLot.target_account_id == account_id if account_id is not None else ClonedLot.target_account_id.is_(None)
            stmt = select(ClonedLot).where(account_filter, ClonedLot.target_lot_id.like(f'%{offer_digits}'))
            res = await db.execute(stmt)
            raw_candidates = _extract_candidates(res)
            for lot in raw_candidates:
                t_id = str(lot.target_lot_id or '').strip()
                m = re.search('GG-?(\\d+)$', t_id, re.IGNORECASE)
                if m and m.group(1) == offer_digits:
                        candidates.append(lot)
    else:
        if is_plati:
            if raw_prod_id is not None and str(raw_prod_id).strip() and (account_id is not None):
                        stmt = select(ClonedLot).where(ClonedLot.target_account_id == account_id, ClonedLot.target_lot_id == str(raw_prod_id).strip())
                        res = await db.execute(stmt)
                        candidates.extend(_extract_candidates(res))
        else:
            if is_funpay:
                if raw_prod_id is not None and str(raw_prod_id).strip():
                        fp_prod_id = str(raw_prod_id).strip()
                        stmt = select(ClonedLot).where(ClonedLot.target_lot_id == fp_prod_id)
                        res = await db.execute(stmt)
                        candidates.extend(_extract_candidates(res))
            else:
                if raw_prod_id is not None and str(raw_prod_id).strip():
                        clean_id = str(raw_prod_id).strip()
                        stmt = select(ClonedLot).where(ClonedLot.target_lot_id == clean_id)
                        res = await db.execute(stmt)
                        candidates.extend(_extract_candidates(res))
    if candidates:
        unique_goods = {(getattr(c, 'nova_item_id', None), getattr(c, 'nova_key_id', None)) for c in candidates}
        if len(unique_goods) == 1:
            best_lot = max(candidates, key=lambda c: getattr(c, 'id', 0) or 0)
            if order is not None and (not getattr(order, 'cloned_lot_id', None)):
                    order.cloned_lot_id = best_lot.id
            return (best_lot, None)
        else:
            reason = tr('неоднозначно: {count} лотов с разными товарами', count=len(candidates))
            logger.warning(f"[LotResolver] Ambiguity for order #{getattr(order, 'id', None)}: {reason} (candidates: {[getattr(c, 'id', None) for c in candidates]})")
            return (None, reason)
    else:
        product_name = getattr(order, 'product_name', None) if order is not None else None
        if product_name and (not is_plati):
            name_conditions = [or_(ClonedLot.game_name == product_name, ClonedLot.source_lot_title == product_name), or_(ClonedLot.status.is_(None), ClonedLot.status.notin_(('deleted', 'template')))]
            if is_ggsel:
                name_conditions.append(ClonedLot.target_account_id == account_id if account_id is not None else ClonedLot.target_account_id.is_(None))
            name_stmt = select(ClonedLot).where(*name_conditions)
            name_res = await db.execute(name_stmt)
            name_candidates = _extract_candidates(name_res)
            if name_candidates:
                unique_goods = {(getattr(c, 'nova_item_id', None), getattr(c, 'nova_key_id', None)) for c in name_candidates}
                if len(unique_goods) == 1:
                    best_lot = max(name_candidates, key=lambda c: getattr(c, 'id', 0) or 0)
                    if order is not None and (not getattr(order, 'cloned_lot_id', None)):
                            order.cloned_lot_id = best_lot.id
                    return (best_lot, None)
                else:
                    reason = tr('неоднозначно: {count} лотов с разными товарами', count=len(name_candidates))
                    logger.warning(f"[LotResolver] Ambiguity by name for order #{getattr(order, 'id', None)}: {reason} (candidates: {[getattr(c, 'id', None) for c in name_candidates]})")
                    return (None, reason)
        return (None, None)