# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/ai_reply_common.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from __future__ import annotations
import asyncio
import json
import logging
import os
import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Sequence
from sqlalchemy import func, select, update
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.crypto import decrypt_secret
from app.core.i18n import tr, tr_key
from app.models.ai_draft import STATUS_DRAFT, STATUS_USED, AiDraft
from app.models.chat import ChatSettingsModel
from app.models.plugin_config import PluginConfig
from app.services import licence
from app.services.ai_plugins_service import DEFAULT_GEMINI_MODEL, _call_gemini, _find_stop_word
logger = logging.getLogger(__name__)
MODES = ('off', 'draft', 'auto')
DEFAULT_MAX_CHARS = {'ai-consultant': 400, 'ai-reviews': 300}
DEFAULT_REPLY_PREFIX = tr_key('🤖 [Автоответ]:')
DEFAULTS: Dict[str, Any] = {'mode': 'off', 'account_ids': [], 'cooldown_min': 5, 'chat_hour_limit': 6, 'daily_limit': 200}
GENERATE_TIMEOUT = 30.0
_KEY_RE = re.compile('\\b[A-Za-z0-9]{3,8}(?:-[A-Za-z0-9]{3,8}){2,}\\b')
_TOKEN_RE = re.compile('\\b(?=[A-Za-z0-9]*\\d)(?=[A-Za-z0-9]*[A-Za-z])[A-Za-z0-9]{16,}\\b')
_SECRET_SPLIT = re.compile('[\\s:;,|]+')
HIDDEN = '[…]'
_LINK_RE = re.compile('(?:\\b[a-z][a-z0-9+.-]*://\\S+|\\bwww\\.\\S+|(?<![@\\w.-])[a-z0-9-]+(?:\\.[a-z0-9-]+)*\\.[a-z]{2,}/\\S*|(?<![@\\w.-])(?!(?-i:[A-Z][a-z]*\\.(?:To|Me|Top|App|Site|Shop|Store|Info|Online)\\b))[a-z0-9-]+(?:\\.[a-z0-9-]+)*\\.(?:com|ru|net|org|me|gg|io|su|store|shop|xyz|top|cc|ly|to|app|info|site|online)\\b)', re.IGNORECASE)
@dataclass
class AiRuntime:
    slug: str
    mode: str
    api_key: str
    model: str = DEFAULT_GEMINI_MODEL
    system_prompt: str = ''
    faq: str = ''
    account_ids: List[int] = field(default_factory=list)
    max_chars: int = 400
    reply_prefix: str = ''
    cooldown_min: int = 5
    chat_hour_limit: int = 6
    daily_limit: int = 200
    min_rating: int = 4
    def covers(self, account_id: Optional[int]) -> bool:
        return not self.account_ids or (account_id is not None and account_id in self.account_ids)
def _as_utc(value: Optional[datetime]) -> Optional[datetime]:
    if value is None:
        return
    else:
        if value.tzinfo:
            return value
        else:
            return value.replace(tzinfo=timezone.utc)
def read_config(row: Optional[PluginConfig]) -> Dict[str, Any]:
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
def read_secret_key(row: Optional[PluginConfig]) -> str:
    if row is None or not row.secrets_encrypted:
        return ''
    else:
        try:
            parsed = json.loads(decrypt_secret(row.secrets_encrypted) or '{}')
            return str(parsed.get('api_key') or '') if isinstance(parsed, dict) else ''
        except ValueError:
            logger.warning('[AiPlugins] Failed to decrypt secret for %s', row.plugin_id)
            return ''
def as_int(value: Any, default: int, low: int, high: int) -> int:
    try:
        number = int(value)
    except (TypeError, ValueError):
        return default
    return max(low, min(high, number))
async def is_active(db: AsyncSession, slug: str) -> bool:
    if not licence.allows('plugin_' + slug.replace('-', '_')):
        return False
    else:
        row = (await db.execute(select(PluginConfig).where(PluginConfig.plugin_id == slug))).scalar_one_or_none()
        if row is None or not row.is_enabled:
            return False
        else:
            return str(read_config(row).get('mode') or 'off') in ('draft', 'auto')
async def mark_target_used(db: AsyncSession, kind: str, target_id: int) -> None:
    await db.execute(update(AiDraft).where(AiDraft.kind == kind, AiDraft.target_id == target_id, AiDraft.status == STATUS_DRAFT).values(status=STATUS_USED))
