# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/api/v1/onboarding.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from typing import Any, Dict, Optional
from fastapi import APIRouter, Body, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession
from app.db.session import get_db
from app.services import onboarding, onboarding_checklist
router = APIRouter(prefix='/onboarding', tags=['onboarding'])
class AccountCheckRequest(BaseModel):
    marketplace: str
    credentials: str
    seller_id: Optional[str] = None
class ManualSalesRequest(BaseModel):
    manual: bool = True
@router.get('')
async def get_status(db: AsyncSession=Depends(get_db)) -> Dict[str, Any]:
    return await onboarding.status(db)
@router.post('/check-account')
async def check_account(req: AccountCheckRequest) -> Dict[str, Any]:
    return await onboarding.check_marketplace(req.marketplace, req.credentials, req.seller_id)
@router.post('/finish')
async def finish(db: AsyncSession=Depends(get_db)) -> Dict[str, Any]:
    onboarding.mark('finished')
    return await onboarding.status(db)
@router.post('/reopen')
async def reopen(db: AsyncSession=Depends(get_db)) -> Dict[str, Any]:
    onboarding.mark('reopened')
    return await onboarding.status(db)
@router.post('/tour/done')
async def tour_done(db: AsyncSession=Depends(get_db)) -> Dict[str, Any]:
    onboarding.mark('tour')
    return await onboarding.status(db)
@router.post('/tour/reopen')
async def tour_reopen(db: AsyncSession=Depends(get_db)) -> Dict[str, Any]:
    onboarding.mark('tour_reopened')
    return await onboarding.status(db)
@router.post('/sections/{section}/seen')
async def section_seen(section: str, db: AsyncSession=Depends(get_db)) -> Dict[str, Any]:
    if not onboarding.mark_section(section):
        raise HTTPException(status_code=422, detail='Unknown section id')
    else:
        return await onboarding.status(db)
@router.get('/checklist')
async def get_checklist(db: AsyncSession=Depends(get_db)) -> Dict[str, Any]:
    return await onboarding_checklist.checklist(db)
@router.post('/checklist/manual-sales')
async def mark_manual_sales(req: Optional[ManualSalesRequest]=Body(default=None), db: AsyncSession=Depends(get_db)) -> Dict[str, Any]:
    event = 'manual_sales' if req is None or req.manual else 'manual_sales_reset'
    onboarding.mark(event)
    return await onboarding_checklist.checklist(db)
@router.post('/checklist/dismiss')
async def dismiss_checklist(db: AsyncSession=Depends(get_db)) -> Dict[str, Any]:
    onboarding.mark('checklist_dismissed')
    return await onboarding_checklist.checklist(db)
@router.post('/checklist/restore')
async def restore_checklist(db: AsyncSession=Depends(get_db)) -> Dict[str, Any]:
    onboarding.mark('checklist_restored')
    return await onboarding_checklist.checklist(db)