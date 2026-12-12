# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/api/v1/licence_renew.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from typing import Any, Dict
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from app.services import licence_renew
from app.services.licence_topup import TopupError
router = APIRouter(prefix='/renew', tags=['licence'])
class RenewIn(BaseModel):
    provider: Any = None
    months: Any = None
    expect_total: Any = None
def _fail(e: TopupError) -> HTTPException:
    return HTTPException(status_code=e.status, detail=str(e))
@router.get('/options')
async def renew_options() -> Dict[str, Any]:
    # irreducible cflow, using cdg fallback
    try:
        return await licence_renew.options()
    except TopupError as e:
        raise _fail(e) from None
@router.post('')
async def renew_create(req: RenewIn) -> Dict[str, str]:
    # irreducible cflow, using cdg fallback
    try:
        return await licence_renew.create(req.provider, req.months, req.expect_total)
    except TopupError as e:
        raise _fail(e) from None
@router.get('/{token}')
async def renew_status(token: str) -> Dict[str, Any]:
    # irreducible cflow, using cdg fallback
    try:
        return await licence_renew.status(token)
    except TopupError as e:
        raise _fail(e) from None