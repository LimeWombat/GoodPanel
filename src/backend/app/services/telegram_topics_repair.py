# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/telegram_topics_repair.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from __future__ import annotations
import logging
from typing import Any, Callable, Dict, List, Optional, Tuple
import httpx
from fastapi import HTTPException
from app.core.config import settings
from app.core.i18n import tr
from app.core.service_health import mask_secrets
from app.core.shared_transport import get_shared_client
from app.services import telegram_http
logger = logging.getLogger(__name__)
def is_topic_unchanged(status_code: int, body: str) -> bool:
    low = (body or '').lower()
    return status_code == 200 or any((s in low for s in ['topic_not_modified', 'not modified', 'nothing was changed']))
def is_missing_thread_error(status_code: int, body: str) -> bool:
    low = (body or '').lower()
    return status_code == 400 and any((s in low for s in ['message thread not found', 'thread_not_found', 'topic_id_invalid', 'topic_deleted', 'topic not found']))
def is_thread_error(status_code: int, body: str) -> bool:
    low = (body or '').lower()
    return is_missing_thread_error(status_code, body) or (status_code == 400 and 'topic_closed' in low)
def normalize_command(text: str) -> str:
    raw = (text or '').strip()
    if not raw.startswith('/'):
        return raw
    else:
        cmd = raw.split(None, 1)[0]
        if '@' in cmd:
            cmd = cmd.split('@', 1)[0]
        return cmd.lower()
async def send_bot_message(token: str, client: httpx.AsyncClient, chat_id: int | str, text: str, reply_markup: Optional[Dict[str, Any]], reply_threads: Dict[str, Optional[int]]) -> Optional[int]:
    # irreducible cflow, using cdg fallback
    # ***<module>.send_bot_message: Failure: Compilation Error
    payload = {'chat_id': chat_id, 'text': text, 'parse_mode': 'HTML', 'disable_web_page_preview': True}
    if reply_markup:
        payload['reply_markup'] = reply_markup
    thread_id = reply_threads.get(str(chat_id))
    if thread_id:
        payload['message_thread_id'] = thread_id
        resp = await telegram_http.post(token, 'sendMessage', payload, direct=client)
        if resp.status_code == 400 and 'message_thread_id' in payload and is_thread_error(resp.status_code, resp.text):
                    logger.warning(f"[TelegramBot] Topic {payload['message_thread_id']} rejected ({mask_secrets((resp.text or '')[:200])}); sending without message_thread_id")
                    payload.pop('message_thread_id', None)
                    reply_threads.pop(str(chat_id), None)
                    resp = await telegram_http.post(token, 'sendMessage', payload, direct=client)
        if resp.status_code == 200:
            data = resp.json()
            raw_mid = data.get('result', {}).get('message_id')
            return int(raw_mid) if isinstance(raw_mid, int) else None
            logger.warning(f'[TelegramBot] sendMessage failed ({resp.status_code}): {mask_secrets(resp.text)}')
                    except Exception as e:
                            logger.error(f'[TelegramBot] Error in _send_message: {type(e).__name__}', exc_info=True)
async def repair_and_ensure_topics() -> Tuple[bool, str]:
    from app.core.env_file import persist_env_var
    from app.services.telegram_notifier import TOPIC_NAMES, TOPIC_SETTINGS, TelegramNotifier, topic_name
    tok, cid = TelegramNotifier.get_credentials()
    if not tok or not cid:
        return (False, tr('Бот или chat id не настроены'))
    else:
        cleared = []
        synced_existing = []
        existing = [(t, thread) for t in TOPIC_NAMES if (thread := TelegramNotifier.thread_for(t))]
        last_net_err = None
        for topic, thread in existing:
            label = topic_name(topic)
            payload = {'chat_id': cid, 'message_thread_id': thread, 'name': label}
            try:
                resp = await telegram_http.post(tok, 'editForumTopic', payload, direct=get_shared_client())
            except Exception as e:
                last_net_err = e
                logger.warning(f'[TelegramNotifier] editForumTopic failed: {type(e).__name__}', exc_info=True)
            else:
                if is_topic_unchanged(resp.status_code, resp.text):
                    synced_existing.append(label)
                else:
                    if is_missing_thread_error(resp.status_code, resp.text):
                        key = TOPIC_SETTINGS[topic]
                        setattr(settings, key, '')
                        persist_env_var(key, '')
                        cleared.append(topic)
                        logger.info(f'[TelegramNotifier] Cleared dead topic {topic} (thread {thread})')
                    else:
                        logger.info(f"[TelegramNotifier] editForumTopic refused: HTTP {resp.status_code} {(resp.text or '')[:200]}")
        if cleared:
            settings.TELEGRAM_TOPIC_NAMES_SYNCED = ''
            persist_env_var('TELEGRAM_TOPIC_NAMES_SYNCED', '')
        had_missing = any((not TelegramNotifier.thread_for(t) for t in TOPIC_NAMES))
        if not had_missing and (not synced_existing) and (last_net_err is not None):
            return (False, telegram_http.plain_net_error(last_net_err))
        else:
            ok, note = await TelegramNotifier.ensure_topics()
            if not ok:
                return (False, note)
            else:
                all_ready = all((TelegramNotifier.thread_for(t) for t in TOPIC_NAMES))
                if all_ready and len(synced_existing) == len(existing) - len(cleared):
                        sig = ','.join((f'{t}:{TelegramNotifier.thread_for(t)}:{topic_name(t)}' for t in TOPIC_NAMES))
                        settings.TELEGRAM_TOPIC_NAMES_SYNCED = sig
                        persist_env_var('TELEGRAM_TOPIC_NAMES_SYNCED', sig)
                if had_missing:
                    return (True, note)
                else:
                    return (True, note + tr('\nИмена вкладок обновлены: ') + (', '.join(synced_existing) if synced_existing else tr('Telegram отказал')))
async def save_bot_proxy(proxy_id: Optional[int], persist_fn: Callable[[str, str], None], on_change: Callable[[], None]) -> bool:
    # irreducible cflow, using cdg fallback
    # ***<module>.save_bot_proxy: Failure: Compilation Error
    if proxy_id is None:
        return False
    if proxy_id:
        from app.db.session import async_session_factory
        from app.models.proxy import Proxy
        async with async_session_factory() as db:
            if await db.get(Proxy, proxy_id) is None:
                raise HTTPException(status_code=400, detail=tr('Такого прокси нет в списке: обновите страницу'))
                    value = str(proxy_id or '')
                    if value == str(settings.TELEGRAM_PROXY_ID or ''):
                        return False
                    else:
                        settings.TELEGRAM_PROXY_ID = value
                        persist_fn('TELEGRAM_PROXY_ID', value)
                        on_change()
                        return True
async def maybe_restart_bot(token_changed: bool, proxy_changed: bool) -> None:
    if not settings.BACKGROUND_WORKERS_ENABLED or not settings.TELEGRAM_BOT_TOKEN:
        return None
    else:
        from app.services.telegram_bot_service import TelegramBotService
        if token_changed or proxy_changed or (not TelegramBotService._is_running):
            await TelegramBotService.restart()