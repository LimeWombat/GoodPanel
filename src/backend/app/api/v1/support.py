# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/api/v1/support.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import logging
from typing import Any, Dict, List, Optional, Tuple
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.crypto import decrypt_secret
from app.core.i18n import tr
from app.db.session import get_db
from app.models.marketplace_account import MarketplaceAccount
from app.services import account_proxy, funpay_auto_confirm, funpay_support, ggsel_support, support_tickets
logger = logging.getLogger(__name__)
router = APIRouter(prefix='/support', tags=['support'])
class TicketCreate(BaseModel):
    text: str = Field(min_length=1, max_length=4000)
    page: str = Field(default='', max_length=200)
    attach: bool = True
class TicketMessage(BaseModel):
    text: str = Field(min_length=1, max_length=4000)
def _fail(e: support_tickets.SupportError) -> HTTPException:
    return HTTPException(status_code=400, detail=str(e))
@router.get('')
async def support_state() -> Dict[str, Any]:
    return support_tickets.available()
@router.get('/refresh')
async def support_refresh() -> Dict[str, Any]:
    return await support_tickets.refresh()
@router.get('/preview')
async def support_preview() -> Dict[str, Any]:
    return await support_tickets.preview()
@router.get('/tickets')
async def support_tickets_list() -> List[Dict[str, Any]]:
    # irreducible cflow, using cdg fallback
    try:
        return await support_tickets.list_tickets()
    except support_tickets.SupportError as e:
        raise _fail(e) from None
@router.post('/tickets')
async def support_create(req: TicketCreate) -> Dict[str, Any]:
    # irreducible cflow, using cdg fallback
    try:
        return await support_tickets.create(req.text, req.page, req.attach)
    except support_tickets.SupportError as e:
        raise _fail(e) from None
@router.post('/tickets/{ticket_id}/messages')
async def support_message(ticket_id: int, req: TicketMessage) -> Dict[str, Any]:
    # irreducible cflow, using cdg fallback
    try:
        return await support_tickets.add_message(ticket_id, req.text)
    except support_tickets.SupportError as e:
        raise _fail(e) from None
@router.post('/tickets/{ticket_id}/close')
async def support_close(ticket_id: int) -> Dict[str, Any]:
    # irreducible cflow, using cdg fallback
    try:
        return await support_tickets.close(ticket_id)
    except support_tickets.SupportError as e:
        raise _fail(e) from None
@router.get('/unread')
async def support_unread(db: AsyncSession=Depends(get_db)) -> Dict[str, Any]:
    sellerist = int(support_tickets.available().get('unread') or 0)
    ggsel = await ggsel_support.unread_count(db)
    return {'total': sellerist + ggsel, 'sellerist': sellerist, 'ggsel': ggsel}
async def _ggsel_account(db: AsyncSession, account_id: int) -> MarketplaceAccount:
    account = await db.get(MarketplaceAccount, account_id)
    if account is None or account.marketplace != 'ggsel':
        raise HTTPException(status_code=404, detail=tr('Аккаунт GGSel не найден'))
    else:
        return account
def _gg_fail(e: Exception) -> HTTPException:
    logger.warning('GGSel support call failed: %s', e)
    return HTTPException(status_code=502, detail=str(e) or tr('GGSel не ответил ({__name__})', __name__=type(e).__name__))
@router.get('/ggsel/accounts')
async def ggsel_support_accounts(db: AsyncSession=Depends(get_db)) -> List[Dict[str, Any]]:
    return [{'id': a.id, 'name': a.name, 'is_active': a.is_active} for a in await ggsel_support.accounts(db)]
@router.get('/ggsel/{account_id}/chats')
async def ggsel_support_chats(account_id: int, db: AsyncSession=Depends(get_db)) -> List[Dict[str, Any]]:
    account = await _ggsel_account(db, account_id)
    try:
        return await ggsel_support.chats(account)
    except Exception as e:
        raise _gg_fail(e) from None
@router.get('/ggsel/{account_id}/chats/{chat_id}/messages')
async def ggsel_support_messages(account_id: int, chat_id: int, db: AsyncSession=Depends(get_db)) -> List[Dict[str, Any]]:
    account = await _ggsel_account(db, account_id)
    try:
        return await ggsel_support.messages(account, chat_id)
    except Exception as e:
        raise _gg_fail(e) from None
@router.post('/ggsel/{account_id}/chats/{chat_id}/read')
async def ggsel_support_read(account_id: int, chat_id: int, db: AsyncSession=Depends(get_db)) -> Dict[str, Any]:
    # ***<module>.ggsel_support_read: Failure: Different control flow
    account = await _ggsel_account(db, account_id)
    try:
        await ggsel_support.mark_read(account, chat_id)
        return {'ok': True}
    except Exception as e:
        raise _gg_fail(e) from None
@router.post('/ggsel/{account_id}/chats/{chat_id}/messages')
async def ggsel_support_send(account_id: int, chat_id: int, req: TicketMessage, db: AsyncSession=Depends(get_db)) -> List[Dict[str, Any]]:
    account = await _ggsel_account(db, account_id)
    try:
        await ggsel_support.send(account, chat_id, req.text)
        return await ggsel_support.messages(account, chat_id)
    except Exception as e:
        raise _gg_fail(e) from None
