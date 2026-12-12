# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/browser/headless_worker.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import asyncio
import logging
import os
import time
from typing import Any, Dict, List, Optional
from urllib.parse import unquote, urlsplit
from app.core.config import settings
from app.services.browser._playwright import BrowserContext, Page, PlaywrightError, sync_playwright
from app.services.browser.base_scenario import BaseScenario, ScenarioResult
logger = logging.getLogger(__name__)
PROFILES_BASE_DIR = settings.BROWSER_PROFILES_DIR
class HeadlessWorker:
    def __init__(self, account_id: int, proxy: Optional[str]=None):
        self.account_id = account_id
        self.proxy = proxy
        self.profile_dir = os.path.join(PROFILES_BASE_DIR, f'account_{account_id}')
        os.makedirs(self.profile_dir, exist_ok=True)
        self.is_active = True
        self.started_at = time.time()
        self.last_activity = time.time()
        self.tasks_executed = 0
        self.last_error = None
    def _get_proxy_config(self) -> Optional[Dict[str, str]]:
        if not self.proxy:
            return
        else:
            u = urlsplit(self.proxy)
            if not u.hostname:
                return {'server': self.proxy}
            else:
                conf = {'server': f"{u.scheme or 'http'}://{u.hostname}{(f':{u.port}' if u.port else '')}"}
                if u.username:
                    conf['username'] = unquote(u.username)
                    conf['password'] = unquote(u.password or '')
                return conf
    def execute_scenario_sync(self, scenario: BaseScenario, params: Optional[Dict[str, Any]]=None) -> ScenarioResult:
        # irreducible cflow, using cdg fallback
        # ***<module>.HeadlessWorker.execute_scenario_sync: Failure: Compilation Error
        args = ['--disable-blink-features=AutomationControlled', '--no-sandbox', '--disable-infobars', '--disable-dev-shm-usage']
        self.last_activity = time.time()
        with sync_playwright() as p:
            context = p.chromium.launch_persistent_context(user_data_dir=self.profile_dir, headless=True, proxy=self._get_proxy_config(), args=args, user_agent='Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36', viewport={'width': 1280, 'height': 800})
            page = context.pages[0] if context.pages else context.new_page()
            result = scenario.execute_sync(context, page, params)
            try:
                state_path = os.path.join(self.profile_dir, 'storage_state.json')
                context.storage_state(path=state_path)
            except Exception:
                pass
            try:
                context.close()
            except Exception:
                pass
            self.tasks_executed += 1
            if not result.success:
                self.last_error = result.error
            return result
            except PlaywrightError as pe:
                    logger.error(f'Worker #{self.account_id} Playwright error: {pe}')
                    self.last_error = str(pe)
                    return ScenarioResult(success=False, scenario_name=scenario.name, error=str(pe))
                except Exception as e:
                        logger.error(f'Worker #{self.account_id} error: {e}')
                        self.last_error = str(e)
                        return ScenarioResult(success=False, scenario_name=scenario.name, error=str(e))
    async def execute_scenario(self, scenario: BaseScenario, params: Optional[Dict[str, Any]]=None) -> ScenarioResult:
        return await asyncio.to_thread(self.execute_scenario_sync, scenario, params)
class HeadlessWorkerPool:
    _workers: Dict[int, HeadlessWorker] = {}
    @classmethod
    def get_or_create_worker(cls, account_id: int, proxy: Optional[str]=None) -> HeadlessWorker:
        if account_id not in cls._workers:
            logger.info(f'Spawning Headless Worker #{account_id}...')
            cls._workers[account_id] = HeadlessWorker(account_id=account_id, proxy=proxy)
        return cls._workers[account_id]
    @classmethod
    def stop_worker(cls, account_id: int) -> bool:
        if account_id in cls._workers:
            logger.info(f'Stopping Headless Worker #{account_id}...')
            worker = cls._workers.pop(account_id)
            worker.is_active = False
            return True
        else:
            return False
    @classmethod
    def get_worker(cls, account_id: int) -> Optional[HeadlessWorker]:
        return cls._workers.get(account_id)
    @classmethod
    def get_all_workers_status(cls) -> List[Dict[str, Any]]:
        now = time.time()
        status_list = []
        for aid, worker in cls._workers.items():
            status_list.append({'account_id': aid, 'is_active': worker.is_active, 'uptime_sec': int(now - worker.started_at), 'tasks_executed': worker.tasks_executed, 'last_activity': time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(worker.last_activity)), 'has_proxy': bool(worker.proxy), 'last_error': worker.last_error})
        return status_list