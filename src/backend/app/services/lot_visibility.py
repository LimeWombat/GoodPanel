# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/lot_visibility.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import logging
from typing import Any, Dict, Iterable, List, Set
from sqlalchemy import select
logger = logging.getLogger(__name__)
SELLABLE_STATUSES = ('published', 'active', 'paused_out_of_stock')
LIVE_STATUSES = ('published', 'active', 'draft', 'paused_out_of_stock')
OWNED_STATUSES = LIVE_STATUSES + ('paused',)
OWNED_PLATFORMS = ('ggsel', 'funpay', 'plati')
HIDDEN_LOT_STATUSES = ('paused', 'paused_loss', 'deleted')
def offer_id_of(target_lot_id: str) -> str:
    return str(target_lot_id or '').split('-GG')[(-1)].strip()
async def hidden_offer_ids(offer_ids: Iterable[int | str]) -> Set[str]:
    wanted = {str(i).strip() for i in offer_ids if str(i).strip()}
    if not wanted:
        return set()
    else:
        from app.db.session import async_session_factory
        from app.models.cloned_lot import ClonedLot
        async with async_session_factory() as db:
            rows = (await db.execute(select(ClonedLot.target_lot_id, ClonedLot.status).where(ClonedLot.target_lot_id.isnot(None), ClonedLot.target_lot_id.like('%-GG%')))).all()
        sellable = set()
        hidden = set()
        for target, status in rows:
            oid = offer_id_of(target)
            if oid in wanted:
                (sellable if status in SELLABLE_STATUSES else hidden).add(oid)
        return hidden - sellable
async def owned_lots(db: Any, account_id: int) -> List[Any]:
    from app.models.cloned_lot import ClonedLot
    stmt = select(ClonedLot).where(ClonedLot.target_account_id == account_id, ClonedLot.status.in_(OWNED_STATUSES))
    return list((await db.execute(stmt)).scalars().all())
async def owned_lots_by_platform(db: Any) -> Dict[str, List[Any]]:
    from app.models.marketplace_account import MarketplaceAccount
    accs = (await db.execute(select(MarketplaceAccount).where(MarketplaceAccount.marketplace.in_(OWNED_PLATFORMS), MarketplaceAccount.is_active.is_(True)))).scalars().all()
    out = {}
    for acc in accs:
        out.setdefault(str(acc.marketplace), []).extend(await owned_lots(db, acc.id))
    return out