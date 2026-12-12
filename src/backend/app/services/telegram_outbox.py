# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/telegram_outbox.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

global _wake
global _stuck_since
global _last_prune
global _task
import asyncio
import hashlib
import json
import logging
import re
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Optional
from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from app.core import service_health
from app.core.background import spawn
from app.core.i18n import owner_lang, tr, use_lang
from app.db.session import async_session_factory
from app.models.telegram_outbox import DEAD, PENDING, SENT, TelegramOutbox
logger = logging.getLogger(__name__)
BACKOFF_S = (5, 15, 30, 60, 120)
GIVE_UP_AFTER = timedelta(hours=48)
STUCK_AFTER = timedelta(minutes=15)
TEXT_DEDUPE = timedelta(minutes=10)
KEY_DEDUPE = timedelta(hours=24)
KEEP_SENT = timedelta(hours=24)
KEEP_DEAD = timedelta(days=7)
IDLE_WAIT_S = 60.0
PACE_S = 1.0
_RETRY_AFTER = re.compile('\"retry_after\"\\s*:\\s*(\\d+)')
_task: Optional[asyncio.Task[Any]] = None
_wake: Optional[asyncio.Event] = None
_stuck_since: Optional[datetime] = None
_last_prune: Optional[datetime] = None
def _now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)
def running() -> bool:
    return _task is not None and (not _task.done())
def start() -> None:
    global _wake
    global _task
    if running():
        return
    else:
        _wake = asyncio.Event()
        _task = spawn(run(), name='telegram-outbox')
async def stop() -> None:
    global _task
    task, _task = (_task, None)
    if task is None:
        return
    else:
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
def _wake_up() -> None:
    if _wake is not None:
        _wake.set()
def _text_key(chat_id: str, topic: str, text: str, markup: Optional[str]) -> str:
    digest = hashlib.sha256(f"{chat_id}\n{topic}\n{text}\n{markup or ''}".encode()).hexdigest()
    return f'text:{digest}'
async def enqueue(chat_id: str, topic: str, text: str, reply_markup: Optional[Dict[str, Any]]=None, *, dedupe_key: Optional[str]=None) -> bool:
    # irreducible cflow, using cdg fallback
    # ***<module>.enqueue: Failure: Compilation Error
    now = _now()
    markup = json.dumps(reply_markup, ensure_ascii=False, sort_keys=True) if reply_markup else None
    key = f'key:{dedupe_key}'[:120] if dedupe_key else _text_key(chat_id, topic, text, markup)
    window = KEY_DEDUPE if dedupe_key else TEXT_DEDUPE
        async with async_session_factory() as db:
            old = (await db.execute(select(TelegramOutbox).where(TelegramOutbox.idem_key == key))).scalar_one_or_none()
            if old is not None:
                if old.status == PENDING or (old.status == SENT and old.created_at > now - window):
                    logger.info(f'[TelegramOutbox] Same notice already queued as #{old.id} ({key[:60]}); not again')
                    return True
                    await db.delete(old)
                    await db.flush()
                db.add(TelegramOutbox(idem_key=key, chat_id=str(chat_id), topic=topic, text=text, reply_markup=markup, status=PENDING, attempts=0, created_at=now, next_attempt_at=now))
                await db.commit()
                        _wake_up()
                        return True
            except IntegrityError:
                logger.info(f'[TelegramOutbox] Same notice queued at the same moment ({key[:60]}); not again')
                    return True
                except Exception:
                    logger.warning('[TelegramOutbox] Could not queue a notice', exc_info=True)
                        return False
def _backoff(attempts: int) -> timedelta:
    return timedelta(seconds=BACKOFF_S[min(attempts, len(BACKOFF_S)) - 1])
