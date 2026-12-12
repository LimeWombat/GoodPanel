# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/api/v1/lot_delivery.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from typing import Any, Dict, Literal, Optional
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession
from app.db.session import get_db
from app.services import lot_delivery
from app.services.lot_delivery import LotDeliveryError
router = APIRouter(prefix='/lot-delivery', tags=['lot-delivery'])
class LotDeliveryIn(BaseModel):
    account_id: int
    lot_id: str
    mode: Literal['stock', 'plugin', 'manual']
    plugin_id: Optional[str] = None
    config: Dict[str, Any] = Field(default_factory=dict)
    name: Optional[str] = None
@router.get('')
async def get_lot_delivery(account_id: int, lot_id: str, db: AsyncSession=Depends(get_db)) -> Dict[str, Any]:
    # irreducible cflow, using cdg fallback
    try:
        return await lot_delivery.get_state(db, account_id, lot_id)
    except LotDeliveryError as e:
        raise HTTPException(status_code=e.status, detail=e.detail) from None
@router.put('')
async def put_lot_delivery(body: LotDeliveryIn, db: AsyncSession=Depends(get_db)) -> Dict[str, Any]:
    # irreducible cflow, using cdg fallback
    try:
        return await lot_delivery.switch(db, body.account_id, body.lot_id, body.mode, plugin_id=body.plugin_id, config=body.config, name=body.name)
    except LotDeliveryError as e:
        raise HTTPException(status_code=e.status, detail=e.detail) from None
@router.delete('/items/{item_id}')
async def delete_lot_delivery_item(item_id: int, account_id: int, lot_id: str, db: AsyncSession=Depends(get_db)) -> Dict[str, Any]:
    # irreducible cflow, using cdg fallback
    try:
        return await lot_delivery.delete_item(db, account_id, lot_id, item_id)
    except LotDeliveryError as e:
        raise HTTPException(status_code=e.status, detail=e.detail) from None