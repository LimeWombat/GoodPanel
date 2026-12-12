# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/api/v1/licence_topup.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from typing import Any, Dict
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from app.services import licence_topup
router = APIRouter(prefix='/topup', tags=['licence'])
class TopupIn(BaseModel):
    provider: Any = None
    amount: Any = None
def _fail(e: licence_topup.TopupError) -> HTTPException:
    return HTTPException(status_code=e.status, detail=str(e))
@router.get('/options')
async def topup_options() -> Dict[str, Any]:
    # irreducible cflow, using cdg fallback
    try:
        return await licence_topup.options()
    except licence_topup.TopupError as e:
        raise _fail(e) from None
@router.post('')
async def topup_create(req: TopupIn) -> Dict[str, str]:
    # irreducible cflow, using cdg fallback
    try:
        return await licence_topup.create(req.provider, req.amount)
    except licence_topup.TopupError as e:
        raise _fail(e) from None
@router.get('/{token}')
async def topup_status(token: str) -> Dict[str, Any]:
    # irreducible cflow, using cdg fallback
    try:
        return await licence_topup.status(token)
    except licence_topup.TopupError as e:
        raise _fail(e) from None