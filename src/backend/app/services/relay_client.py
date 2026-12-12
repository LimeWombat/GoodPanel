# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/relay_client.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import asyncio
import base64
import binascii
import logging
import re
from typing import Any, Dict, Optional
import httpx
from app.core.background import spawn
from app.core.config import settings
from app.core.log_context import log_context
logger = logging.getLogger(__name__)
TOKEN = '[A-Za-z0-9_-]{1,128}'
ALLOWED = re.compile(f'api/v1/webhooks/(?:plati/(?:form|precheck|message)/{TOKEN}|ggsel/debate-message(?:/{TOKEN})?)')
FORWARD_HEADERS = {'x-signature', 'x-hub-signature-256', 'content-type', 'user-agent', 'x-webhook-secret'}
POLL_WAIT_S = 25
POLL_TIMEOUT_S = POLL_WAIT_S + 15.0
RUN_TIMEOUT_S = 9.0
MAX_PAUSE_S = 30.0
MAX_PARALLEL = 8
def next_pause(pause: float) -> float:
    return min(max(pause, 0.5) * 2, MAX_PAUSE_S)
def marketplace_of(path: str) -> str:
    return 'plati' if '/plati/' in path else 'ggsel' if '/ggsel/' in path else ''
def _hub_client() -> httpx.AsyncClient:
    return httpx.AsyncClient(base_url=settings.HUB_URL.rstrip('/'), timeout=httpx.Timeout(POLL_TIMEOUT_S))
def _app() -> Any:
    from app.main import app
    return app
class RelayClient:
    # ***<module>.RelayClient: Failure: Different bytecode
    def _loop(self) -> None:
        # ***<module>.RelayClient.__init__, None: Failure: Missing bytecode
        self._task = None
        self._busy = asyncio.Semaphore(MAX_PARALLEL)
        self.last_ok = 0.0
        # ***<module>.RelayClient.start, None: Failure: Missing bytecode
        if self._task and (not self._task.done()):
            return
        else:
            if settings.EDITION != 'windows' or not settings.BACKGROUND_WORKERS_ENABLED:
                return None
            else:
                self._task = spawn(self._loop(), name='relay-client')
        # ***<module>.RelayClient.stop, None: Failure: Missing bytecode
        if self._task:
            self._task.cancel()
            self._task = None
        # irreducible cflow, using cdg fallback
        # ***<module>.RelayClient._loop: Failure: Compilation Error
        pause = 0.0
        async with _hub_client() as hub:
                    got = await self.ask_once(hub)
                        if got is None:
                            await asyncio.sleep(30)
                        pause = 0.0
                        except (httpx.HTTPError, ValueError) as e:
                                pause = next_pause(pause)
                                logger.warning('[Relay] the hub does not answer (%s): again in %.0f s', type(e).__name__, pause)
                                await asyncio.sleep(pause)
                                    pass
                            except Exception:
                                pause = next_pause(pause)
                                logger.exception('[Relay] long poll failed: again in %.0f s', pause)
                                await asyncio.sleep(pause)
                                    pass
    async def ask_once(self, hub: httpx.AsyncClient) -> Optional[bool]:
        from app.services import licence
        key = (settings.LICENCE_KEY or '').strip()
        if not key or not licence.relay_url():
            return None
        else:
            res = await hub.post('/v1/relay/next', json={'key': key, 'install_id': licence.install_id(), 'wait': POLL_WAIT_S})
            if res.status_code in [403, 404]:
                logger.warning('[Relay] the hub refused the mailbox (%s): %s', res.status_code, res.text[:200])
                return
            else:
                res.raise_for_status()
                self.last_ok = asyncio.get_running_loop().time()
                answer = res.json()
                call = answer.get('call') if isinstance(answer, dict) else None
                if not isinstance(call, dict):
                    return False
                else:
                    await self._busy.acquire()
                    spawn(self._serve(hub, key, call), name=f"relay-call-{str(call.get('id'))[:8]}")
                    return True
    async def _serve(self, hub: httpx.AsyncClient, key: str, call: Dict[str, Any]) -> None:
        # irreducible cflow, using cdg fallback
        try:
            path = str(call.get('path') or '')
            with log_context(marketplace=marketplace_of(path) or None, relay_call=str(call.get('id') or '')[:12]):
                status, content_type, body = await self.run(call)
                await self._answer(hub, key, str(call.get('id') or ''), status, content_type, body)
        except (httpx.HTTPError, ValueError):
            logger.warning('[Relay] the answer did not reach the hub', exc_info=True)
        finally:
            self._busy.release()
    async def run(self, call: Dict[str, Any]) -> tuple[int, str, bytes]:
        path = str(call.get('path') or '')
        if call.get('method') not in ('GET', 'POST') or not ALLOWED.fullmatch(path):
            logger.warning('[Relay] a call outside the list is not run: %s', path[:80])
            return (404, 'application/json', b'{"detail":"Not found"}')
        else:
            try:
                body = base64.b64decode(str(call.get('body_b64') or '').encode(), validate=True)
            except (binascii.Error, ValueError):
                return (400, 'application/json', b'{"detail":"Bad body"}')
            headers = {str(k).lower(): str(v) for k, v in (call.get('headers') or {}).items() if str(k).lower() in FORWARD_HEADERS}
            url = f'/{path}' + (f"?{call['query']}" if call.get('query') else '')
            transport = httpx.ASGITransport(app=_app(), client=('127.0.0.1', 0))
            try:
                async with httpx.AsyncClient(transport=transport, base_url='http://panel', timeout=httpx.Timeout(RUN_TIMEOUT_S + 5.0)) as local:
                    res = await asyncio.wait_for(local.request(str(call['method']), url, content=body, headers=headers), RUN_TIMEOUT_S)
            except asyncio.TimeoutError:
                logger.error('[Relay] %s did not finish in %.0f s', path.rsplit('/', 1)[0], RUN_TIMEOUT_S)
                return (504, 'application/json', b'{"detail":"Panel was too slow"}')
            logger.info('[Relay] %s -> %s', path.rsplit('/', 1)[0], res.status_code)
            return (res.status_code, res.headers.get('content-type', 'application/json'), res.content)
    async def _answer(self, hub: httpx.AsyncClient, key: str, call_id: str, status: int, content_type: str, body: bytes) -> None:
        from app.services import licence
        res = await hub.post(f'/v1/relay/answer/{call_id}', json={'key': key, 'install_id': licence.install_id(), 'status': status, 'content_type': content_type[:100], 'body_b64': base64.b64encode(body).decode()})
        if res.status_code == 404:
            logger.info('[Relay] call %s was closed at the hub', call_id[:8])
            return
        else:
            res.raise_for_status()
relay_client = RelayClient()