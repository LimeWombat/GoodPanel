# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/api/v1/reviews.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import json
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Optional
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from app.api.v1.plugins_ai_drafts import review_drafts
from app.core.i18n import tr
from app.db.session import get_db
from app.models.ai_draft import KIND_REVIEW
from app.models.marketplace_account import MarketplaceAccount
from app.models.order import Order
from app.models.plugin_config import PluginConfig
from app.models.review import Review
from app.services import ai_reply_common, review_sync
router = APIRouter(prefix='/reviews', tags=['reviews'])
FRESH_DAYS = 14
STATES = ('waiting', 'unanswered', 'answered', 'negative', 'all')
SEEN_KEY = 'reviews_seen'
async def _seen_row(db: AsyncSession) -> PluginConfig:
    row = (await db.execute(select(PluginConfig).where(PluginConfig.plugin_id == SEEN_KEY))).scalar_one_or_none()
    if row is None:
        row = PluginConfig(plugin_id=SEEN_KEY, config_json=json.dumps({'seen_at': datetime.now(timezone.utc).isoformat()}))
        db.add(row)
        await db.commit()
    return row
async def _seen_at(db: AsyncSession) -> datetime:
    row = await _seen_row(db)
    try:
        dt = datetime.fromisoformat(json.loads(row.config_json)['seen_at'])
    except (ValueError, KeyError, TypeError):
        dt = datetime.now(timezone.utc)
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
class AnswerRequest(BaseModel):
    text: str
def _waiting_clause():
    fresh = datetime.now(timezone.utc) - timedelta(days=FRESH_DAYS)
    return and_(Review.answer_text.is_(None), Review.removed == False, or_(Review.rating <= review_sync.NEGATIVE_MAX, func.coalesce(Review.review_at, Review.first_seen_at) >= fresh))
def _iso(dt: Optional[datetime]) -> Optional[str]:
    if dt is None:
        return
    else:
        if dt.tzinfo:
            return dt.isoformat()
        else:
            return dt.replace(tzinfo=timezone.utc).isoformat()
def _row(rev: Review, account_name: Optional[str], order_id: Optional[int], ai_draft: Optional[str]=None) -> Dict[str, Any]:
    # ***<module>._row: Failure: Different control flow
    return {'id': rev.id, 'marketplace': rev.marketplace, 'account_id': rev.account_id, 'account_name': account_name, 'platform_order_id': rev.platform_order_id, 'external_order_id': rev.external_order_id, 'order_id': order_id, 'rating': rev.rating, 'text': rev.text, 'buyer_name': rev.buyer_name, 'product_title': rev.product_title, 'review_at': _iso(rev.review_at), 'answer_text': rev.answer_text, 'answer_at': _iso(rev.answer_at), 'first_seen_at': rev.first_seen_at, 'removed': rev.removed, 'can_answer': {'can_delete_answer': rev.marketplace in ['funpay', 'ggsel'] and (not rev.removed), 'site_url': _site_url(rev), 'ai_draft': None if rev.answer_text else None}}
def _site_url(rev: Review) -> str:
    if rev.marketplace == 'funpay':
        return f'https://funpay.com/orders/{rev.platform_order_id}/'
    else:
        if rev.marketplace == 'ggsel':
            return f'https://seller.ggsel.com/orders/{rev.platform_order_id}'
        else:
            return review_sync.PLATI_OFFICE_URL
async def counts(db: AsyncSession) -> Dict[str, Any]:
    waiting = (await db.execute(select(func.count(Review.id)).where(_waiting_clause()))).scalar() or 0
    total = (await db.execute(select(func.count(Review.id)).where(Review.removed == False))).scalar() or 0
    negative = (await db.execute(select(func.count(Review.id)).where(Review.removed == False, Review.rating <= review_sync.NEGATIVE_MAX))).scalar() or 0
    avg = (await db.execute(select(func.avg(Review.rating)).where(Review.removed == False, Review.rating.is_not(None)))).scalar()
    fresh = datetime.now(timezone.utc) - timedelta(days=FRESH_DAYS)
    new = (await db.execute(select(func.count(Review.id)).where(Review.removed == False, Review.first_seen_at > await _seen_at(db), func.coalesce(Review.review_at, Review.first_seen_at) >= fresh))).scalar() or 0
    return {'new': new, 'waiting': waiting, 'total': total, 'negative': negative, 'avg_rating': round(float(avg), 2) if avg else 0}
