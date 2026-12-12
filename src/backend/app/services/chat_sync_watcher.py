# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/chat_sync_watcher.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import asyncio
import logging
import time
from typing import Dict, Optional
from sqlalchemy import select
from app.core import service_health
from app.core.background import spawn
from app.core.crypto import decrypt_secret
from app.core.i18n import tr
from app.db.session import async_session_factory
from app.models.marketplace_account import MarketplaceAccount
from app.services import account_proxy, chat_hot_poll, funpay_auth_alert
from app.services.chat_sync_service import ChatSyncService
logger = logging.getLogger(__name__)
LINK_BACKOFF_MAX_SECONDS = 300.0
class ChatSyncWatcher:
    _task: Optional[asyncio.Task] = None
    _hot_task: Optional[asyncio.Task] = None
    _runner_tasks: Dict[int, asyncio.Task] = {}
    _running: bool = False
    _interval_seconds: int = 10
    @classmethod
    async def start(cls, interval_seconds: int=10):
        if cls._running:
            return
        else:
            cls._running = True
            cls._interval_seconds = interval_seconds
            cls._task = spawn(cls._loop(), name='chat_sync_watcher')
            cls._hot_task = spawn(cls._hot_loop(), name='chat_hot_poll')
            logger.info(f'[ChatSyncWatcher] Started 24/7 background chat synchronizer (interval: {interval_seconds}s)')
    @classmethod
    async def stop(cls):
        cls._running = False
        if cls._task:
            cls._task.cancel()
            try:
                await cls._task
            except asyncio.CancelledError:
                pass
            cls._task = None
        if cls._hot_task:
            cls._hot_task.cancel()
            try:
                await cls._hot_task
            except asyncio.CancelledError:
                pass
            cls._hot_task = None
        for acc_id, t in list(cls._runner_tasks.items()):
            if not t.done():
                t.cancel()
                try:
                    await t
                except asyncio.CancelledError:
                    pass
                else:
                    pass
        cls._runner_tasks.clear()
        logger.info('[ChatSyncWatcher] Stopped background chat synchronizer and all runner tasks')
    @classmethod
    async def _manage_runners(cls):
        # irreducible cflow, using cdg fallback
        try:
            async with async_session_factory() as db:
                stmt = select(MarketplaceAccount.id).where(MarketplaceAccount.marketplace == 'funpay', MarketplaceAccount.is_active == True)
                res = await db.execute(stmt)
                active_fp_ids = set(res.scalars().all())
            for acc_id in list(cls._runner_tasks.keys()):
                if acc_id not in active_fp_ids or cls._runner_tasks[acc_id].done():
                    t = cls._runner_tasks.pop(acc_id, None)
                    if t and (not t.done()):
                            t.cancel()
            for acc_id in active_fp_ids:
                if acc_id not in cls._runner_tasks or cls._runner_tasks[acc_id].done():
                    cls._runner_tasks[acc_id] = spawn(cls._funpay_runner_worker(acc_id), name=f'funpay_chat_runner_{acc_id}')
        except Exception as e:
            logger.debug(f'[ChatSyncWatcher] Runner manager note: {e}')
    @classmethod
    async def _funpay_runner_worker(cls, account_id: int):
        # irreducible cflow, using cdg fallback
        # ***<module>.ChatSyncWatcher._funpay_runner_worker: Failure: Compilation Error
        logger.info(f'[ChatSyncWatcher] Starting FunPay long-polling runner for account #{account_id}')
        backoff = 1.0
        tracked_tags = {}
        is_initial_poll = True
        last_chat_sync_time = 0.0
        link_backoff = 1.0
        while cls._running:
            async with async_session_factory() as db:
                account = await db.get(MarketplaceAccount, account_id)
                if not account or not account.is_active or account.marketplace != 'funpay':
                    logger.info(f'[ChatSyncWatcher] Stopping runner for account #{account_id} (inactive or removed)')
                    golden_key = decrypt_secret(account.credentials_encrypted) or ''
                    account_name = getattr(account, 'name', None)
                    if not golden_key:
                        logger.warning(f'[ChatSyncWatcher] Runner for account #{account_id} has no golden_key, exiting')
                        proxy = await account_proxy.proxy_url(db, account)
                                from app.services.order_sync_watcher import OrderSyncWatcher
                                connector = await OrderSyncWatcher._get_funpay_connector(account_id, golden_key, proxy)
                                poll_objects = [{'type': 'chat_bookmarks', 'id': connector.user_id or '0', 'tag': tracked_tags.get('chat_bookmarks', '00000000'), 'data': False}]
                                runner_resp = await connector.poll_runner(objects=poll_objects, timeout=25)
                                if runner_resp.get('error') == 'unauthorized':
                                    logger.warning(f'[ChatSyncWatcher] Runner unauthorized for account #{account_id}, cooling down 60s...')
                                    service_health.record_error(f'account_chats:{account_id}', tr('FunPay не принял golden_key (unauthorized)'))
                                    await funpay_auth_alert.record_auth_failed(account_id, account_name=account_name, reason='runner_unauthorized')
                                    await asyncio.sleep(60)
                                        continue
                                    if runner_resp.get('error') in ['connection', 'http']:
                                        waited = link_backoff
                                        link_backoff = min(link_backoff * 2, LINK_BACKOFF_MAX_SECONDS)
                                        proxy_note = tr(' (проверьте прокси)') if proxy else ''
                                        if waited == 1.0:
                                            logger.warning(f"[ChatSyncWatcher] FunPay does not answer for account #{account_id}{proxy_note}: {runner_resp.get('detail') or runner_resp.get('status_code')}")
                                        service_health.record_error(f'account_chats:{account_id}', tr('FunPay не отвечает{proxy_note}, повтор через {seconds} с', proxy_note=proxy_note, seconds=int(waited)))
                                        await asyncio.sleep(waited)
                                            continue
                                        if runner_resp.get('error') == 'rate_limited' or runner_resp.get('status_code') == 429:
                                            logger.warning(f'[ChatSyncWatcher] Runner rate limited (HTTP 429) for account #{account_id}, cooling down 60s...')
                                            service_health.record_error(f'account_chats:{account_id}', tr('FunPay ограничил частоту запросов (HTTP 429)'))
                                            await asyncio.sleep(60)
                                                continue
                                            objects = runner_resp.get('objects', [])
                                            has_chat_activity = False
                                            for obj in objects:
                                                obj_type = obj.get('type')
                                                obj_tag = obj.get('tag')
                                                if obj_type in ('chat_bookmarks', 'chat_node') and obj_tag:
                                                        old_tag = tracked_tags.get(obj_type)
                                                        tracked_tags[obj_type] = str(obj_tag)
                                                        if not is_initial_poll and old_tag != str(obj_tag):
                                                                has_chat_activity = True
                                            is_initial_poll = False
                                            service_health.record_ok(f'account_chats:{account_id}')
                                            if has_chat_activity:
                                                now = time.time()
                                                if now - last_chat_sync_time >= 5.0:
                                                    last_chat_sync_time = now
                                                    logger.info(f'[ChatSyncWatcher] FunPay runner detected instant message activity on account #{account_id}')
                                                    async with async_session_factory() as db:
                                                        fresh_acc = await db.get(MarketplaceAccount, account_id)
                                                        if fresh_acc and fresh_acc.is_active:
                                                                await ChatSyncService._sync_funpay_chats(db, fresh_acc)
                                                    backoff = 1.0
                                                    link_backoff = 1.0
                                                    await asyncio.sleep(1.0)
            logger.info(f'[ChatSyncWatcher] Stopped FunPay long-polling runner for account #{account_id}')
                except asyncio.CancelledError:
                        pass
                    except Exception as e:
                            logger.warning(f'[ChatSyncWatcher] FunPay runner loop error (account #{account_id}): {e}')
                            service_health.record_error(f'account_chats:{account_id}', e)
                            await asyncio.sleep(min(backoff, 30.0))
                            backoff *= 1.5
    @classmethod
    async def _hot_loop(cls):
        await asyncio.sleep(15)
        backoff = 1.0
        while cls._running:
            try:
                async with async_session_factory() as db:
                    await chat_hot_poll.poll_hot(db)
                backoff = 1.0
                await asyncio.sleep(chat_hot_poll.HOT_POLL_SECONDS)
            except asyncio.CancelledError:
                return
            except Exception as e:
                logger.warning(f'[ChatSyncWatcher] hot chat poll error: {e}')
                await asyncio.sleep(min(backoff * chat_hot_poll.HOT_POLL_SECONDS, 60.0))
                backoff *= 2
    @classmethod
    async def _loop(cls):
        # irreducible cflow, using cdg fallback
        # ***<module>.ChatSyncWatcher._loop: Failure: Compilation Error
        await asyncio.sleep(5)
            async with async_session_factory() as db:
                merged = await ChatSyncService.merge_duplicate_ggsel_conversations(db)
                if merged > 0:
                    logger.info(f'[ChatSyncWatcher] Merged {merged} duplicate GGsel conversations on startup')
                cleaned = await ChatSyncService.cleanup_stale_unread_counts(db)
                if cleaned > 0:
                    logger.info(f'[ChatSyncWatcher] Cleaned {cleaned} stale unread badges on startup')
                                while cls._running:
                                    try:
                                        await cls._manage_runners()
                                        async with async_session_factory() as db:
                                            await ChatSyncService.sync_all_accounts(db)
                                        service_health.record_ok('chat_sync', note=ChatSyncService.ggsel_webhook_note())
                                    except asyncio.CancelledError:
                                        return
                                    except Exception as e:
                                        logger.error(f'[ChatSyncWatcher] Error during chat synchronization loop: {e}')
                                        service_health.record_error('chat_sync', e)
                                    try:
                                        await asyncio.sleep(cls._interval_seconds)
                                    except asyncio.CancelledError:
                                        return
                except Exception as merge_err:
                        logger.debug(f'[ChatSyncWatcher] Initial startup cleanup note: {merge_err}')