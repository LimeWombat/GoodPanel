# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/api/v1/steam_new.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from typing import Any, Dict
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.i18n import tr
from app.db.session import get_db
from app.models.steam_new_release import SteamNewRelease
from app.services import steam_new_releases as snr
router = APIRouter(prefix='/steam-new', tags=['steam-new'])
class HideRequest(BaseModel):
    hidden: bool = True
@router.get('')
async def steam_new(show_hidden: bool=False, db: AsyncSession=Depends(get_db)) -> Dict[str, Any]:
    data = await snr.overview(db, show_hidden=show_hidden)
    return {**data, 'run': dict(snr.SteamNewReleasesTracker.state)}
@router.post('/run')
async def run_now() -> Dict[str, Any]:
    # ***<module>.run_now: Failure detected at line number 23 and instruction offset 26: Different bytecode
    return HTTPException(409, tr('Проверка уже идёт')) if not snr.SteamNewReleasesTracker.trigger() else {'started': True}
@router.post('/{appid}/hide')
async def hide(appid: int, req: HideRequest, db: AsyncSession=Depends(get_db)) -> Dict[str, Any]:
    row = await db.get(SteamNewRelease, appid)
    if row is None:
        raise HTTPException(404, tr('Игры нет в списке новинок'))
    else:
        row.hidden = req.hidden
        await db.commit()
        return {'appid': appid, 'hidden': row.hidden}