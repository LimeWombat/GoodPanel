# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/ads_public_export.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import asyncio
import json
import logging
import os
import tempfile
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from typing import Any, Dict, List, Optional
from sqlalchemy import select
from app.core.config import settings
from app.db.session import async_session_factory
from app.models.ads import AdsBidDay, AdsCategory
logger = logging.getLogger(__name__)
DAYS = 30
PLACES = 10
def build(rows: List[Any], titles: Dict[int, str], generated: datetime) -> Dict[str, Any]:
    days = defaultdict(lambda: defaultdict(list))
    for category_id, ad_date, position, total, seller in rows:
        days[category_id][ad_date.isoformat()].append([int(position), float(total), seller or ''])
    cats = []
    for cid, by_day in days.items():
        for places in by_day.values():
            places.sort(key=lambda p: p[0])
        cats.append({'id': cid, 'title': titles.get(cid, ''), 'days': dict(sorted(by_day.items(), reverse=True))})
    dates = sorted({d for c in cats for d in c['days']}, reverse=True)
    return {'generated_at': generated.replace(microsecond=0).isoformat(), 'dates': dates, 'categories': cats}
async def export(path: Optional[str]=None, today: Optional[date]=None) -> Optional[int]:
    path = path if path is not None else settings.ADS_PUBLIC_EXPORT
    if not path:
        return
    else:
        since = (today or date.today()) - timedelta(days=DAYS)
        async with async_session_factory() as db:
            rows = (await db.execute(select(AdsBidDay.category_id, AdsBidDay.ad_date, AdsBidDay.position, AdsBidDay.sum, AdsBidDay.seller_name).where(AdsBidDay.ad_date >= since, AdsBidDay.position <= PLACES))).all()
            titles = {cid: t for cid, t in (await db.execute(select(AdsCategory.id, AdsCategory.full_title))).all()}
        data = build(list(rows), titles, datetime.now(timezone.utc))
        await asyncio.to_thread(_write, path, data)
        return len(data['categories'])
def _write(path: str, data: Dict[str, Any]) -> None:
    folder = os.path.dirname(os.path.abspath(path))
    os.makedirs(folder, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=folder, suffix='.tmp')
    with os.fdopen(fd, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, separators=(',', ':'))
    os.chmod(tmp, 420)
    os.replace(tmp, path)