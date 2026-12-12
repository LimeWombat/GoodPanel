# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/order_cover.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import re
from typing import Any, Dict, Iterable, List, Optional, Tuple
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from app.models.cloned_lot import ClonedLot
_GG_TAIL = re.compile('GG-?(\\d+)$', re.IGNORECASE)
_LIKE_CHUNK = 100
def _kind(marketplace: Optional[str]) -> str:
    mp = (marketplace or '').lower().strip()
    if mp in ['digiseller', 'plati']:
        return 'plati'
    else:
        if 'ggsel' in mp or 'gg' in mp:
            return 'ggsel'
        else:
            if 'funpay' in mp or 'fp' in mp:
                return 'funpay'
            else:
                return 'other'
def _key(order: Any) -> Optional[Tuple[str, Optional[int], str]]:
    raw = str(getattr(order, 'external_product_id', None) or '').strip()
    if not raw:
        return
    else:
        kind = _kind(getattr(order, 'marketplace', None))
        if kind == 'ggsel':
            nums = re.findall('\\d+', raw)
            return ('ggsel', getattr(order, 'marketplace_account_id', None), nums[(-1)]) if nums else None
        else:
            if kind == 'plati':
                return ('plati', getattr(order, 'marketplace_account_id', None), raw)
            else:
                return (kind, getattr(order, 'marketplace_account_id', None), raw)
def _lot_keys(account_id: Optional[int], target_lot_id: str) -> List[Tuple[str, Optional[int], str]]:
    keys = [('plati', account_id, target_lot_id), ('funpay', account_id, target_lot_id), ('funpay', None, target_lot_id), ('other', account_id, target_lot_id), ('other', None, target_lot_id)]
    m = _GG_TAIL.search(target_lot_id)
    if m:
        keys.append(('ggsel', account_id, m.group(1)))
    return keys
async def fresh_covers(db: AsyncSession, orders: Iterable[Any]) -> Dict[int, str]:
    wanted = {}
    for o in orders:
        k = _key(o)
        if k is not None and getattr(o, 'id', None) is not None:
                wanted.setdefault(k, []).append(o.id)
    if not wanted:
        return {}
    else:
        ggsel_ids = sorted({k[2] for k in wanted if k[0] == 'ggsel'})
        exact_ids = sorted({k[2] for k in wanted if k[0] != 'ggsel'})
        conds = []
        if exact_ids:
            conds.append(ClonedLot.target_lot_id.in_(exact_ids))
        batches = [ggsel_ids[i:i + _LIKE_CHUNK] for i in range(0, len(ggsel_ids), _LIKE_CHUNK)]
        cols = (ClonedLot.target_account_id, ClonedLot.target_lot_id, ClonedLot.status, ClonedLot.image_url, ClonedLot.updated_at)
        rows = []
        queries = [or_(*conds)] if conds else []
        queries += [or_(*(ClonedLot.target_lot_id.like(f'%{i}') for i in batch)) for batch in batches]
        for cond in queries:
            res = await db.execute(select(*cols).where(cond, ClonedLot.image_url.is_not(None), ClonedLot.image_url != ''))
            rows.extend(res.all())
        best = {}
        for account_id, target_lot_id, status, image_url, updated_at in rows:
            tid = str(target_lot_id or '').strip()
            if not tid:
                continue
            else:
                for lk in _lot_keys(account_id, tid):
                    if lk not in wanted:
                        continue
                    else:
                        rank = (0 if status == 'deleted' else 1, str(updated_at or ''))
                        if lk not in best or rank > best[lk][0]:
                            best[lk] = (rank, image_url)
        out = {}
        for k, (_, url) in best.items():
            for order_id in wanted[k]:
                out[order_id] = url
        return out