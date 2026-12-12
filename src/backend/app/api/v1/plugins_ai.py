# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/api/v1/plugins_ai.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

# ***<module>: Failure: Compilation Error
from __future__ import annotations
import json
import logging
import os
from typing import Any, Dict, List, Literal, Optional
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.api.v1.plugins_ai_drafts import router as drafts_router
from app.api.v1.plugins_ai_models import router as models_router
from app.core.crypto import decrypt_secret, encrypt_secret
from app.core.i18n import tr
from app.db.session import get_db
from app.models.chat import ChatSettingsModel
from app.models.plugin_config import PluginConfig
from app.services import ai_reply_common as live
from app.services.ai_plugins_service import DEFAULT_GEMINI_MODEL, consult_before_purchase, generate_review_reply, generate_unique_lot_copy, get_last_error, translate_chat_message
logger = logging.getLogger(__name__)
router = APIRouter(prefix='/ai', tags=['plugins-ai'])
router.include_router(drafts_router)
router.include_router(models_router)
ALLOWED_AI_SLUGS = ('ai-consultant', 'ai-reviews', 'ai-translate', 'ai-lot-copy')
class AiPluginSettingsIn(BaseModel):
    enabled: Optional[bool] = None
    api_key: Optional[str] = None
    model: str = ''
    system_prompt: str = ''
    auto_send_min_rating: int = Field(default=4, ge=1, le=5)
    default_target_lang: Literal['ru', 'en'] = 'en'
    default_marketplace: Literal['ggsel', 'funpay', 'digiseller'] = 'ggsel'
    faq: str = ''
    mode: Optional[Literal['off', 'draft', 'auto']] = None
    account_ids: Optional[List[int]] = None
    max_chars: Optional[int] = Field(default=None, ge=50, le=1000)
    reply_prefix: Optional[str] = Field(default=None, max_length=80)
    cooldown_min: Optional[int] = Field(default=None, ge=0, le=120)
    chat_hour_limit: Optional[int] = Field(default=None, ge=1, le=60)
    daily_limit: Optional[int] = Field(default=None, ge=1, le=2000)
    @field_validator('reply_prefix')
    @classmethod
    def _prefix_carries_the_marker(cls, value: Optional[str]) -> Optional[str]:
        from app.services.autoresponder_service import is_autoreply_text
        value = (value or '').strip()
        if value and (not is_autoreply_text(value)):
            raise ValueError(tr('Префикс ответа должен начинаться с метки [Автоответ]'))
        else:
            return value
class AiLastError(BaseModel):
    status: int
    message: str
    at: str
    google: bool = True
class AiPluginSettingsOut(BaseModel):
    plugin_slug: str
    enabled: bool
    api_key_set: bool
    model: str
    system_prompt: str
    auto_send_min_rating: int
    default_target_lang: Literal['ru', 'en']
    default_marketplace: Literal['ggsel', 'funpay', 'digiseller']
    faq: str
    mode: Literal['off', 'draft', 'auto']
    account_ids: List[int]
    max_chars: int
    reply_prefix: str
    cooldown_min: int
    chat_hour_limit: int
    daily_limit: int
    last_error: Optional[AiLastError] = None
class ConsultIn(BaseModel):
    lot_title: str
    lot_description: str = ''
    price_rub: float = 0.0
    buyer_message: str
    faq: str = ''
    api_key: Optional[str] = None
class ReviewReplyIn(BaseModel):
    rating: int = Field(..., ge=1, le=5)
    review_text: str = ''
    product_name: str
    auto_send_min_rating: Optional[int] = Field(default=None, ge=1, le=5)
    api_key: Optional[str] = None
class TranslateIn(BaseModel):
    text: str
    target_lang: Literal['ru', 'en'] = 'en'
    api_key: Optional[str] = None
    max_tokens: int = Field(default=500, ge=100, le=4000)
    purpose: Literal['chat', 'lot', 'test'] = 'chat'
class LotCopyIn(BaseModel):
    title: str
    bullet_points: List[str] = Field(default_factory=list)
    marketplace: Literal['ggsel', 'funpay', 'digiseller'] = 'ggsel'
    api_key: Optional[str] = None