class FunPayTicketCreate(BaseModel):
    category: str = Field(pattern='^\\d{1,3}$')
    values: Dict[str, str] = Field(default_factory=dict)
    text: str = Field(min_length=1, max_length=8000)
async def _funpay_account(db: AsyncSession, account_id: int) -> Tuple[int, str, Optional[str]]:
    account = await db.get(MarketplaceAccount, account_id)
    if account is None or account.marketplace != 'funpay':
        raise HTTPException(status_code=404, detail=tr('Аккаунт FunPay не найден'))
    else:
        key = (decrypt_secret(account.credentials_encrypted) or '').strip()
        if not key:
            raise HTTPException(status_code=400, detail=tr('У аккаунта нет golden_key'))
        else:
            return (account.id, key, await account_proxy.proxy_url(db, account))
def _fp_fail(e: Exception) -> HTTPException:
    if isinstance(e, funpay_support.FunPaySupportError):
        return HTTPException(status_code=400, detail=str(e))
    else:
        logger.warning('FunPay support call failed: %s', e)
        return HTTPException(status_code=502, detail=tr('Поддержка FunPay недоступна ({__name__}), попробуйте позже', __name__=type(e).__name__))
@router.get('/funpay/accounts')
async def funpay_support_accounts(db: AsyncSession=Depends(get_db)) -> List[Dict[str, Any]]:
    rows = (await db.execute(select(MarketplaceAccount).where(MarketplaceAccount.marketplace == 'funpay').order_by(MarketplaceAccount.id))).scalars().all()
    return [{'id': a.id, 'name': a.name, 'is_active': a.is_active} for a in rows]
@router.get('/funpay/{account_id}/tickets')
async def funpay_support_list(account_id: int, status: str='all', db: AsyncSession=Depends(get_db)) -> List[Dict[str, Any]]:
    acc = await _funpay_account(db, account_id)
    try:
        return await funpay_support.list_tickets(*acc, status=status)
    except Exception as e:
        raise _fp_fail(e) from None
@router.get('/funpay/{account_id}/tickets/{ticket_id}')
async def funpay_support_ticket(account_id: int, ticket_id: int, db: AsyncSession=Depends(get_db)) -> Dict[str, Any]:
    acc = await _funpay_account(db, account_id)
    try:
        return await funpay_support.get_ticket(*acc, ticket_id)
    except Exception as e:
        raise _fp_fail(e) from None
@router.get('/funpay/{account_id}/form/{category}')
async def funpay_support_form(account_id: int, category: int, db: AsyncSession=Depends(get_db)) -> Dict[str, Any]:
    acc = await _funpay_account(db, account_id)
    try:
        return await funpay_support.get_form(*acc, str(category))
    except Exception as e:
        raise _fp_fail(e) from None
@router.post('/funpay/{account_id}/tickets')
async def funpay_support_create(account_id: int, req: FunPayTicketCreate, db: AsyncSession=Depends(get_db)) -> Dict[str, Any]:
    acc = await _funpay_account(db, account_id)
    try:
        return await funpay_support.create(*acc, req.category, req.values, req.text)
    except Exception as e:
        raise _fp_fail(e) from None
@router.post('/funpay/{account_id}/tickets/{ticket_id}/messages')
async def funpay_support_reply(account_id: int, ticket_id: int, req: TicketMessage, db: AsyncSession=Depends(get_db)) -> Dict[str, Any]:
    acc = await _funpay_account(db, account_id)
    try:
        return await funpay_support.reply(*acc, ticket_id, req.text)
    except Exception as e:
        raise _fp_fail(e) from None
@router.post('/funpay/{account_id}/tickets/{ticket_id}/close')
async def funpay_support_close(account_id: int, ticket_id: int, db: AsyncSession=Depends(get_db)) -> Dict[str, Any]:
    acc = await _funpay_account(db, account_id)
    try:
        return await funpay_support.close(*acc, ticket_id)
    except Exception as e:
        raise _fp_fail(e) from None
@router.get('/funpay/auto-confirm')
async def funpay_auto_confirm_status() -> Dict[str, Any]:
    return funpay_auto_confirm.status()
@router.get('/funpay/{account_id}/auto-confirm/plan')
async def funpay_auto_confirm_plan(account_id: int) -> Dict[str, Any]:
    # irreducible cflow, using cdg fallback
    try:
        return await funpay_auto_confirm.plan(account_id)
    except Exception as e:
        raise _fp_fail(e) from None
class AutoConfirmSend(BaseModel):
    include_ambiguous: bool = True
@router.post('/funpay/{account_id}/auto-confirm/send')
async def funpay_auto_confirm_send(account_id: int, req: AutoConfirmSend) -> Dict[str, Any]:
    # irreducible cflow, using cdg fallback
    try:
        return await funpay_auto_confirm.send(account_id, include_ambiguous=req.include_ambiguous)
    except Exception as e:
        raise _fp_fail(e) from None