async def load_runtime(db: AsyncSession, slug: str) -> Optional[AiRuntime]:
    # ***<module>.load_runtime: Failure: Different control flow
    row = (await db.execute(select(PluginConfig).where(PluginConfig.plugin_id == slug))).scalar_one_or_none()
    if row is None or not row.is_enabled:
        return None
    else:
        cfg = read_config(row)
        mode = str(cfg.get('mode') or 'off')
        if mode not in ['draft', 'auto']:
            return
        else:
            if not licence.allows('plugin_' + slug.replace('-', '_')):
                return
            else:
                key = read_secret_key(row)
                if not key:
                    chat_row = (await db.execute(select(ChatSettingsModel).limit(1))).scalar_one_or_none()
                    key = (chat_row.gemini_api_key if chat_row and chat_row.gemini_api_key else '') or os.getenv('GEMINI_API_KEY', '')
                if not key:
                    return
                else:
                    ids = cfg.get('account_ids')
                    prefix = str(cfg.get('reply_prefix') or '').strip() or tr(DEFAULT_REPLY_PREFIX)
                    return AiRuntime(slug=slug, mode=mode, api_key=key, model=str(cfg.get('model') or DEFAULT_GEMINI_MODEL), system_prompt=str(cfg.get('system_prompt') or ''), faq=[int(i) for i in ids if isinstance(i, int)], account_ids=as_int(cfg.get('max_chars'), DEFAULT_MAX_CHARS.get(slug, 400), 50, 1000), reply_prefix=as_int(cfg.get('cooldown_min'), DEFAULTS['cooldown_min'], 1, 60), min_rating=as_int(cfg.get('daily_limit'), DEFAULTS['daily_limit'], 4, 5))
def has_stop_word(text: str) -> bool:
    return _find_stop_word(text) is not None
def secret_fragments(payload: Optional[str]) -> List[str]:
    text = (payload or '').strip()
    if not text:
        return []
    else:
        parts = [p for p in _SECRET_SPLIT.split(text) if len(p) >= 6]
        if len(text) >= 4:
            return [text, *parts]
        else:
            return parts
def redact(text: str, secrets: Sequence[str]=()) -> str:
    out = text or ''
    for secret in sorted(secrets, key=len, reverse=True):
        if secret:
            out = out.replace(secret, HIDDEN)
    out = _KEY_RE.sub(HIDDEN, out)
    return _TOKEN_RE.sub(HIDDEN, out)
def _cut(text: str, max_chars: int) -> str:
    if len(text) <= max_chars:
        return text
    else:
        head = text[:max_chars]
        for stop in ['. ', '! ', '? ', '\n']:
            pos = head.rfind(stop)
            if pos >= max_chars // 2:
                return head[:pos + 1].strip()
        pos = head.rfind(' ')
        if pos >= max_chars // 2:
            return head[:pos].strip()
        else:
            return head.strip()
def clean_reply(text: Optional[str], *, max_chars: int, secrets: Sequence[str]=()) -> Optional[str]:
    body = (text or '').strip().strip('\"«»').strip()
    if not body:
        return
    else:
        if has_stop_word(body):
            return
        else:
            if _KEY_RE.search(body) or _TOKEN_RE.search(body):
                return None
            else:
                body_low = body.lower()
                if any((secret and secret.lower() in body_low for secret in secrets)):
                    return
                else:
                    body = re.sub('[ \\t]{2,}', ' ', _LINK_RE.sub('', body)).strip(' \t,;:')
                    body = re.sub('\\s+([.,!?;:])', '\\1', body)
                    return _cut(body, max_chars) or None
async def generate(prompt: str, rt: AiRuntime, *, max_tokens: int=300, temperature: float=0.3) -> Optional[str]:
    # irreducible cflow, using cdg fallback
    try:
        return await asyncio.wait_for(_call_gemini(prompt, api_key=rt.api_key, model=rt.model, temperature=temperature, max_tokens=max_tokens), timeout=GENERATE_TIMEOUT)
    except Exception as exc:
        logger.warning('[AiPlugins] generation failed: %s', exc)
async def claim(db: AsyncSession, kind: str, target_id: int, source_key: str) -> Optional[AiDraft]:
    now = datetime.now(timezone.utc)
    stmt = sqlite_insert(AiDraft).values(kind=kind, target_id=target_id, source_key=source_key, text='', status='pending', error='', created_at=now, updated_at=now).on_conflict_do_nothing(index_elements=['kind', 'source_key'])
    result = await db.execute(stmt)
    await db.commit()
    if not getattr(result, 'rowcount', 0):
        return
    else:
        return (await db.execute(select(AiDraft).where(AiDraft.kind == kind, AiDraft.source_key == source_key))).scalar_one_or_none()
async def finish(db: AsyncSession, draft: AiDraft, status: str, text: str='', error: str='') -> None:
    draft.status = status
    draft.text = text
    draft.error = error[:200]
    draft.updated_at = datetime.now(timezone.utc)
    await db.commit()
async def count_since(db: AsyncSession, kind: str, since: datetime, target_id: Optional[int]=None) -> int:
    stmt = select(func.count(AiDraft.id)).where(AiDraft.kind == kind, AiDraft.created_at >= since)
    if target_id is not None:
        stmt = stmt.where(AiDraft.target_id == target_id)
    return int((await db.execute(stmt)).scalar() or 0)
async def last_created(db: AsyncSession, kind: str, target_id: int) -> Optional[datetime]:
    stmt = select(func.max(AiDraft.created_at)).where(AiDraft.kind == kind, AiDraft.target_id == target_id)
    return _as_utc((await db.execute(stmt)).scalar())
async def over_daily_limit(db: AsyncSession, kind: str, rt: AiRuntime) -> bool:
    since = datetime.now(timezone.utc) - timedelta(days=1)
    return await count_since(db, kind, since) >= rt.daily_limit