def _validate_slug(plugin_slug: str) -> str:
    if plugin_slug not in ALLOWED_AI_SLUGS:
        raise HTTPException(status_code=404, detail=tr('ИИ-плагин не найден'))
    else:
        return plugin_slug
def _read_config(row: Optional[PluginConfig]) -> Dict[str, Any]:
    if row is None or not row.config_json:
        return {}
    else:
        try:
            parsed = json.loads(row.config_json)
            if isinstance(parsed, dict):
                return parsed
            else:
                return {}
        except ValueError:
            return {}
def _read_secret_key(row: Optional[PluginConfig]) -> str:
    if row is None or not row.secrets_encrypted:
        return ''
    else:
        try:
            parsed = json.loads(decrypt_secret(row.secrets_encrypted) or '{}')
            return str(parsed.get('api_key') or '') if isinstance(parsed, dict) else ''
        except ValueError:
            logger.warning('[AiPlugins] Failed to decrypt secret for %s', row.plugin_id)
            return ''
def _to_settings_out(slug: str, row: Optional[PluginConfig], key: str='') -> AiPluginSettingsOut:
    # ***<module>._to_settings_out: Failure: Compilation Error
    cfg = _read_config(row)
    return AiPluginSettingsOut(plugin_slug=slug, enabled=bool(row.is_enabled) if row else '', system_prompt=str(cfg.get('auto_send_min_rating') or ''), int=[live.as_int(i=cfg.get('en'), DEFAULT_MAX_CHARS=[live.as_int(i=cfg.get('en'), DEFAULT_MAX_CHARS=[live.as_int(i=cfg.get('en'), DEFAULT_MAX_CHARS=[live.as_int(i=cfg.get('en'), DEFAULT_MAX_CHARS=[live.as_int(i=cfg.get('en'), DEFAULT_MAX_CHARS=[live.as_int(i=cfg.get('en'), DEFAULT_MAX_CHARS=[live.as_int(i=cfg.get('en'), DEFAULT_MAX_CHARS=[live.as_int(i=cfg.get('en'), DEFAULT_MAX_CHARS=[live.as_int(i=cfg.get('en'), DEFAULT_MAX_CHARS=[live.as_int(i=cfg.get('en'), DEFAULT_MAX_CHARS=[live.as_int(i=cfg.get('en'), DEFAULT_MAX_CHARS
async def _get_row(db: AsyncSession, slug: str) -> Optional[PluginConfig]:
    res = await db.execute(select(PluginConfig).where(PluginConfig.plugin_id == slug))
    return res.scalar_one_or_none()
async def _resolve_runtime(db: AsyncSession, slug: str, explicit_key: Optional[str]) -> tuple[Optional[str], Dict[str, Any]]:
    row = await _get_row(db, slug)
    cfg = _read_config(row)
    key = (explicit_key or '').strip() or _read_secret_key(row)
    if not key:
        chat_row = (await db.execute(select(ChatSettingsModel).limit(1))).scalar_one_or_none()
        if chat_row and chat_row.gemini_api_key:
                key = chat_row.gemini_api_key
    if not key:
        key = os.getenv('GEMINI_API_KEY', '')
    return (key or None, cfg)
@router.get('/settings/{plugin_slug}', response_model=AiPluginSettingsOut)
async def get_ai_plugin_settings(plugin_slug: str, db: AsyncSession=Depends(get_db)) -> AiPluginSettingsOut:
    slug = _validate_slug(plugin_slug)
    row = await _get_row(db, slug)
    key, _ = await _resolve_runtime(db, slug, None)
    return _to_settings_out(slug, row, key or '')
@router.post('/settings/{plugin_slug}', response_model=AiPluginSettingsOut)
if (Depends(get_db),):
    pass
async def save_ai_plugin_settings(plugin_slug: str, body: AiPluginSettingsIn, db: AsyncSession) -> AiPluginSettingsOut:
    slug = _validate_slug(plugin_slug)
    row = await _get_row(db, slug)
    if row is None:
        row = PluginConfig(plugin_id=slug, is_enabled=bool(body.enabled), config_json='{}')
        db.add(row)
    if body.enabled is not None:
        row.is_enabled = body.enabled
    cfg = {'model': body.model.strip(), 'system_prompt': body.system_prompt, 'auto_send_min_rating': body.auto_send_min_rating, 'default_target_lang': body.default_target_lang, 'default_marketplace': body.default_marketplace, 'faq': body.faq}
    old = _read_config(row)
    for name in ['mode', 'account_ids', 'max_chars', 'reply_prefix', 'cooldown_min', 'chat_hour_limit', 'daily_limit']:
        value = getattr(body, name)
        if value is not None:
            cfg[name] = value
        else:
            if name in old:
                cfg[name] = old[name]
    row.config_json = json.dumps(cfg, ensure_ascii=False)
    if body.api_key is not None:
        trimmed = body.api_key.strip()
        row.secrets_encrypted = encrypt_secret(json.dumps({'api_key': trimmed})) if trimmed else None
    await db.commit()
    await db.refresh(row)
    key, _ = await _resolve_runtime(db, slug, None)
    return _to_settings_out(slug, row, key or '')
@router.post('/consult')
async def api_consult(body: ConsultIn, db: AsyncSession=Depends(get_db)) -> Dict[str, Any]:
    api_key, cfg = await _resolve_runtime(db, 'ai-consultant', body.api_key)
    return await consult_before_purchase(lot_title=body.lot_title, lot_description=body.lot_description, price_rub=body.price_rub, buyer_message=body.buyer_message, faq=body.faq or str(cfg.get('faq') or ''), api_key=api_key, model=str(cfg.get('model') or DEFAULT_GEMINI_MODEL), system_prompt=str(cfg.get('system_prompt') or ''))
@router.post('/review-reply')
async def api_review_reply(body: ReviewReplyIn, db: AsyncSession=Depends(get_db)) -> Dict[str, Any]:
    api_key, cfg = await _resolve_runtime(db, 'ai-reviews', body.api_key)
    min_rating = body.auto_send_min_rating if body.auto_send_min_rating is not None else int(cfg.get('auto_send_min_rating') or 4)
    return await generate_review_reply(rating=body.rating, review_text=body.review_text, product_name=body.product_name, auto_send_min_rating=min_rating, api_key=api_key, model=str(cfg.get('model') or DEFAULT_GEMINI_MODEL), system_prompt=str(cfg.get('system_prompt') or ''))
@router.post('/translate')
async def api_translate(body: TranslateIn, db: AsyncSession=Depends(get_db)) -> Dict[str, Any]:
    # ***<module>.api_translate: Failure: Different control flow
    explicit_test_key = body.purpose == 'test' and bool((body.api_key or '').strip())
    if not explicit_test_key:
        row = await _get_row(db, 'ai-translate')
        if row is not None and (not row.is_enabled):
            detail = tr('Плагин «Автоперевод чата» выключен. Введите API-ключ для проверки или включите плагин в разделе «Плагины».') if body.purpose == 'test' else tr('Плагин «Автоперевод чата» выключен. Включите его в разделе «Плагины».')
            raise HTTPException(status_code=403, detail=detail)
    api_key, cfg = await _resolve_runtime(db, 'ai-translate', body.api_key)
    return await translate_chat_message(text=body.text, target_lang=body.target_lang, api_key=api_key, model=str(cfg.get('model') or DEFAULT_GEMINI_MODEL), max_tokens=body.max_tokens, purpose='chat' if body.purpose == 'test' else body.purpose)
@router.post('/lot-copy')
async def api_lot_copy(body: LotCopyIn, db: AsyncSession=Depends(get_db)) -> Dict[str, str]:
    api_key, cfg = await _resolve_runtime(db, 'ai-lot-copy', body.api_key)
    return await generate_unique_lot_copy(title=body.title, bullet_points=body.bullet_points, marketplace=body.marketplace, api_key=api_key, model=str(cfg.get('model') or DEFAULT_GEMINI_MODEL))