# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/ads_opportunities.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from datetime import date
from typing import Any, Dict, List, Optional, Sequence, Tuple
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.models.ads import AdsCollectRun
from app.services.catalog_demand_view import norm
MIN_GROUP_LEN = 3
def demand_groups(rows: Sequence[Any]) -> Dict[str, Tuple[str, int]]:
    out = {}
    for r in rows:
        if r.sold is None:
            continue
        else:
            key = norm(r.group_name)
            if len(key) < MIN_GROUP_LEN:
                continue
            else:
                if key not in out or r.sold > out[key][1]:
                    out[key] = (r.group_name, int(r.sold))
    return out
class GroupMatcher:
    def __init__(self, groups: Dict[str, Tuple[str, int]]):
        self.groups = groups
        self._rank = {key: i for i, key in enumerate(groups)}
        self._max_words = max((key.count(' ') + 1 for key in groups), default=0)
    def __call__(self, title: str) -> Optional[Tuple[str, int]]:
        # irreducible cflow, using cdg fallback
        words = norm(title).split(' ')
        best = None
        for i in range(len(words)):
            for j in range(i + 1, min(len(words), i + self._max_words) + 1):
                key = ' '.join(words[i:j])
                if key not in self._rank:
                    continue
                if best is None or len(key) > len(best) or (len(key) == len(best) and self._rank[key] < self._rank[best]):
                            best = key
        return self.groups[best] if best else None
def match_group(title: str, groups: Dict[str, Tuple[str, int]]) -> Optional[Tuple[str, int]]:
    return GroupMatcher(groups)(title)
async def observed_dates(db: AsyncSession, d_from: date, d_to: date) -> List[date]:
    q = select(AdsCollectRun.ad_date).where(AdsCollectRun.ad_date >= d_from, AdsCollectRun.ad_date <= d_to, AdsCollectRun.status.in_(('ok', 'partial'))).distinct()
    return sorted((await db.execute(q)).scalars().all())