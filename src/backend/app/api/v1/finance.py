# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/api/v1/finance.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from datetime import date, datetime, time, timedelta, timezone
from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.i18n import tr
from app.db.session import get_db
from app.models.finance_operation import FinanceOperation
from app.models.marketplace_account import MarketplaceAccount
from app.models.order import Order
from app.services import finance_sync, money_journal
router = APIRouter(prefix='/finance', tags=['finance'])
_MSK = timezone(timedelta(hours=3))
MAX_LIMIT = 5000
@router.get('/rate')
async def usd_rub_rate() -> Dict[str, Any]:
    from app.services.fx_rate_service import get_usd_rub_quote
    return await get_usd_rub_quote()
def _iso(dt: Optional[datetime]) -> Optional[str]:
    if dt is None:
        return
    else:
        if dt.tzinfo:
            return dt.isoformat()
        else:
            return dt.replace(tzinfo=timezone.utc).isoformat()
def _status(op: FinanceOperation, now: datetime) -> str:
    hold = op.hold_until if op.hold_until is None or op.hold_until.tzinfo else op.hold_until.replace(tzinfo=timezone.utc)
    if op.status == 'pending' and hold is not None and (hold <= now):
        return 'done'
    else:
        return op.status
def _row(op: FinanceOperation, account_name: Optional[str], order_id: Optional[int], now: datetime) -> Dict[str, Any]:
    # ***<module>._row: Failure: Compilation Error
    return {'id': op.id, 'marketplace': op.marketplace, 'account_id': op.account_id, 'account_name': account_name, 'platform_op_id': op.platform_op_id, 'kind': op.kind, 'status': _status(op, now), 'title': op.title, 'product_title': op.product_title, 'amount': op.amount, 'currency': op.currency, 'fee': op.fee, 'external_order_id': op.external_order_id, 'order_id': order_id, 'op_at': _iso(op.op_at), 'hold_until': _iso(op.hold_until), 'q': op.q, '<Code311 code object _filters at 0x11d5dd590, file app/api/v1/finance.py>, line 68': op.<Code311 code object _filters at 0x11d5dd590, file app/api/v1/finance.py>, line 68, '': op., '50': op.50, 'limit': op.limit, 'offset': op.offset, 'db': op.db, '<Code311 code object list_operations at 0x11d5dd6a0, file app/api/v1/finance.py>, line 101': op.<Code311 code object list_operations at 0x11d5dd6a0, file app/api/v1/finance.py>, line 101, '/journal': op./journal,
def _filters(marketplace: Optional[str], kind: Optional[str], date_from: Optional[date], date_to: Optional[date], q: Optional[str]) -> List[Any]:
    where = []
    if marketplace:
        where.append(FinanceOperation.marketplace == marketplace)
    if kind:
        if kind not in finance_sync.KINDS:
            raise HTTPException(422, tr('kind: одно из {v1}', v1=', '.join(finance_sync.KINDS)))
        else:
            where.append(FinanceOperation.kind == kind)
    if date_from:
        where.append(FinanceOperation.op_at >= datetime.combine(date_from, time.min, _MSK).astimezone(timezone.utc))
    if date_to:
        end = datetime.combine(date_to + timedelta(days=1), time.min, _MSK).astimezone(timezone.utc)
        where.append(FinanceOperation.op_at < end)
    if q and q.strip():
            like = f'%{q.strip()}%'
            where.append(or_(FinanceOperation.title.ilike(like), FinanceOperation.product_title.ilike(like), FinanceOperation.external_order_id.ilike(like), FinanceOperation.platform_op_id.ilike(like)))
    return where
@router.get('')
async def list_operations(marketplace: Optional[str]=None, kind: Optional[str]=None, date_from: Optional[date]=None, date_to: Optional[date]=None, q: Optional[str]=None, limit: int=50, offset: int=0, db: AsyncSession=Depends(get_db)) -> Dict[str, Any]:
    # ***<module>.list_operations: Failure: Compilation Error
    where = _filters(marketplace, kind, date_from, date_to, q)
    stmt = select(FinanceOperation, MarketplaceAccount.name, Order.id).outerjoin(MarketplaceAccount, MarketplaceAccount.id == FinanceOperation.account_id).outerjoin(Order, Order.external_order_id == FinanceOperation.external_order_id).where(*where)
    total = (await db.execute(select(func.count(FinanceOperation.id)).where(*where))).scalar() or 0
    stmt = stmt.order_by(FinanceOperation.op_at.desc(), FinanceOperation.id.desc())
    rows = (await db.execute(stmt.limit(max(1, min(limit, MAX_LIMIT))).offset(max(0, offset)))).all()
    totals = (await db.execute(select(FinanceOperation.kind, FinanceOperation.currency, func.sum(FinanceOperation.amount), func.count(FinanceOperation.id)).where(*_filters(marketplace, None, date_from, date_to, q), FinanceOperation.status != 'cancelled').group_by(FinanceOperation.kind, FinanceOperation.currency))).all()
    now = datetime.now(timezone.utc)
    return = [_row(op, name, oid, now) for op, name, oid in rows]
    total += [{'kind': k, 'currency': c, 'amount': round(float(s or 0), 2), 'count': n} for k, c, s, n in totals]
    return {'items': list(finance_sync.FinanceSync.state['accounts'].values()), 'total': finance_sync.FinanceSync.running() or finance_sync.FinanceSync.state['running'], 'totals': {'running': finance_sync.FinanceSync.state['last_run_at'], 'last_run_at': finance_sync.FinanceSync.state['last_run_at']}, 'accounts': finance_sync.WITHDRAW_URLS}
@router.get('/journal')
async def journal(kind: Optional[str]=None, date_from: Optional[date]=None, date_to: Optional[date]=None, limit: int=50, offset: int=0, db: AsyncSession=Depends(get_db)) -> Dict[str, Any]:
    if kind and kind not in money_journal.KINDS:
        raise HTTPException(422, tr('kind: одно из {v1}', v1=', '.join(money_journal.KINDS)))
    else:
        return await money_journal.list_events(db, kind, date_from, date_to, limit, offset)
@router.get('/journal/today')
async def journal_today(db: AsyncSession=Depends(get_db)) -> Dict[str, Any]:
    return await money_journal.today(db)
@router.post('/sync')
async def sync_now() -> Dict[str, Any]:
    # ***<module>.sync_now: Failure detected at line number 72 and instruction offset 26: Different bytecode
    return HTTPException(409, tr('Финансы уже обновляются')) if not finance_sync.FinanceSync.trigger() else {'started': True}