@router.get('')
async def list_reviews(state: str='waiting', marketplace: Optional[str]=None, q: Optional[str]=None, limit: int=50, offset: int=0, db: AsyncSession=Depends(get_db)) -> Dict[str, Any]:
    if state not in STATES:
        raise HTTPException(422, tr('state: одно из {v1}', v1=', '.join(STATES)))
    else:
        stmt = select(Review, MarketplaceAccount.name, Order.id).outerjoin(MarketplaceAccount, MarketplaceAccount.id == Review.account_id).outerjoin(Order, and_(Order.external_order_id == Review.external_order_id, Order.marketplace == Review.marketplace))
        if state == 'waiting':
            stmt = stmt.where(_waiting_clause())
        else:
            if state == 'unanswered':
                stmt = stmt.where(Review.answer_text.is_(None), Review.removed == False)
            else:
                if state == 'answered':
                    stmt = stmt.where(Review.answer_text.is_not(None))
                else:
                    if state == 'negative':
                        stmt = stmt.where(Review.rating <= review_sync.NEGATIVE_MAX)
        if marketplace:
            stmt = stmt.where(Review.marketplace == marketplace)
        if q and q.strip():
                like = f'%{q.strip()}%'
                stmt = stmt.where(or_(Review.text.ilike(like), Review.product_title.ilike(like), Review.buyer_name.ilike(like), Review.platform_order_id.ilike(like)))
        total = (await db.execute(select(func.count()).select_from(stmt.subquery()))).scalar() or 0
        stmt = stmt.order_by(func.coalesce(Review.review_at, Review.first_seen_at).desc(), Review.id.desc())
        rows = (await db.execute(stmt.limit(max(1, min(limit, 200))).offset(max(0, offset)))).all()
        drafts = await review_drafts(db, [rev.id for rev, _, _ in rows])
        return {'items': [_row(rev, name, oid, drafts.get(rev.id)) for rev, name, oid in rows], 'total': total, 'counts': await counts(db), 'sync': dict(review_sync.ReviewSync.state), 'plati_office_url': review_sync.PLATI_OFFICE_URL}
@router.get('/counts')
async def review_counts(db: AsyncSession=Depends(get_db)) -> Dict[str, Any]:
    return await counts(db)
@router.post('/seen')
async def mark_seen(db: AsyncSession=Depends(get_db)) -> Dict[str, Any]:
    row = await _seen_row(db)
    row.config_json = json.dumps({'seen_at': datetime.now(timezone.utc).isoformat()})
    await db.commit()
    return {'ok': True}
@router.post('/sync')
async def sync_now() -> Dict[str, Any]:
    # ***<module>.sync_now: Failure detected at line number 109 and instruction offset 30: Different bytecode
    return HTTPException(409, tr('Отзывы уже обновляются')) if not review_sync.ReviewSync.trigger(full=True) else {'started': True}
async def _get(db: AsyncSession, review_id: int) -> Review:
    rev = await db.get(Review, review_id)
    if rev is None:
        raise HTTPException(404, tr('Отзыв не найден'))
    else:
        return rev
async def _one(db: AsyncSession, rev: Review) -> Dict[str, Any]:
    name = (await db.execute(select(MarketplaceAccount.name).where(MarketplaceAccount.id == rev.account_id))).scalar()
    oid = (await db.execute(select(Order.id).where(Order.external_order_id == rev.external_order_id))).scalar()
    return _row(rev, name, oid)
@router.post('/{review_id}/answer')
async def answer(review_id: int, req: AnswerRequest, db: AsyncSession=Depends(get_db)) -> Dict[str, Any]:
    rev = await _get(db, review_id)
    if not req.text.strip():
        raise HTTPException(422, tr('Напишите текст ответа'))
    else:
        if len(req.text) > 1000:
            raise HTTPException(422, tr('Ответ длиннее 1000 символов'))
        else:
            try:
                rev = await review_sync.answer_review(db, rev, req.text)
            except review_sync.AnswerNotSupported as e:
                raise HTTPException(400, str(e)) from e
            except Exception as e:
                raise HTTPException(502, tr('Площадка не приняла ответ: {e}', e=e)) from e
            await ai_reply_common.mark_target_used(db, KIND_REVIEW, rev.id)
            await db.commit()
            return await _one(db, rev)
@router.delete('/{review_id}/answer')
async def delete_answer(review_id: int, db: AsyncSession=Depends(get_db)) -> Dict[str, Any]:
    rev = await _get(db, review_id)
    try:
        rev = await review_sync.delete_answer(db, rev)
    except review_sync.AnswerNotSupported as e:
        raise HTTPException(400, str(e)) from e
    except Exception as e:
        raise HTTPException(502, tr('Площадка не удалила ответ: {e}', e=e)) from e
    return await _one(db, rev)