# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/browser/playwright_manager.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import asyncio
import logging
import os
import time
from typing import Any, Dict, Optional
from app.core.config import settings
from app.core.i18n import tr
from app.services.browser._playwright import BrowserContext, Page, PlaywrightError, sync_playwright
logger = logging.getLogger(__name__)
PROFILES_BASE_DIR = settings.BROWSER_PROFILES_DIR
class PlaywrightManager:
    @staticmethod
    def get_profile_dir(profile_name: str) -> str:
        path = os.path.join(PROFILES_BASE_DIR, profile_name)
        os.makedirs(path, exist_ok=True)
        return path
    @classmethod
    def _sync_funpay_login(cls, timeout_sec: int=180, proxy: Optional[str]=None) -> Dict[str, Any]:
        # irreducible cflow, using cdg fallback
        # ***<module>.PlaywrightManager._sync_funpay_login: Failure: Compilation Error
        profile_dir = cls.get_profile_dir('funpay_session')
        proxy_config = None
        if proxy:
            proxy_config = {'server': proxy}
        args = ['--disable-blink-features=AutomationControlled', '--no-sandbox', '--disable-infobars', '--window-size=1024,768']
        with sync_playwright() as p:
            context = p.chromium.launch_persistent_context(user_data_dir=profile_dir, headless=False, proxy=proxy_config, args=args, user_agent='Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36', viewport={'width': 1024, 'height': 768})
            page = context.pages[0] if context.pages else context.new_page()
            try:
                page.goto('https://funpay.com/account/login', wait_until='domcontentloaded', timeout=30000)
            except Exception as e:
                logger.warning(f'Initial navigation notice: {e}')
            start_time = time.time()
            golden_key = None
            username = None
            user_id = None
            while time.time() - start_time < timeout_sec:
                if page.is_closed() or not context.pages:
                    break
                try:
                    cookies = context.cookies('https://funpay.com')
                    for c in cookies:
                        if c['name'] == 'golden_key' and len(c['value']) >= 32:
                                golden_key = c['value']
                                break
                except Exception:
                    pass
                if golden_key:
                    logger.info('Playwright captured FunPay golden_key successfully!')
                    try:
                        user_elem = page.locator('.user-link-name')
                        if user_elem.count() > 0:
                            username = user_elem.first.inner_text().strip()
                            href = user_elem.first.get_attribute('href') or ''
                            if '/users/' in href:
                                user_id = href.rstrip('/').split('/')[(-1)]
                    except Exception:
                        pass
                    time.sleep(1.0)
                    break
                time.sleep(1.0)
            try:
                context.close()
            except Exception:
                pass
            if golden_key:
                return {'status': 'ok', 'golden_key': golden_key, 'username': username, 'user_id': user_id, 'message': tr('Сессия FunPay успешно перехвачена через Playwright ({username})!', username=username) if username else tr('Сессия FunPay успешно перехвачена через Playwright!')}
                return {'status': 'cancelled', 'message': tr('Окно браузера было закрыто или истекло время ожидания авторизации.')}
            except PlaywrightError as pe:
                    logger.error(f'Playwright error: {pe}')
                    return {'status': 'error', 'message': tr('Ошибка Playwright: {error}', error=str(pe))}
                except Exception as e:
                        logger.error(f'Unexpected Playwright error: {e}')
                        return {'status': 'error', 'message': tr('Не удалось запустить браузер: {error}', error=str(e))}
    @classmethod
    async def launch_funpay_interactive_login(cls, timeout_sec: int=180, proxy: Optional[str]=None) -> Dict[str, Any]:
        return await asyncio.to_thread(cls._sync_funpay_login, timeout_sec, proxy)