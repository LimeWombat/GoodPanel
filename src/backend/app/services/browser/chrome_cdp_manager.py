# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/browser/chrome_cdp_manager.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import asyncio
import logging
import os
import subprocess
import time
from typing import Any, Dict, Optional
import httpx
from app.core.i18n import tr
from app.services.browser._playwright import Browser, BrowserContext, Page, PlaywrightError, sync_playwright
logger = logging.getLogger(__name__)
DEFAULT_CDP_PORTS = [9222, 9223, 9224, 9225]
def is_cdp_available(port: int=9222) -> bool:
    # irreducible cflow, using cdg fallback
    # ***<module>.is_cdp_available: Failure: Compilation Error
    with httpx.Client(timeout=1.0, trust_env=False) as client:
        resp = client.get(f'http://127.0.0.1:{port}/json/version')
        return resp.status_code == 200
                except Exception:
                        return False
def find_active_cdp_port() -> Optional[int]:
    for p in DEFAULT_CDP_PORTS:
        if is_cdp_available(p):
            return p
def launch_chrome_with_debug_port(port: int=9222) -> bool:
    if is_cdp_available(port):
        return True
    else:
        chrome_paths = [os.path.expandvars('%LOCALAPPDATA%\\Google\\Chrome\\Application\\chrome.exe'), os.path.expandvars('%ProgramFiles%\\Google\\Chrome\\Application\\chrome.exe'), os.path.expandvars('%ProgramFiles(x86)%\\Google\\Chrome\\Application\\chrome.exe')]
        chrome_exe = next((p for p in chrome_paths if os.path.exists(p)), None)
        if not chrome_exe:
            logger.warning('Chrome executable not found in standard paths.')
            return False
        else:
            try:
                cmd = [chrome_exe, f'--remote-debugging-port={port}', '--remote-allow-origins=*', 'https://funpay.com']
                subprocess.Popen(cmd, shell=False)
                for _ in range(15):
                    time.sleep(0.2)
                    if is_cdp_available(port):
                        return True
            except Exception as e:
                logger.error(f'Failed to launch Chrome with debugging port: {e}')
            return is_cdp_available(port)
