# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/api/v1/plugins_ai_models.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from __future__ import annotations
import os
from typing import List, Literal, Optional
from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.db.session import get_db
from app.models.chat import ChatSettingsModel
from app.schemas.chat import GEMINI_KEY_MASK
from app.services import gemini_models
router = APIRouter()
class GeminiModelsIn(BaseModel):
    api_key: Optional[str] = None
    plugin_slug: Optional[str] = None
class GeminiModelOut(BaseModel):
    id: str
    label: str
class GeminiModelsOut(BaseModel):
    status: Literal['ok', 'no_key', 'error']
    reason: Optional[gemini_models.GeminiReason] = None
    message: str = ''
    models: List[GeminiModelOut] = []
@router.post('/models', response_model=GeminiModelsOut)
async def list_gemini_models(body: GeminiModelsIn, db: AsyncSession=Depends(get_db)) -> GeminiModelsOut:
    from app.api.v1.plugins_ai import _get_row, _read_secret_key, _validate_slug
    key = (body.api_key or '').strip()
    if key.startswith(GEMINI_KEY_MASK):
        key = ''
    slug = _validate_slug(body.plugin_slug) if body.plugin_slug is not None else None
    if not key and slug:
            key = _read_secret_key(await _get_row(db, slug))
    if not key:
        chat_row = (await db.execute(select(ChatSettingsModel).limit(1))).scalar_one_or_none()
        key = (chat_row.gemini_api_key if chat_row else '') or ''
    if not key:
        key = os.getenv('GEMINI_API_KEY', '')
    return GeminiModelsOut(**await gemini_models.fetch_models(key))