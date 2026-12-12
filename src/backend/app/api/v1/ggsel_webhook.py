# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/api/v1/ggsel_webhook.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from __future__ import annotations
from datetime import datetime, timezone
from typing import Any, Dict
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from app.core.config import settings
from app.core.env_file import persist_env_var
from app.core.i18n import tr
from app.services import ggsel_webhook_status, licence, plati_form, public_url_check
from app.services.chat_sync_service import ChatSyncService
from app.services.plati_chats import PLATI_CHAT_POLL_SECONDS
router = APIRouter()
WEBHOOK_PATH = '/webhooks/ggsel/debate-message'
PLATI_WEBHOOK_PREFIX = '/webhooks/plati/message'
class GgselWebhookUpdate(BaseModel):
    public_url: str = ''
    confirm: bool = False
def _build_status() -> Dict[str, Any]:
    edition = settings.EDITION
    editable = edition != 'windows'
    relay_base = licence.relay_url().strip().rstrip('/') if not editable else ''
    relay_active = bool(relay_base)
    public_url = (settings.PUBLIC_URL or '').strip().rstrip('/')
    base = relay_base if not editable else public_url
    api_prefix = settings.API_V1_STR.rstrip('/')
    webhook_url = f'{base}{api_prefix}{WEBHOOK_PATH}' if base else ''
    hooks = ChatSyncService._ggsel_webhooks
    polled = ChatSyncService._ggsel_poll.keys()
    by_account = ChatSyncService._ggsel_webhook_by_account
    with_webhook, polled_total = ggsel_webhook_status.coverage(polled, by_account)
    last_ts = hooks.get('last_at')
    last_iso = datetime.fromtimestamp(float(last_ts), tz=timezone.utc).isoformat() if last_ts is not None else None
    plati_tok = plati_form.endpoint_token('message')
    plati_hooks = plati_form.message_webhook_stats()
    plati_last_ts = plati_hooks.get('last_at')
    plati_last_iso = datetime.fromtimestamp(float(plati_last_ts), tz=timezone.utc).isoformat() if plati_last_ts is not None else None
    plati_webhook_url = f'{base}{api_prefix}{PLATI_WEBHOOK_PREFIX}/{plati_tok}' if base and plati_tok else ''
    return {'edition': edition, 'public_url': public_url, 'public_url_editable': editable, 'relay_active': relay_active, 'webhook_url': webhook_url, 'received_count': int(hooks.get('count') or 0), 'last_received_at': last_iso, 'ggsel_accounts_total': polled_total, 'ggsel_accounts_with_webhook': with_webhook, 'poll_interval_seconds': int(ggsel_webhook_status.fastest_poll_interval(polled, by_account)), 'plati_webhook_url': plati_webhook_url, 'plati_secret_configured': bool(plati_tok), 'plati_received_count': int(plati_hooks.get('count') or 0), 'plati_last_received_at': plati_last_iso, 'plati_poll_interval_seconds': int(PLATI_CHAT_POLL_SECONDS)}
@router.get('/ggsel/webhook')
async def get_ggsel_webhook_config() -> Dict[str, Any]:
    return _build_status()
@router.put('/ggsel/webhook')
async def update_ggsel_webhook_config(body: GgselWebhookUpdate) -> Dict[str, Any]:
    if settings.EDITION == 'windows':
        raise HTTPException(status_code=400, detail=tr('В Windows-версии адрес вебхука создаётся автоматически через релей Sellerist'))
    else:
        try:
            normalized = public_url_check.validate_format(body.public_url)
        except public_url_check.PublicUrlError as err:
            raise HTTPException(status_code=400, detail=str(err)) from err
        current = public_url_check.normalize(settings.PUBLIC_URL)
        if current and normalized != current and (not body.confirm):
            raise HTTPException(status_code=409, detail=tr('Адрес панели {current} уже попал в формы выдачи опубликованных лотов Plati и в ссылки бота. Новый адрес применится только к лотам, которые вы опубликуете после смены. Адреса вебхуков, вставленные вручную в кабинеты GGSel и Digiseller, остаются на старом домене: после смены вставьте в кабинеты новые. Подтвердите смену', current=current))
        else:
            if normalized != current:
                try:
                    await public_url_check.verify_reaches_this_panel(normalized)
                except public_url_check.PublicUrlError as err:
                    raise HTTPException(status_code=400, detail=str(err)) from err
            if persist_env_var('PUBLIC_URL', normalized) is False:
                raise HTTPException(status_code=500, detail=tr('Не удалось записать адрес в файл .env на сервере (нет прав на запись или нет места). Адрес не сохранён; проверьте права на файл .env'))
            else:
                settings.PUBLIC_URL = normalized
                return _build_status()