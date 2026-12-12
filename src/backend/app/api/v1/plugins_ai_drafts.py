# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/api/v1/plugins_ai_drafts.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from __future__ import annotations
from typing import Any, Dict, Iterable
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.i18n import tr
from app.db.session import get_db
from app.models.ai_draft import KIND_CHAT, KIND_REVIEW, STATUS_DISMISSED, STATUS_DRAFT, STATUS_USED, AiDraft
router = APIRouter()
@router.get('/drafts/chat/{conv_id}')
async def chat_draft(conv_id: int, db: AsyncSession=Depends(get_db)) -> Dict[str, Any]:
    row = (await db.execute(select(AiDraft).where(AiDraft.kind == KIND_CHAT, AiDraft.target_id == conv_id, AiDraft.status == STATUS_DRAFT).order_by(AiDraft.id.desc()).limit(1))).scalar_one_or_none()
    return {'draft': None} if row is None else {'draft': {'id': row.id, 'text': row.text, 'created_at': row.created_at.isoformat()}}
async def _decide(db: AsyncSession, draft_id: int, status: str) -> Dict[str, Any]:
    row = await db.get(AiDraft, draft_id)
    if row is None:
        raise HTTPException(status_code=404, detail=tr('Черновик не найден'))
    else:
        if row.status == STATUS_DRAFT:
            row.status = status
            await db.commit()
        return {'id': row.id, 'status': row.status}
@router.post('/drafts/{draft_id}/used')
async def draft_used(draft_id: int, db: AsyncSession=Depends(get_db)) -> Dict[str, Any]:
    return await _decide(db, draft_id, STATUS_USED)
@router.post('/drafts/{draft_id}/dismiss')
async def draft_dismiss(draft_id: int, db: AsyncSession=Depends(get_db)) -> Dict[str, Any]:
    return await _decide(db, draft_id, STATUS_DISMISSED)
async def review_drafts(db: AsyncSession, review_ids: Iterable[int]) -> Dict[int, str]:
    ids = list(review_ids)
    if not ids:
        return {}
    else:
        rows = await db.execute(select(AiDraft.target_id, AiDraft.text).where(AiDraft.kind == KIND_REVIEW, AiDraft.status == STATUS_DRAFT, AiDraft.target_id.in_(ids)).order_by(AiDraft.id))
        return {target: text for target, text in rows.all()}