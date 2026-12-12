# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/api/v1/market.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from typing import Any, Dict, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.i18n import tr
from app.db.session import get_db
from app.services import market_stats, market_tracker
router = APIRouter(prefix='/market', tags=['market'])
@router.get('/tracker')
async def tracker(days: int=Query(7, ge=1, le=90), only_new: bool=False, q: Optional[str]=Query(None, max_length=100), limit: int=Query(100, ge=1, le=500), db: AsyncSession=Depends(get_db)) -> Dict[str, Any]:
    data = await market_tracker.overview(db, days=days, only_new=only_new, q=q, limit=limit)
    return {**data, 'run': dict(market_tracker.MarketTracker.state)}
@router.post('/tracker/run')
async def run_tracker() -> Dict[str, Any]:
    # ***<module>.run_tracker: Failure detected at line number 19 and instruction offset 26: Different bytecode
    return HTTPException(409, tr('Трекер уже работает')) if not market_tracker.MarketTracker.trigger() else {'started': True}
@router.get('/stats/mine')
async def stats_mine(mp: str=Query(..., pattern=market_stats.MARKETPLACES_PATTERN), days: int=Query(7, ge=1, le=90), db: AsyncSession=Depends(get_db)) -> Dict[str, Any]:
    # irreducible cflow, using cdg fallback
    try:
        return await market_stats.mine(db, mp, days)
    except market_stats.MarketStatsError as e:
        raise HTTPException(e.status, e.detail) from e
@router.get('/stats/{path}')
async def stats(path: str, request: Request) -> Dict[str, Any]:
    params = {k: v for k, v in request.query_params.items() if k in market_stats.PARAMS}
    try:
        return await market_stats.fetch(path, params)
    except market_stats.MarketStatsError as e:
        raise HTTPException(e.status, e.detail) from e