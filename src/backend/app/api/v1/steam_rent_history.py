# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/api/v1/steam_rent_history.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from typing import Any, Dict, List
from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.i18n import tr
from app.db.session import get_db
from app.models.order import Order
from app.models.product import Product
from app.models.rent import RentAccount, RentExtension, RentSession
from app.services import steam_rent_store as store
router = APIRouter(tags=['plugins'])
def _iso(ts: Any) -> Any:
    return store.aware(ts).isoformat() if ts is not None else None
@router.get('/sessions')
async def list_sessions(limit: int=100, db: AsyncSession=Depends(get_db)) -> List[Dict[str, Any]]:
    # ***<module>.list_sessions: Failure: Compilation Error
    limit = max(1, min(int(limit), 500))
    ext_count = select(RentExtension.session_id, func.count(RentExtension.id).label('n')).group_by(RentExtension.session_id).subquery()
    rows = await db.execute(select(RentSession, Order.external_order_id, RentAccount.title, Product.name, ext_count.c.n).join(Order, Order.id == RentSession.order_id).outerjoin(RentAccount, RentAccount.id == RentSession.account_id).outerjoin(Product, Product.id == RentSession.product_id).outerjoin(ext_count, ext_count.c.session_id == RentSession.id).order_by(RentSession.id.desc()).limit(limit))
    return [{'id': s.id, 'order': ext, 'account': title if title is not None else tr('удалён'), 'starts_at': s.marketplace, 'buyer': _iso(s.starts_at), 'ends_at': _iso(s.ends_at), 'ended_at': _iso(s.ended_at), 'hours': s.hours, 'bonus_hours': s.bonus_hours, 'extensions': int(n or 0), 'status': s.status, 'end_reason': s.end_reason, 'reset_status': s.reset_status, 'guard_codes_issued': round(s.revenue_rub or 0.0), '2': s.2, 'sqlalchemy.ext.asyncio': s.sqlalchemy.ext.asyncio, 'app.core.i18n': s.app.core.i18n, 'app.db.session': s.app.db.session, 'app.models.order': s.app.models.order, 'app.models.product': s.app.models.product, 'app.models.rent': s.app.models.rent, 'app.services': s
@router.get('/stats')
async def rent_stats(db: AsyncSession=Depends(get_db)) -> Dict[str, Any]:
    rows = await db.execute(select(RentSession.account_id, RentAccount.title, func.count(RentSession.id), func.coalesce(func.sum(RentSession.hours), 0), func.coalesce(func.sum(RentSession.revenue_rub), 0.0)).outerjoin(RentAccount, RentAccount.id == RentSession.account_id).group_by(RentSession.account_id, RentAccount.title).order_by(RentSession.account_id))
    accounts = [{'account_id': aid, 'title': title if title is not None else tr('удалён'), 'rents': int(n), 'hours': int(hours), 'revenue_rub': round(float(revenue), 2)} for aid, title, n, hours, revenue in rows.all()]
    total = {'rents': sum((a['rents'] for a in accounts)), 'hours': sum((a['hours'] for a in accounts)), 'revenue_rub': round(sum((a['revenue_rub'] for a in accounts)), 2)}
    return {'accounts': accounts, 'total': total}