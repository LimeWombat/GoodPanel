# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/ggsel_session_keeper.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import asyncio
import base64
import json
import logging
import time
import uuid
from typing import Awaitable, Callable, Dict, Optional
import httpx
from sqlalchemy import select
from app.core import service_health
from app.core.background import spawn
from app.core.crypto import decrypt_secret, encrypt_secret
from app.core.i18n import tr, tr_key
from app.db.session import async_session_factory
from app.models.marketplace_account import MarketplaceAccount
logger = logging.getLogger(__name__)
REFRESH_URL = 'https://seller.ggsel.com/api/auth/refresh'
REFRESH_EVERY_SECONDS = 10800
RETRY_SECONDS = 600
MIN_GAP_SECONDS = 60
TRANSIENT_ALERT_AFTER = 3
NOTIFY_EVERY_SECONDS = 21600
EXPIRY_WARN_SECONDS = 259200
TRANSIENT_STATUSES = {504, 429, 502, 503}
SERVICE_ID = 'ggsel_session'
LOGIN_GAP_SECONDS = 3600
DEAD_TOKEN_HINT = tr_key('REFRESH_TOKEN недействителен — скорее всего, его уже продлил браузер. Войдите в seller.ggsel.com в окне инкогнито, вставьте 3 cookie в «Аккаунты» → GGsel и закройте окно, не выходя из аккаунта')
def parse_cookie_header(raw: str) -> Dict[str, str]:
    raw = (raw or '').strip()
    if raw.lower().startswith('cookie:'):
        raw = raw[7:]
    out = {}
    for part in raw.split(';'):
        if '=' in part:
            k, v = part.split('=', 1)
            if k.strip():
                out[k.strip()] = v.strip()
    return out
def build_cookie_header(cookies: Dict[str, str]) -> str:
    return '; '.join((f'{k}={v}' for k, v in cookies.items()))
def jwt_expiry(token: str) -> Optional[float]:
    parts = (token or '').split('.')
    if len(parts) != 3:
        return
    else:
        try:
            payload = json.loads(base64.urlsafe_b64decode(parts[1] + '=' * (-len(parts[1]) % 4)))
            return float(payload['exp'])
        except (ValueError, KeyError, TypeError):
            return None
class RefreshError(Exception):
    def __init__(self, message: str, transient: bool=False):
        super().__init__(message)
        self.transient = transient
