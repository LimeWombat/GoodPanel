# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/rucaptcha_client.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import asyncio
import logging
import time
from typing import Optional
import httpx
from app.core.i18n import tr
logger = logging.getLogger(__name__)
DEFAULT_BASE_URL = 'https://api.rucaptcha.com'
DEFAULT_TIMEOUT = 120.0
POLL_INTERVAL = 5.0
class RuCaptchaError(Exception):
    pass
class RuCaptchaTimeoutError(RuCaptchaError):
    pass
class RuCaptchaBalanceError(RuCaptchaError):
    pass
class RuCaptchaNetworkError(RuCaptchaError):
    pass
class RuCaptchaClient:
    def __init__(self, api_key: str, base_url: str=DEFAULT_BASE_URL, proxy: Optional[str]=None, transport: Optional[httpx.AsyncBaseTransport]=None):
        self.api_key = api_key.strip()
        self.base_url = base_url.rstrip('/')
        self.proxy = proxy
        self.transport = transport
    def _get_client(self, timeout: float=20.0) -> httpx.AsyncClient:
        return httpx.AsyncClient(proxy=self.proxy, transport=self.transport, timeout=timeout, headers={'User-Agent': 'Prodajnich-Hub/1.0'})
    async def _post(self, method: str, payload: dict, timeout: float=20.0) -> dict:
        body = {'clientKey': self.api_key, **payload}
        async with self._get_client(timeout) as client:
            try:
                res = await client.post(f'{self.base_url}/{method}', json=body)
                res.raise_for_status()
                data = res.json()
            except httpx.HTTPError as e:
                raise RuCaptchaNetworkError(tr('Сетевая ошибка RuCaptcha ({method}): {type_name} {e}', method=method, type_name=type(e).__name__, e=e)) from e
            except ValueError as e:
                raise RuCaptchaError(tr('Ошибка парсинга ответа RuCaptcha: {e}', e=e)) from e
        if not isinstance(data, dict):
            raise RuCaptchaError(tr('Неожиданный ответ RuCaptcha'))
        else:
            if data.get('errorId'):
                code = str(data.get('errorCode') or 'UNKNOWN_ERROR')
                desc = str(data.get('errorDescription') or '')
                if 'ZERO_BALANCE' in code:
                    raise RuCaptchaBalanceError(tr('Баланс RuCaptcha исчерпан (ERROR_ZERO_BALANCE)'))
                else:
                    raise RuCaptchaError(f'{code}: {desc}'.strip(': '))
            else:
                return data
    async def get_balance(self) -> float:
        data = await self._post('getBalance', {})
        try:
            return float(data.get('balance'))
        except (ValueError, TypeError) as e:
            raise RuCaptchaError(tr('Некорректный формат баланса: {value}', value=data.get('balance'))) from e
    async def solve_recaptcha_v2(self, sitekey: str, pageurl: str, timeout: float=DEFAULT_TIMEOUT, poll_interval: float=POLL_INTERVAL) -> str:
        # irreducible cflow, using cdg fallback
        # ***<module>.RuCaptchaClient.solve_recaptcha_v2: Failure: Compilation Error
        if not self.api_key:
            raise RuCaptchaError(tr('API-ключ RuCaptcha не указан'))
        else:
            created = await self._post('createTask', {'task': {'type': 'RecaptchaV2TaskProxyless', 'websiteURL': pageurl, 'websiteKey': sitekey}})
            task_id = created.get('taskId')
            if not task_id:
                raise RuCaptchaError(tr('RuCaptcha не вернул ID задачи'))
            else:
                logger.info(f'[RuCaptcha] Task {task_id} created for {pageurl}')
                start_time = time.monotonic()
                await asyncio.sleep(min(10.0, poll_interval * 2))
            while time.monotonic() - start_time < timeout:
                data = await self._post('getTaskResult', {'taskId': task_id})
                    if data.get('status') == 'ready':
                        token = str((data.get('solution') or {}).get('gRecaptchaResponse') or '')
                        if token:
                            logger.info(f'[RuCaptcha] Task {task_id} solved successfully')
                            return token
                        else:
                            raise RuCaptchaError(tr('RuCaptcha вернул пустое решение'))
                    await asyncio.sleep(poll_interval)
                raise RuCaptchaTimeoutError(tr('Превышено время ожидания решения капчи ({timeout}с)', timeout=timeout))
                    except RuCaptchaNetworkError as e:
                            logger.warning(f'[RuCaptcha] polling task {task_id}: {e}')
                            await asyncio.sleep(poll_interval)
                                pass