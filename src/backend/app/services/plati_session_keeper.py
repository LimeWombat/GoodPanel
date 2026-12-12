# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/plati_session_keeper.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import asyncio
import json
import logging
import time
from typing import Dict, Optional, Tuple
import httpx
from sqlalchemy import select
from app.core import service_health
from app.core.background import spawn
from app.core.crypto import decrypt_secret, encrypt_secret
from app.core.i18n import tr
from app.db.session import async_session_factory
from app.models.marketplace_account import MarketplaceAccount
from app.services import plati_session_trace
from app.services.ggsel_session_keeper import build_cookie_header, parse_cookie_header
logger = logging.getLogger(__name__)
PING_URL = 'https://my.digiseller.com/inside/account.asp'
CHECK_EVERY_SECONDS = 1200
RETRY_SECONDS = 300
MIN_GAP_SECONDS = 60
CONFIRM_ATTEMPTS = 5
CONFIRM_PAUSE_SECONDS = 1.0
NOTIFY_EVERY_SECONDS = 21600
TRANSIENT_ALERT_AFTER = 3
TRANSIENT_STATUSES = {504, 429, 502, 503}
SERVICE_ID = 'plati_session'
LOGIN_GAP_SECONDS = 1800
WEBMONEY_BLOCK_SECONDS = 86400
def parse_plati_credentials(raw: Optional[str]) -> Dict[str, object]:
    # irreducible cflow, using cdg fallback
    # ***<module>.parse_plati_credentials: Failure: Compilation Error
    raw = (raw or '').strip()
    if not raw:
        return {}
    else:
        if raw.startswith('{') and raw.endswith('}'):
            pass
    parsed = json.loads(raw)
    if isinstance(parsed, dict):
        return parsed
        return {'api_key': raw}
            except ValueError:
                    pass
def merge_plati_cookies(current_credentials: str, cookies: str) -> str:
    data = parse_plati_credentials(current_credentials)
    jar = parse_cookie_header(str(data.get('cookies') or ''))
    for name, value in parse_cookie_header(cookies).items():
        prefix = f'{name}='
        jar[name] = value[len(prefix):] if value.startswith(prefix) else value
    data['cookies'] = build_cookie_header(jar)
    return json.dumps(data, ensure_ascii=False)
def merge_plati_login(current_credentials: str, login_creds: dict) -> str:
    data = parse_plati_credentials(current_credentials)
    existing_login = data.get('panel_login')
    login_dict = dict(existing_login) if isinstance(existing_login, dict) else {}
    for key in ['login', 'password', 'rucaptcha_key']:
        val = str(login_creds.get(key) or '').strip()
        if val:
            login_dict[key] = val
    data['panel_login'] = login_dict
    return json.dumps(data, ensure_ascii=False)
