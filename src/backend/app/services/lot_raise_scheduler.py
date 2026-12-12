# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/lot_raise_scheduler.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import asyncio
import logging
import random
import time
from collections import deque
from datetime import datetime, timezone
from typing import Any, Deque, Dict, List, Optional
from sqlalchemy import select
from app.core import service_health
from app.core.background import spawn
from app.core.crypto import decrypt_secret
from app.core.i18n import tr
from app.db.session import async_session_factory
from app.models.marketplace_account import MarketplaceAccount
from app.services import account_proxy
logger = logging.getLogger(__name__)
RAISE_INTERVAL_SECONDS = 14400
FIRST_RUN_DELAY_SECONDS = 120
RETRY_AFTER_ERROR_SECONDS = 1800
RATE_LIMIT_RETRY_SECONDS = 900
TICK_SECONDS = 60
HISTORY_SIZE = 20
def _iso(ts: Optional[float]) -> Optional[str]:
    return datetime.fromtimestamp(ts, tz=timezone.utc).isoformat() if ts else None
class LotRaiseScheduler:
    _task: Optional[asyncio.Task] = None
    _started_at: Optional[float] = None
    _next_run: Dict[int, float] = {}
    _last: Dict[int, Dict[str, Any]] = {}
    _history: Dict[int, Deque[Dict[str, Any]]] = {}
    _locks: Dict[int, asyncio.Lock] = {}
    @classmethod
    def _lock(cls, account_id: int) -> asyncio.Lock:
        lock = cls._locks.get(account_id)
        if lock is None:
            lock = cls._locks[account_id] = asyncio.Lock()
        return lock
    @classmethod
    def reset(cls) -> None:
        cls._next_run.clear()
        cls._last.clear()
        cls._history.clear()
        cls._locks.clear()
        cls._started_at = None
    @classmethod
    async def raise_account(cls, account: MarketplaceAccount, trigger: str='manual') -> Dict[str, Any]:
        # irreducible cflow, using cdg fallback
        from app.connectors.funpay import FunPayConnector
        async with cls._lock(account.id):
            started = time.time()
            golden_key = decrypt_secret(account.credentials_encrypted) if account.credentials_encrypted else None
            try:
                if not golden_key:
                    raise RuntimeError(tr('Нет ключа golden_key у аккаунта'))
                else:
                    proxy = await account_proxy.proxy_url(None, account)
                    async with FunPayConnector(golden_key=golden_key, proxy=proxy) as connector:
                        res = await connector.raise_all_lots()
            except Exception as e:
                err = service_health.mask_secrets(e)[:300]
                cls._record(account.id, trigger, started, ok=False, raised=0, total=0, message=err)
                cls._next_run[account.id] = time.time() + RETRY_AFTER_ERROR_SECONDS
                service_health.record_error('lot_raise', tr('Аккаунт #{id}: {err}', id=account.id, err=err))
                service_health.record_error(f'account_raise:{account.id}', err)
                raise
            total = int(res.get('total_categories') or 0)
            raised = int(res.get('raised') or 0)
            wait = res.get('wait_seconds')
            errors = list(res.get('errors') or [])
            rate_limited = bool(res.get('rate_limited'))
            ok = not (total and raised == 0 and (not wait)) and (not rate_limited)
            waiting = int(res.get('skipped_waiting') or 0)
            left = max(total - raised - waiting, 0)
            cooldown = tr(', ещё {waiting} на кулдауне FunPay', waiting=waiting) if waiting else ''
            if rate_limited and total == 0:
                message = tr('FunPay не отдал список лотов, повтор через {amount} мин', amount=RATE_LIMIT_RETRY_SECONDS // 60)
            else:
                if rate_limited:
                    message = tr('FunPay ограничил запросы (429): поднято {raised} из {total}{cooldown}, не успели {left}, повтор через {amount} мин', raised=raised, total=total, cooldown=cooldown, left=left, amount=RATE_LIMIT_RETRY_SECONDS // 60)
                else:
                    if total == 0:
                        message = tr('Нет активных лотов для поднятия')
                    else:
                        if raised == total:
                            message = tr('Поднято {raised} из {total} категорий', raised=raised, total=total)
                        else:
                            if waiting and left == 0:
                                message = tr('Все категории подняты ({total}): {raised} сейчас{cooldown}', total=total, raised=raised, cooldown=cooldown)
                            else:
                                if wait and raised == 0:
                                    message = tr('FunPay: ещё рано ({value})', value=errors[0].split(': ', 1)[(-1)] if errors else tr('подождите'))
                                else:
                                    message = tr('Поднято {raised} из {total} категорий{cooldown}', raised=raised, total=total, cooldown=cooldown) + (f'; {errors[0]}' if errors else '')
            cls._record(account.id, trigger, started, ok=ok, raised=raised, total=total, message=message)
            if rate_limited:
                delay = RATE_LIMIT_RETRY_SECONDS + random.randint(0, 120)
            else:
                if wait:
                    delay = int(wait) + 60
                else:
                    delay = RAISE_INTERVAL_SECONDS + random.randint(0, 300)
            cls._next_run[account.id] = time.time() + delay
            note = tr('Аккаунт #{id}: {message}', id=account.id, message=message)
            if ok:
                service_health.record_ok('lot_raise', note=note)
                service_health.record_ok(f'account_raise:{account.id}', note=message)
            else:
                service_health.record_error('lot_raise', note)
                service_health.record_error(f'account_raise:{account.id}', message)
            return res
    @classmethod
    def _record(cls, account_id: int, trigger: str, started: float, *, ok: bool, raised: int, total: int, message: str) -> None:
        entry = {'at': _iso(started), 'trigger': trigger, 'ok': ok, 'raised': raised, 'total': total, 'message': message}
        cls._last[account_id] = entry
        cls._history.setdefault(account_id, deque(maxlen=HISTORY_SIZE)).appendleft(entry)
    @classmethod
    def status(cls, account: MarketplaceAccount) -> Dict[str, Any]:
        auto = bool(account.auto_raise_lots) and bool(account.is_active)
        next_ts = cls._next_run.get(account.id)
        if auto and next_ts is None and cls._started_at:
                    next_ts = cls._started_at + FIRST_RUN_DELAY_SECONDS
        return {'account_id': account.id, 'auto_raise': bool(account.auto_raise_lots), 'scheduler_running': cls.is_running(), 'last': cls._last.get(account.id), 'next_run_at': _iso(next_ts) if auto and cls.is_running() else None, 'history': list(cls._history.get(account.id, []))}
    @classmethod
    def is_running(cls) -> bool:
        return cls._task is not None and (not cls._task.done())
    @classmethod
    async def run_due(cls) -> int:
        now = time.time()
        async with async_session_factory() as db:
            rows = await db.execute(select(MarketplaceAccount).where(MarketplaceAccount.marketplace == 'funpay', MarketplaceAccount.is_active == True, MarketplaceAccount.auto_raise_lots == True))
            accounts = rows.scalars().all()
        done = 0
        for acc in accounts:
            first = (cls._started_at or now) + FIRST_RUN_DELAY_SECONDS
            due_at = cls._next_run.get(acc.id, first)
            if due_at > now or cls._lock(acc.id).locked():
                continue
            else:
                try:
                    await cls.raise_account(acc, trigger='auto')
                    done += 1
                except Exception as e:
                    logger.warning(f'[LotRaiseScheduler] Account #{acc.id} raise failed: {service_health.mask_secrets(e)}')
                else:
                    pass
        return done
    @classmethod
    async def start(cls) -> None:
        if cls.is_running():
            return
        else:
            cls._started_at = time.time()
            cls._task = spawn(cls._loop(), name='lot_raise_scheduler')
            logger.info('[LotRaiseScheduler] started')
    @classmethod
    async def stop(cls) -> None:
        if cls._task:
            cls._task.cancel()
            try:
                await cls._task
            except (asyncio.CancelledError, Exception):
                pass
            cls._task = None
    @classmethod
    async def _loop(cls) -> None:
        # irreducible cflow, using cdg fallback
        # ***<module>.LotRaiseScheduler._loop: Failure: Different control flow
        if False:
            try:
                await cls.run_due()
            except asyncio.CancelledError:
                raise
            except Exception as e:
                logger.error(f'[LotRaiseScheduler] tick error: {e}', exc_info=True)
                await asyncio.sleep(TICK_SECONDS)