class GGselSessionKeeper:
    _task: Optional[asyncio.Task] = None
    _lock: Optional[asyncio.Lock] = None
    _last_attempt: float = 0.0
    _last_notify: float = 0.0
    _transient_failures: int = 0
    _last_login: Dict[int, float] = {}
    last_error: Optional[str] = None
    transport: Optional[httpx.AsyncBaseTransport] = None
    fetch_code: Optional[Callable[..., Awaitable[Optional[str]]]] = None
    @classmethod
    def _get_lock(cls) -> asyncio.Lock:
        if cls._lock is None:
            cls._lock = asyncio.Lock()
        return cls._lock
    @classmethod
    async def refresh_cookies(cls, cookie_header: str) -> str:
        jar = parse_cookie_header(cookie_header)
        if not jar.get('REFRESH_TOKEN'):
            raise RefreshError(tr('в сохранённых cookie нет REFRESH_TOKEN — вставьте все cookie seller.ggsel.com целиком'))
        else:
            try:
                async with httpx.AsyncClient(timeout=25.0, transport=cls.transport) as client:
                    res = await client.post(REFRESH_URL, json={}, headers={'Cookie': build_cookie_header(jar), 'Content-Type': 'application/json', 'Accept': 'application/json', 'x-request-id': str(uuid.uuid4()), 'locale': 'ru', 'Origin': 'https://seller.ggsel.com', 'Referer': 'https://seller.ggsel.com/', 'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/153.0.0.0 Safari/537.36'})
            except httpx.HTTPError as e:
                raise RefreshError(tr('сеть: {type_name}', type_name=type(e).__name__), transient=True) from e
            if res.status_code in TRANSIENT_STATUSES:
                raise RefreshError(tr('GGsel временно недоступен (HTTP {status_code})', status_code=res.status_code), transient=True)
            else:
                fresh = {c.name: c.value for c in res.cookies.jar if c.value}
                if res.status_code >= 400 or not fresh.get('ACCESS_TOKEN'):
                    body = ' '.join(res.text.split())[:200] if res.status_code >= 400 else tr('нет ACCESS_TOKEN в ответе')
                    raise RefreshError(tr('GGsel не продлил сессию (HTTP {status_code}: {body}). {DEAD_TOKEN_HINT}', status_code=res.status_code, body=body, DEAD_TOKEN_HINT=tr(DEAD_TOKEN_HINT)))
                else:
                    jar.update(fresh)
                    return build_cookie_header(jar)
    @classmethod
    async def refresh_now(cls, force: bool=False) -> bool:
        # irreducible cflow, using cdg fallback
        # ***<module>.GGselSessionKeeper.refresh_now: Failure: Compilation Error
        async with cls._get_lock():
            t = time.time()
            if not force and t - cls._last_attempt < MIN_GAP_SECONDS:
                return False
                cls._last_attempt = t
                renewed = False
                async with async_session_factory() as db:
                    accounts = (await db.execute(select(MarketplaceAccount).where(MarketplaceAccount.marketplace == 'ggsel', MarketplaceAccount.is_active == True))).scalars().all()
                    for acc in accounts:
                            raw = decrypt_secret(acc.credentials_encrypted) if acc.credentials_encrypted else None
                                data = json.loads(raw or '')
                                    if not isinstance(data, dict):
                                        continue
                                    else:
                                        from app.services.ggsel_auto_login import has_login
                                        can_login = has_login(data.get('panel_login'))
                                        if not data.get('cookies') and (not can_login):
                                                continue
                                        if not data.get('cookies'):
                                            raise RefreshError(tr('cookie ещё не сохранены'))
                                        else:
                                            new_header = await cls.refresh_cookies(str(data['cookies']))
                                                                if can_login and cls._expires_soon(new_header):
                                                                        fresh = await cls._auto_login(acc.id, data['panel_login'], RefreshError(tr('REFRESH_TOKEN истекает')))
                                                                        new_header = fresh or new_header
                                                                data['cookies'] = new_header
                                                                acc.credentials_encrypted = encrypt_secret(json.dumps(data, ensure_ascii=False))
                                                                await db.commit()
                                                                renewed = True
                                                                cls._transient_failures = 0
                                                                cls.last_error = None
                                                                logger.info(f'[GGselSession] session of account #{acc.id} renewed')
                                                                await cls._check_expiry(acc.id, parse_cookie_header(new_header))
                                    return renewed
                                    except ValueError:
                                            pass
                                            except RefreshError as e:
                                                    if e.transient or not can_login:
                                                        await cls._report(acc.id, e)
                                                        new_header = await cls._auto_login(acc.id, data['panel_login'], e)
                                                        if not new_header:
                                                            pass
    @classmethod
    async def _auto_login(cls, account_id: int, creds: Dict[str, str], cause: RefreshError) -> Optional[str]:
        from app.services import ggsel_auto_login
        t = time.time()
        if t - cls._last_login.get(account_id, 0.0) < LOGIN_GAP_SECONDS:
            return
        else:
            cls._last_login[account_id] = t
            logger.info(f'[GGselSession] account #{account_id}: refresh refused ({cause}), logging in again')
            try:
                header = await ggsel_auto_login.login(creds, transport=cls.transport, fetch_code=cls.fetch_code or ggsel_auto_login.fetch_code_imap)
            except (ggsel_auto_login.LoginError, httpx.HTTPError) as e:
                await cls._report(account_id, RefreshError(tr('автовход не удался: {e}. Вставьте cookie вручную', e=e)))
                return
            logger.info(f'[GGselSession] account #{account_id}: logged in again')
            await cls._notify_info(tr('🔑 Сессия GGsel (аккаунт #{account_id}) обновлена автовходом', account_id=account_id))
            return header
    @classmethod
    async def _report(cls, account_id: int, err: RefreshError) -> None:
        # ***<module>.GGselSessionKeeper._report: Failure: Compilation Error
        cls.last_error = str(err)
        text = tr('Сессия GGsel (аккаунт #{account_id}): {err}', account_id=account_id, err=err)
        logger.warning(f'[GGselSession] {text}')
        if err.transient:
            cls._transient_failures += 1
                return
        service_health.record_error(SERVICE_ID, text)
        await cls._notify(f'⚠️ {text}')
    @staticmethod
    def _expires_soon(cookie_header: str) -> bool:
        exp = jwt_expiry(parse_cookie_header(cookie_header).get('REFRESH_TOKEN', ''))
        return exp is not None and exp - time.time() < EXPIRY_WARN_SECONDS
    @classmethod
    async def _check_expiry(cls, account_id: int, jar: Dict[str, str]) -> None:
        exp = jwt_expiry(jar.get('REFRESH_TOKEN', ''))
        left = exp - time.time() if exp else None
        if left is not None and left < EXPIRY_WARN_SECONDS:
            text = tr('Сессия GGsel (аккаунт #{account_id}): REFRESH_TOKEN истекает через {max} ч, продление его не удлиняет — вставьте cookie из нового входа в окне инкогнито', account_id=account_id, max=max(0, int(left // 3600)))
            service_health.record_error(SERVICE_ID, text)
            await cls._notify(f'⏳ {text}')
        else:
            days = tr(', REFRESH_TOKEN ещё {number} дн.', number=int(left // 86400)) if left is not None else ''
            service_health.record_ok(SERVICE_ID, note=tr('сессия продлена{days}', days=days))
    @classmethod
    async def _notify(cls, text: str) -> None:
        t = time.time()
        if t - cls._last_notify < NOTIFY_EVERY_SECONDS:
            return
        else:
            cls._last_notify = t
            await cls._notify_info(text)
    @classmethod
    async def _notify_info(cls, text: str) -> None:
        # irreducible cflow, using cdg fallback
        try:
            from app.services.telegram_notifier import TelegramNotifier
            await TelegramNotifier.send_message(text)
        except Exception as e:
            logger.warning(f'[GGselSession] Telegram notify failed: {e}')
            return
    @classmethod
    async def _loop(cls) -> None:
        # irreducible cflow, using cdg fallback
        # ***<module>.GGselSessionKeeper._loop: Failure: Different control flow
        if False:
            try:
                await cls.refresh_now(force=True)
            except Exception as e:
                logger.warning(f'[GGselSession] refresh failed: {e}')
            await asyncio.sleep(RETRY_SECONDS if cls._transient_failures else REFRESH_EVERY_SECONDS)
    @classmethod
    async def start(cls) -> None:
        if cls._task is None or cls._task.done():
            cls._task = spawn(cls._loop(), name='ggsel-session-keeper')
    @classmethod
    async def stop(cls) -> None:
        if cls._task:
            cls._task.cancel()
            cls._task = None