class PlatiSessionKeeper:
    _task: Optional[asyncio.Task] = None
    _lock: Optional[asyncio.Lock] = None
    _last_attempt: float = 0.0
    _last_notify: float = 0.0
    _transient_failures: int = 0
    _last_login: Dict[int, float] = {}
    last_error: Optional[str] = None
    transport: Optional[httpx.AsyncBaseTransport] = None
    @classmethod
    def _get_lock(cls) -> asyncio.Lock:
        if cls._lock is None:
            cls._lock = asyncio.Lock()
        return cls._lock
    @classmethod
    async def check_session(cls, cookie_header: str, proxy: Optional[str]=None) -> Tuple[Optional[bool], Optional[str]]:
        # ***<module>.PlatiSessionKeeper.check_session: Failure: Different bytecode
        alive, rotated = await cls._check_session_once(cookie_header, proxy)
        if alive is not False or not cookie_header.strip():
            return (alive, rotated)
        else:
            logger.info('[PlatiSession] session rejected once; confirming with original cookies')
            for _ in range(CONFIRM_ATTEMPTS - 1):
                await asyncio.sleep(CONFIRM_PAUSE_SECONDS)
                alive, rotated = await cls._check_session_once(cookie_header, proxy)
                if alive is not False:
                    return (alive, rotated)
            return (alive, rotated)
    @classmethod
    async def _check_session_once(cls, cookie_header: str, proxy: Optional[str]=None) -> Tuple[Optional[bool], Optional[str]]:
        # irreducible cflow, using cdg fallback
        # ***<module>.PlatiSessionKeeper._check_session_once: Failure: Compilation Error
        jar = parse_cookie_header(cookie_header)
        if not jar:
            return (False, None)
        else:
            headers = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/153.0.0.0 Safari/537.36', 'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8'}
            cookies = httpx.Cookies()
            for name, value in jar.items():
                cookies.set(name, value, domain='my.digiseller.com', path='/')
            async with httpx.AsyncClient(proxy=proxy, transport=cls.transport, timeout=15.0, headers=headers, cookies=cookies, follow_redirects=True) as client:
                res = await client.get(PING_URL)
                rotated = {c.name: c.value for c in client.cookies.jar if c.value}
                        if res.status_code in TRANSIENT_STATUSES or res.status_code == 403:
                            logger.warning(f'[PlatiSession] ping answered {res.status_code} for {res.url}')
                            return (None, None)
                        else:
                            if res.status_code != 200:
                                await asyncio.to_thread(plati_session_trace.record, res, jar, plati_session_trace.names_set_by(res))
                                return (False, None)
                            else:
                                text_lower = res.text.lower()
                                has_login_field = 'placeholder=\"логин\"' in text_lower or 'placeholder=\'логин\'' in text_lower
                                has_password_field = 'id=\"password\"' in text_lower or 'id=\'password\'' in text_lower or 'name=\"password\"' in text_lower or ('name=\'password\'' in text_lower)
                                if 'ad.asp' in str(res.url) or has_login_field or has_password_field:
                                    await asyncio.to_thread(plati_session_trace.record, res, jar, plati_session_trace.names_set_by(res))
                                    return (False, None)
                                else:
                                    fresh = None
                                    if rotated:
                                        merged = dict(jar)
                                        merged.update(rotated)
                                        candidate = build_cookie_header(merged)
                                        if candidate != build_cookie_header(jar):
                                            fresh = candidate
                                    return (True, fresh)
                except httpx.HTTPError:
                        return (None, None)
    @classmethod
    async def is_session_alive(cls, cookie_header: str, proxy: Optional[str]=None) -> bool:
        alive, _ = await cls.check_session(cookie_header, proxy)
        return alive is True
    @classmethod
    async def refresh_now(cls, force: bool=False) -> bool:
        # irreducible cflow, using cdg fallback
        # ***<module>.PlatiSessionKeeper.refresh_now: Failure: Compilation Error
        async with cls._get_lock():
            t = time.time()
            if not force and t - cls._last_attempt < MIN_GAP_SECONDS:
                return False
                cls._last_attempt = t
                any_active = False
                async with async_session_factory() as db:
                    accounts = (await db.execute(select(MarketplaceAccount).where(MarketplaceAccount.marketplace == 'digiseller', MarketplaceAccount.is_active == True))).scalars().all()
                    for acc in accounts:
                            raw = decrypt_secret(acc.credentials_encrypted) if acc.credentials_encrypted else None
                            data = parse_plati_credentials(raw)
                            from app.services.plati_auto_login import has_plati_login
                            panel_login = data.get('panel_login')
                            can_login = has_plati_login(panel_login)
                            cookies_str = str(data.get('cookies') or '').strip()
                            if not cookies_str and (not can_login):
                                    continue
                            alive = False
                            if cookies_str:
                                alive, rotated = await cls.check_session(cookies_str)
                                if alive and rotated:
                                        data['cookies'] = rotated
                                        acc.credentials_encrypted = encrypt_secret(json.dumps(data, ensure_ascii=False))
                            if alive is None:
                                cls._transient_failures += 1
                                logger.warning(f'[PlatiSession] account #{acc.id}: ping inconclusive ({cls._transient_failures})')
                                if cls._transient_failures >= TRANSIENT_ALERT_AFTER:
                                    text = tr('my.digiseller.com не отвечает несколько проверок подряд')
                                    cls.last_error = text
                                    service_health.record_error(SERVICE_ID, text)
                                    await cls._notify(f'⚠️ {text}')
                                any_active = any_active or bool(cookies_str)
                                continue
                            if alive:
                                cls._transient_failures = 0
                                cls.last_error = None
                                any_active = True
                                service_health.record_ok(SERVICE_ID, note=tr('сессия my.digiseller.com активна'))
                                logger.info(f'[PlatiSession] session of account #{acc.id} is alive (ping ok)')
                                continue
                            if can_login:
                                fresh_cookies = await cls._auto_login(acc.id, dict(panel_login))
                                if fresh_cookies:
                                    data['cookies'] = fresh_cookies
                                    acc.credentials_encrypted = encrypt_secret(json.dumps(data, ensure_ascii=False))
                                    cls._transient_failures = 0
                                    cls.last_error = None
                                    any_active = True
                                    service_health.record_ok(SERVICE_ID, note=tr('сессия my.digiseller.com обновлена автовходом'))
                                text = tr('Не удалось подтвердить или восстановить сессию my.digiseller.com (аккаунт #{id}). Вставьте свежие cookie из браузера или проверьте настройки автовхода.', id=acc.id)
                                cls.last_error = text
                                service_health.record_error(SERVICE_ID, text)
                                await cls._notify(f'⚠️ {text}')
                            await db.commit()
                                    return any_active
    @classmethod
    async def _auto_login(cls, account_id: int, creds: Dict[str, str]) -> Optional[str]:
        # ***<module>.PlatiSessionKeeper._auto_login: Failure: Different control flow
        from app.services import plati_auto_login
        t = time.time()
        if t - cls._last_login.get(account_id, 0.0) < LOGIN_GAP_SECONDS:
            logger.warning(f'[PlatiSession] account #{account_id}: auto-login skipped (ran recently)')
            return
        else:
            cls._last_login[account_id] = t
            logger.info(f'[PlatiSession] account #{account_id}: logging in to my.digiseller.com via RuCaptcha')
            try:
                cookies = await plati_auto_login.login(creds, transport=cls.transport)
            except (plati_auto_login.LoginError, httpx.HTTPError) as e:
                if isinstance(e, plati_auto_login.WebMoneyLoginRequired):
                    cls._last_login[account_id] = t + WEBMONEY_BLOCK_SECONDS - LOGIN_GAP_SECONDS
                text = tr('Автовход Plati (аккаунт #{account_id}) не удался: {e}', account_id=account_id, e=e)
                logger.warning(f'[PlatiSession] {text}')
                service_health.record_error(SERVICE_ID, text)
                await cls._notify(f'⚠️ {text}')
            else:
                alive, rotated = await cls.check_session(cookies)
                if alive is None:
                    logger.warning(f'[PlatiSession] account #{account_id}: login verification inconclusive')
                    return
                else:
                    if alive is False:
                        logger.warning(f'[PlatiSession] account #{account_id}: login ok but session not accepted')
                        text = tr('Автовход Plati (аккаунт #{account_id}): вход прошёл, но сессия не принята', account_id=account_id)
                        service_health.record_error(SERVICE_ID, text)
                        await cls._notify(f'⚠️ {text}')
                        return
                    else:
                        logger.info(f'[PlatiSession] account #{account_id}: logged in successfully')
                        await cls._notify_info(tr('🔑 Сессия Plati (аккаунт #{account_id}) успешно обновлена автовходом', account_id=account_id))
                        return rotated or cookies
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
            logger.warning(f'[PlatiSession] Telegram notify failed: {e}')
            return
    @classmethod
    async def _loop(cls) -> None:
        # irreducible cflow, using cdg fallback
        # ***<module>.PlatiSessionKeeper._loop: Failure: Different control flow
        if False:
            try:
                await cls.refresh_now(force=True)
            except Exception as e:
                logger.warning(f'[PlatiSession] refresh failed: {e}')
            await asyncio.sleep(RETRY_SECONDS if cls.last_error else CHECK_EVERY_SECONDS)
    @classmethod
    async def start(cls) -> None:
        if cls._task is None or cls._task.done():
            cls._task = spawn(cls._loop(), name='plati-session-keeper')
    @classmethod
    async def stop(cls) -> None:
        if cls._task:
            cls._task.cancel()
            cls._task = None