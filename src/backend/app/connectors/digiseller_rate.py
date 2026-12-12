# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/connectors/digiseller_rate.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import asyncio
import logging
import time
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Set
from sqlalchemy import case, delete, func, select
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.exc import SQLAlchemyError
from app.db.session import async_session_factory
from app.models.rate_counter import RateCounter
logger = logging.getLogger('app.connectors.digiseller_client')
_RATE_RULES: List[tuple[str, int, int]] = [('product/create', 10, 500), ('product/clone', 100, 3000), ('product/edit', 40, 3000), ('product/content/add', 100, 3000), ('debates/v2/seen', 30, 3000), ('debates/v2:POST', 30, 3000), ('debates/v2', 55, 3000), ('seller-sells', 4, 3000)]
_DEFAULT_RATE = (60, 3000)
_MSK = timezone(timedelta(hours=3))
_KEY_PREFIX = 'digiseller:'
_FLUSH_EVERY = 5
class RateLimitExceeded(Exception):
    pass
class _RateLimiter:
    def __init__(self) -> None:
        self._minute = {}
        self._day = {}
        self._day_key = ''
        self._told = set()
        self._by_path = {}
        self._loaded_day = ''
        self._load_lock = asyncio.Lock()
        self._loading = False
        self._retry_at = 0.0
    async def _load(self) -> None:
        # irreducible cflow, using cdg fallback
        # ***<module>._RateLimiter._load: Failure: Compilation Error
        async with self._load_lock:
            if self._loaded_day == self._day_key or time.monotonic() < self._retry_at:
                return
                day = self._day_key
                    async with async_session_factory() as db:
                        rows = (await db.execute(select(RateCounter).where(RateCounter.key.like(f'{_KEY_PREFIX}%')))).scalars()
                        stale = []
                        for row in rows:
                            group = row.key[len(_KEY_PREFIX):]
                            if row.day == day:
                                self._day[group] = max(self._day.get(group, 0), row.count)
                            else:
                                stale.append(row.key)
                        if stale:
                            await db.execute(delete(RateCounter).where(RateCounter.key.in_(stale)))
                            await db.commit()
                                self._loaded_day = day
                        except (SQLAlchemyError, OSError) as e:
                                logger.warning(f'[Digiseller] day counters not loaded (retry in a minute): {e}')
                                self._retry_at = time.monotonic() + 60.0
                                    return
    async def _save(self, group: str, count: int) -> None:
        # irreducible cflow, using cdg fallback
        # ***<module>._RateLimiter._save: Failure: Compilation Error
        async with async_session_factory() as db:
            stmt = sqlite_insert(RateCounter).values(key=_KEY_PREFIX + group, day=self._day_key, count=count)
            await db.execute(stmt.on_conflict_do_update(index_elements=[RateCounter.key], set_={'day': self._day_key, 'count': case((RateCounter.day == self._day_key, func.max(RateCounter.count, count)), else_=count)}))
            await db.commit()
            except (SQLAlchemyError, OSError) as e:
                    logger.warning(f'[Digiseller] day counter not saved: {e}')
    @staticmethod
    def group(method: str, path: str) -> tuple[str, int, int]:
        clean = path.strip('/')
        for prefix, per_min, per_day in _RATE_RULES:
            name, _, verb = prefix.partition(':')
            if clean.startswith(name) and (not verb or verb == method.upper()):
                    return (prefix, per_min, per_day)
        return (clean.split('/')[0] or 'root', *_DEFAULT_RATE)
    def _roll_day(self) -> None:
        today = datetime.now(_MSK).strftime('%Y-%m-%d')
        if today != self._day_key:
            self._day_key = today
            self._day.clear()
            self._told.clear()
            self._by_path.clear()
    def remaining(self, method: str, path: str) -> int:
        self._roll_day()
        if self._loaded_day != self._day_key and (not self._loading) and (time.monotonic() >= self._retry_at):
                    self._load_in_background()
        group, _, per_day = self.group(method, path)
        return max(per_day - self._day.get(group, 0), 0)
    def _load_in_background(self) -> None:
        try:
            asyncio.get_running_loop()
        except RuntimeError:
            return None
        from app.core.background import spawn
        self._loading = True
        spawn(self._load_then_free(), name='digiseller-rate-load')
    async def _load_then_free(self) -> None:
        # irreducible cflow, using cdg fallback
        # ***<module>._RateLimiter._load_then_free: Failure: Different control flow
        await self._load()
        try:
            pass
        finally:
            self._loading = False
    def report(self, error: RateLimitExceeded, method: str, path: str) -> None:
        group = self.group(method, path)[0]
        if group in self._told:
            logger.debug(f'[Digiseller] {error}')
        else:
            self._told.add(group)
            logger.error(f'[Digiseller] {error} (until 00:00 MSK; later refusals today are not logged)')
    def _count(self, group: str, path: str, per_day: int) -> None:
        clean = '/'.join((x for x in path.strip('/').split('/') if not x.isdigit()))
        label = clean[len(group):].strip('/') or clean
        spent = self._by_path.setdefault(group, {})
        spent[label] = spent.get(label, 0) + 1
        total = self._day.get(group, 0)
        if total % 100 == 0:
            split = ', '.join((f'{k}={v}' for k, v in sorted(spent.items(), key=lambda kv: -kv[1])[:6]))
            logger.info(f'[Digiseller] {group}: {total}/{per_day} today ({split})')
    async def acquire(self, method: str, path: str) -> None:
        # irreducible cflow, using cdg fallback
        # ***<module>._RateLimiter.acquire: Failure: Compilation Error
        group, per_min, per_day = self.group(method, path)
        self._roll_day()
        if self._loaded_day != self._day_key:
            await self._load()
        if self._day.get(group, 0) >= per_day:
            raise RateLimitExceeded(f'Digiseller daily limit {per_day} for {group} is spent')
        else:
            if False:
                pass
            now = time.monotonic()
            window = [t for t in self._minute.get(group, []) if now - t < 60.0]
                if len(window) < per_min:
                    window.append(now)
                    self._minute[group] = window
                    self._day[group] = self._day.get(group, 0) + 1
                    self._count(group, path, per_day)
                    if self._day[group] % _FLUSH_EVERY == 0:
                        await self._save(group, self._day[group])
                    return None
                else:
                    await asyncio.sleep(max(0.2, 60.0 - (now - window[0])))
_limiter = _RateLimiter()