class ChromeCDPManager:
    @classmethod
    def _sync_inspect_funpay_tab(cls, port: int=9222, auto_launch: bool=True) -> Dict[str, Any]:
        # irreducible cflow, using cdg fallback
        # ***<module>.ChromeCDPManager._sync_inspect_funpay_tab: Failure: Compilation Error
        active_port = find_active_cdp_port() or port
        if not is_cdp_available(active_port):
            if auto_launch:
                logger.info(f'CDP port {active_port} not active. Attempting to attach Chrome with debug port...')
                if launch_chrome_with_debug_port(active_port):
                    active_port = find_active_cdp_port() or active_port
                else:
                    return {'status': 'cdp_unavailable', 'message': tr('Chrome не подключен к порту отладки (9222). Запустите Chrome с флагом --remote-debugging-port=9222 или нажмите \'Запустить Chrome с отладкой\'.')}
            else:
                return {'status': 'cdp_unavailable', 'message': tr('Chrome DevTools порт 9222 недоступен.')}
        cdp_url = f'http://127.0.0.1:{active_port}'
        with sync_playwright() as p:
            browser = p.chromium.connect_over_cdp(cdp_url)
            contexts = browser.contexts
            if not contexts:
                browser.close()
                return {'status': 'error', 'message': tr('Не найдены контексты в открытом Chrome.')}
                context = contexts[0]
                pages = context.pages
                funpay_page = None
                for pg in pages:
                            url = pg.url
                            if 'funpay.com' in url:
                                funpay_page = pg
                                    break
                        if not funpay_page:
                            logger.info('FunPay tab not found in open Chrome tabs. Opening new tab in existing Chrome...')
                            funpay_page = context.new_page()
                            funpay_page.goto('https://funpay.com', wait_until='domcontentloaded', timeout=20000)
                            time.sleep(1.0)
                        else:
                            logger.info(f'Found existing FunPay tab: {funpay_page.url}')
                            try:
                                funpay_page.bring_to_front()
                            except Exception:
                                pass
                        username = None
                        user_id = None
                        is_logged_in = False
                        try:
                            user_elem = funpay_page.locator('.user-link-name')
                            if user_elem.count() > 0:
                                username = user_elem.first.inner_text().strip()
                                href = user_elem.first.get_attribute('href') or ''
                                if '/users/' in href:
                                    user_id = href.rstrip('/').split('/')[(-1)]
                                is_logged_in = True
                        except Exception:
                            pass
                        if not is_logged_in:
                            try:
                                login_btn = funpay_page.locator('a[href*=\'/account/login\'], a.login-link, .menu-item-login')
                                if login_btn.count() > 0:
                                    is_logged_in = False
                            except Exception:
                                pass
                        cookies = context.cookies('https://funpay.com')
                        golden_key = next((c['value'] for c in cookies if c['name'] == 'golden_key' and len(c['value']) >= 32), None)
                        if is_logged_in or golden_key:
                            logger.info(f'User is logged in on open Chrome tab! golden_key captured: {bool(golden_key)}')
                            return {'status': 'ok', 'golden_key': golden_key, 'username': username or 'FunPay User', 'user_id': user_id, 'tab_url': funpay_page.url, 'message': tr('Сессия успешно получена из открытой вкладки Chrome (Аккаунт: {username})!', username=username) if username else tr('Сессия успешно получена из открытой вкладки Chrome!')}
                            logger.info('FunPay tab is open, but user is not logged in.')
                            return {'status': 'not_logged_in', 'tab_url': funpay_page.url, 'message': tr('Вкладка FunPay открыта в вашем Chrome, но вы не вошли в аккаунт. Пожалуйста, войдите в аккаунт на открывшейся вкладке FunPay и нажмите кнопку снова.')}
                                    except Exception:
                                            pass
                        except PlaywrightError as pe:
                                logger.error(f'Playwright CDP error: {pe}')
                                return {'status': 'error', 'message': tr('Ошибка подключения к Chrome: {error}', error=str(pe))}
                            except Exception as e:
                                    logger.error(f'Unexpected CDP error: {e}')
                                    return {'status': 'error', 'message': tr('Ошибка инспекции вкладки Chrome: {error}', error=str(e))}
    @classmethod
    async def inspect_funpay_tab(cls, port: int=9222, auto_launch: bool=True) -> Dict[str, Any]:
        return await asyncio.to_thread(cls._sync_inspect_funpay_tab, port, auto_launch)
    @classmethod
    def _sync_inspect_digiseller_tab(cls, port: int=9222, auto_launch: bool=True) -> Dict[str, Any]:
        # irreducible cflow, using cdg fallback
        # ***<module>.ChromeCDPManager._sync_inspect_digiseller_tab: Failure: Compilation Error
        active_port = find_active_cdp_port() or port
        if not is_cdp_available(active_port):
            if auto_launch:
                if not launch_chrome_with_debug_port(port):
                    return {'status': 'cdp_unavailable', 'message': tr('Не удалось запустить Chrome с портом отладки. Запустите Chrome с флагом --remote-debugging-port=9222')}
                else:
                    time.sleep(1.5)
                    active_port = port
            else:
                return {'status': 'cdp_unavailable', 'message': tr('Chrome DevTools порт 9222 недоступен.')}
        cdp_url = f'http://127.0.0.1:{active_port}'
        with sync_playwright() as p:
            browser = p.chromium.connect_over_cdp(cdp_url)
            contexts = browser.contexts
            if not contexts:
                browser.close()
                return {'status': 'error', 'message': tr('Не найдены контексты в открытом Chrome.')}
                context = contexts[0]
                pages = context.pages
                digiseller_page = None
                for pg in pages:
                            url = pg.url
                            if 'digiseller' in url:
                                digiseller_page = pg
                                    break
                        if not digiseller_page:
                            logger.info('Digiseller tab not found in open Chrome tabs. Opening new tab in existing Chrome...')
                            digiseller_page = context.new_page()
                            digiseller_page.goto('https://my.digiseller.com/inside/', wait_until='domcontentloaded', timeout=20000)
                            time.sleep(1.0)
                        else:
                            logger.info(f'Found existing Digiseller tab: {digiseller_page.url}')
                            try:
                                digiseller_page.bring_to_front()
                            except Exception:
                                pass
                        cookies = context.cookies(['https://my.digiseller.com', 'https://digiseller.com'])
                        if not cookies:
                            return {'status': 'not_logged_in', 'message': tr('Куки Digiseller не найдены. Пожалуйста, авторизуйтесь в my.digiseller.com в вашем браузере.')}
                            cookie_pairs = [f"{c['name']}={c['value']}" for c in cookies if c.get('name') and c.get('value')]
                            cookie_str = '; '.join(cookie_pairs)
                            is_login_page = 'ad.asp' in digiseller_page.url
                            if is_login_page:
                                return {'status': 'not_logged_in', 'message': tr('Вкладка открыта на странице авторизации. Пожалуйста, выполните вход в my.digiseller.com в открывшемся браузере.')}
                                return {'status': 'ok', 'cookies': cookie_str, 'tab_url': digiseller_page.url, 'message': tr('Куки сессии Digiseller успешно получены из открытого браузера Chrome!')}
                                    except Exception:
                                            pass
                        except PlaywrightError as pe:
                                logger.error(f'Playwright CDP error: {pe}')
                                return {'status': 'error', 'message': tr('Ошибка подключения к Chrome: {error}', error=str(pe))}
                            except Exception as e:
                                    logger.error(f'Unexpected CDP error: {e}')
                                    return {'status': 'error', 'message': tr('Ошибка инспекции вкладки Chrome: {error}', error=str(e))}
    @classmethod
    async def inspect_digiseller_tab(cls, port: int=9222, auto_launch: bool=True) -> Dict[str, Any]:
        return await asyncio.to_thread(cls._sync_inspect_digiseller_tab, port, auto_launch)