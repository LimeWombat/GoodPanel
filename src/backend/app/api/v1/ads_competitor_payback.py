# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/api/v1/ads_competitor_payback.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from typing import Any, Dict
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession
from app.db.session import get_db
from app.services import ads_competitor_payback
from app.services.fx_rate_service import get_usd_rub_quote
from app.services.market_stats import MarketStatsError
router = APIRouter()
@router.get('/competitor-payback')
async def competitor_payback(category_id: int=Query(gt=0), days: int=Query(30, ge=1, le=365), margin_pct: float=Query(20, ge=0, le=100), db: AsyncSession=Depends(get_db)) -> Dict[str, Any]:
    rate = float((await get_usd_rub_quote())['usd_rub'])
    try:
        return await ads_competitor_payback.payback(db, category_id, days, rate, margin_pct)
    except MarketStatsError as e:
        raise HTTPException(status_code=e.status, detail=e.detail) from e