async def deliver_due() -> float:
    # irreducible cflow, using cdg fallback
    # ***<module>.deliver_due: Failure: Different control flow
    from app.services import telegram_http, telegram_notifier
    from app.services.telegram_notifier import TelegramNotifier
    token = TelegramNotifier.get_credentials()[0]
    wait = IDLE_WAIT_S
    blocked = set()
    async with async_session_factory() as db:
        rows = (await db.execute(select(TelegramOutbox).where(TelegramOutbox.status == PENDING).order_by(TelegramOutbox.id))).scalars().all()
        last_sent_to = None
        for row in rows:
            if row.chat_id in blocked:
                continue
            else:
                now = _now()
                if row.next_attempt_at > now:
                    blocked.add(row.chat_id)
                    wait = min(wait, (row.next_attempt_at - now).total_seconds())
                else:
                    if now - row.created_at > GIVE_UP_AFTER or not token:
                        row.status = DEAD
                        row.last_error = (row.last_error or '')[:240] + (' | no bot token' if not token else ' | expired')
                        await db.commit()
                        logger.error(f"[TelegramOutbox] Notice #{row.id} NOT delivered after {row.attempts} attempts ({('no bot token' if not token else 'waited 48 h')}): {row.last_error}")
                        continue
                    else:
                        if last_sent_to == row.chat_id:
                            await asyncio.sleep(PACE_S)
                        payload = TelegramNotifier.message_payload(row.chat_id, row.text, row.topic, json.loads(row.reply_markup) if row.reply_markup else None)
                        base = telegram_http.direct_base() if row.attempts % 3 == 2 else None
                        outcome, problem = await TelegramNotifier.post_once(token, payload, base=base)
                        if base and outcome == telegram_notifier.RETRY and (not problem.startswith('HTTP')):
                                    telegram_http.note_direct_failed()
                        row.attempts += 1
                        if outcome == telegram_notifier.SENT:
                            row.status = SENT
                            row.sent_at = _now()
                            row.last_error = None
                            last_sent_to = row.chat_id
                            if row.attempts > 1:
                                late = int((row.sent_at - row.created_at).total_seconds())
                                logger.info(f'[TelegramOutbox] Notice #{row.id} delivered on try {row.attempts}, {late} s late')
                        else:
                            if outcome == telegram_notifier.REFUSED:
                                row.status = DEAD
                                row.last_error = problem[:300]
                                logger.error(f'[TelegramOutbox] Notice #{row.id} NOT delivered: Telegram refused it: {problem}')
                            else:
                                limited = _RETRY_AFTER.search(problem) if problem.startswith('HTTP 429') else None
                                if limited:
                                    row.attempts -= 1
                                    pause = timedelta(seconds=min(int(limited.group(1)) + 1, 3600))
                                else:
                                    pause = _backoff(row.attempts)
                                    service_health.record_error('telegram', problem)
                                row.next_attempt_at = _now() + pause
                                row.last_error = problem[:300]
                                blocked.add(row.chat_id)
                                wait = min(wait, pause.total_seconds())
                                logger.warning(f'[TelegramOutbox] Notice #{row.id} try {row.attempts} failed ({problem}); next in {int(pause.total_seconds())} s')
                        await db.commit()
                await _check_stuck()
                await _prune()
                return max(wait, 0.0)
async def _check_stuck() -> None:
    # irreducible cflow, using cdg fallback
    global _stuck_since
    # ***<module>._check_stuck: Failure: Compilation Error
    async with async_session_factory() as db:
        oldest, count = (await db.execute(select(func.min(TelegramOutbox.created_at), func.count()).where(TelegramOutbox.status == PENDING))).one()
        lost = 0
        if _stuck_since is not None and oldest is None:
                lost = (await db.execute(select(func.count()).where((TelegramOutbox.status == DEAD) & (TelegramOutbox.created_at >= _stuck_since)))).scalar_one()
                if oldest is None or not _now() - oldest > STUCK_AFTER or _stuck_since is None:
                        _stuck_since = oldest
                        async with async_session_factory() as db:
                            last_error = (await db.execute(select(TelegramOutbox.last_error).where((TelegramOutbox.status == PENDING) & TelegramOutbox.last_error.is_not(None)).order_by(TelegramOutbox.id.desc()).limit(1))).scalar_one_or_none()
                        minutes = int((_now() - oldest).total_seconds() // 60)
                        logger.error(f'[TelegramOutbox] Queue stuck: {count} notices waiting, the oldest for {minutes} min; last error: {last_error}')
                    return None
                else:
                    if _stuck_since is None or oldest is None:
                            minutes = max(1, int((_now() - _stuck_since).total_seconds() // 60))
                            _stuck_since = None
                            logger.info(f'[TelegramOutbox] Queue moves again after {minutes} min')
                            from app.services.telegram_notifier import TOPIC_TECH, TelegramNotifier
                            token, chat_id = TelegramNotifier.get_credentials()
                            if token and chat_id:
                                    with use_lang(owner_lang()):
                                        if lost:
                                            text = tr('⏳ Telegram не отвечал около {minutes} мин: уведомления выше пришли с опозданием, {lost} не доставлено — они в журнале панели.', minutes=minutes, lost=lost)
                                        else:
                                            text = tr('⏳ Telegram не отвечал около {minutes} мин: уведомления выше пришли с опозданием, ни одно не потеряно.', minutes=minutes)
                                    await enqueue(chat_id, TOPIC_TECH, text)
async def _prune() -> None:
    global _last_prune
    now = _now()
    if _last_prune is not None and now - _last_prune < timedelta(minutes=10):
        return
    else:
        _last_prune = now
        async with async_session_factory() as db:
            await db.execute(delete(TelegramOutbox).where((TelegramOutbox.status == SENT) & (TelegramOutbox.created_at < now - KEEP_SENT) | (TelegramOutbox.status == DEAD) & (TelegramOutbox.created_at < now - KEEP_DEAD)))
            await db.commit()
async def run() -> None:
    # irreducible cflow, using cdg fallback
    # ***<module>.run: Failure: Compilation Error
        if _wake is not None:
            _wake.clear()
            try:
                wait = await deliver_due()
            except asyncio.CancelledError:
                raise
            except Exception:
                logger.warning('[TelegramOutbox] Pass failed', exc_info=True)
                wait = IDLE_WAIT_S
            if _wake is None:
                await asyncio.sleep(wait)
                continue
            else:
                try:
                    await asyncio.wait_for(_wake.wait(), timeout=wait)
                except asyncio.TimeoutError:
                    pass