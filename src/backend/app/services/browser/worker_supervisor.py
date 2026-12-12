# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/browser/worker_supervisor.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import asyncio
import logging
from typing import Optional
from sqlalchemy import select
from app.core.background import spawn
from app.db.session import async_session_factory
from app.models import MarketplaceAccount
from app.services import account_proxy
from app.services.browser.headless_worker import HeadlessWorkerPool
logger = logging.getLogger(__name__)
class WorkerSupervisor:
    _is_running: bool = False
    _supervisor_task: Optional[asyncio.Task] = None
    @classmethod
    async def start(cls):
        if cls._is_running:
            return
        else:
            cls._is_running = True
            cls._supervisor_task = spawn(cls._run_loop(), name='worker_supervisor')
            logger.info('WorkerSupervisor started 24/7 monitoring loop.')
    @classmethod
    async def stop(cls):
        cls._is_running = False
        if cls._supervisor_task:
            cls._supervisor_task.cancel()
            try:
                await cls._supervisor_task
            except asyncio.CancelledError:
                pass
        logger.info('WorkerSupervisor stopped.')
    @classmethod
    async def _run_loop(cls):
        while cls._is_running:
            try:
                await cls._sync_active_accounts()
            except Exception as e:
                logger.error(f'Error in supervisor loop: {e}')
            await asyncio.sleep(60)
    @classmethod
    async def _sync_active_accounts(cls):
        async with async_session_factory() as session:
            stmt = select(MarketplaceAccount).where(MarketplaceAccount.is_active == True)
            res = await session.execute(stmt)
            accounts = res.scalars().all()
            for acc in accounts:
                proxy_str = await account_proxy.proxy_url(session, acc)
                HeadlessWorkerPool.get_or_create_worker(account_id=acc.id, proxy=proxy_str)