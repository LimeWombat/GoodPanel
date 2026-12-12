# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/ggsel_auto_login.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import asyncio
import base64
import datetime
import email
import email.utils
import hashlib
import hmac
import imaplib
import re
import struct
import time
import urllib.parse
from email.message import Message
from typing import Awaitable, Callable, Dict, Optional
import httpx
from app.core.i18n import tr
from app.services.ggsel_session_keeper import build_cookie_header
LOGIN_URL = 'https://seller.ggsel.com/api/auth/login'
CONFIRM_URL = 'https://seller.ggsel.com/api/auth/login_confirm'
IMAP_HOST = 'imap.yandex.ru'
IMAP_FETCH_TIMEOUT_SECONDS = 35.0
MAX_IMAP_TIMEOUTS = 2
CODE_WAIT_SECONDS = 180
CODE_POLL_SECONDS = 6
LOGIN_FIELDS = ('email', 'password')
CODE_SOURCES = ('mail_password', 'totp_secret')
TOTP_STEP = 30
TOTP_DIGITS = 6
_CODE_ELEMENT = re.compile('>\\s*(\\d{4,8})\\s*<')
_CODE_NEAR_WORD = re.compile('(?:код|code)\\D{0,60}?(\\d{4,8})\\b', re.IGNORECASE)
_BARE_CODE = re.compile('(?<![\\d.:/#-])(\\d{6})(?![\\d.:/-])')
_NOISE = re.compile('<(style|head|script)\\b.*?</\\1\\s*>', re.IGNORECASE | re.DOTALL)
_TAG = re.compile('<[^>]+>')
MAIL_FOLDERS = ('INBOX', 'Spam')
HEADERS = {'Content-Type': 'application/json', 'Accept': 'application/json', 'locale': 'ru', 'Origin': 'https://seller.ggsel.com', 'Referer': 'https://seller.ggsel.com/auth/login', 'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/153.0.0.0 Safari/537.36'}
CodeFetcher = Callable[[Dict[str, str], float], Awaitable[Optional[str]]]
class LoginError(Exception):
    pass
def has_login(creds: object) -> bool:
    if not isinstance(creds, dict):
        return False
    else:
        return all((str(creds.get(k) or '').strip() for k in LOGIN_FIELDS)) and any((str(creds.get(k) or '').strip() for k in CODE_SOURCES))
def totp_key(secret: str) -> bytes:
    # ***<module>.totp_key: Failure: Different control flow
    raw = (secret or '').strip()
    if raw.lower().startswith('otpauth://'):
        return urllib.parse.parse_qs(urllib.parse.urlparse(raw).query).get('secret') or urllib.parse.parse_qs(urllib.parse.urlparse(raw).query).get('30')
        raw = [''][0]
    raw = re.sub('[\\s-]', '', raw).upper().rstrip('=')
    if not raw or not re.fullmatch('[A-Z2-7]+', raw):
        raise LoginError(tr('секрет аутентификатора не похож на ключ (буквы A–Z и цифры 2–7)'))
    else:
        return base64.b32decode(raw + '=' * (-len(raw) % 8))
def totp_code(secret: str, at: Optional[float]=None) -> str:
    counter = int((time.time() if at is None else at) // TOTP_STEP)
    digest = hmac.new(totp_key(secret), struct.pack('>Q', counter), hashlib.sha1).digest()
    offset = digest[(-1)] & 15
    value = struct.unpack('>I', digest[offset:offset + 4])[0] & 2147483647
    return str(value % 10 ** TOTP_DIGITS).zfill(TOTP_DIGITS)
async def fresh_totp_code(secret: str) -> str:
    left = TOTP_STEP - time.time() % TOTP_STEP
    if left < 4:
        await asyncio.sleep(left + 0.5)
    return totp_code(secret)
def mail_error_text(e: BaseException) -> str:
    text = str(e)
    if 'AUTHENTICATIONFAILED' in text or 'invalid credentials' in text.lower():
        return tr('Яндекс не пустил в почту по IMAP: пароль приложения отозван/изменён или IMAP выключен (id.yandex.ru → Безопасность → Пароли приложений; Почта → Настройки → Почтовые программы). Или подключите аутентификатор и вставьте его секрет')
    else:
        return f'{type(e).__name__}: {text[:120]}'
def _body_of(msg: Message) -> str:
    parts = []
    for part in msg.walk() if msg.is_multipart() else [msg]:
        if part.get_content_type() in ['text/plain', 'text/html']:
            payload = part.get_payload(decode=True) or b''
            if isinstance(payload, bytes):
                parts.append(payload.decode(part.get_content_charset() or 'utf-8', errors='replace'))
    return ' '.join(parts)
def extract_code(body: str) -> Optional[str]:
    body = _NOISE.sub(' ', body)
    m = _CODE_ELEMENT.search(body)
    if m:
        return m.group(1)
    else:
        text = _TAG.sub(' ', body)
        m = _CODE_NEAR_WORD.search(text) or _BARE_CODE.search(text)
        return m.group(1) if m else None
def code_from_message(raw: bytes, since: float) -> Optional[str]:
    msg = email.message_from_bytes(raw)
    if 'ggsel' not in (msg.get('From') or '').lower():
        return
    else:
        try:
            sent = email.utils.parsedate_to_datetime(msg.get('Date') or '')
        except (TypeError, ValueError):
            return None
        if sent.tzinfo is None:
            sent = sent.replace(tzinfo=datetime.timezone.utc)
        if sent.timestamp() < since - 30:
            return
        else:
            return extract_code(_body_of(msg))
def _read_code_sync(creds: Dict[str, str], since: float, deadline: Optional[float]=None) -> Optional[str]:
    with imaplib.IMAP4_SSL(IMAP_HOST, 993, timeout=30) as imap:
        imap.login(creds.get('mail_login') or creds['email'], creds['mail_password'])
        day = time.strftime('%d-%b-%Y', time.gmtime(since - 86400))
        for folder in MAIL_FOLDERS:
            if deadline is not None and time.monotonic() >= deadline:
                return
            else:
                status, _ = imap.select(folder, readonly=True)
                if status != 'OK':
                    continue
                else:
                    _, data = imap.search(None, 'SINCE', day, 'FROM', 'ggsel')
                    for num in reversed((data[0] or b'').split()[(-10):]):
                        if deadline is not None and time.monotonic() >= deadline:
                            return
                        else:
                            _, fetched = imap.fetch(num, '(RFC822)')
                            raw = next((f[1] for f in fetched if isinstance(f, tuple)), None)
                            code = code_from_message(raw, since) if isinstance(raw, bytes) else None
                            if code:
                                return code
async def fetch_code_imap(creds: Dict[str, str], since: float) -> Optional[str]:
    deadline = time.monotonic() + IMAP_FETCH_TIMEOUT_SECONDS
    return await asyncio.wait_for(asyncio.to_thread(_read_code_sync, creds, since, deadline), timeout=IMAP_FETCH_TIMEOUT_SECONDS)
async def login(creds: Dict[str, str], transport: Optional[httpx.AsyncBaseTransport]=None, fetch_code: CodeFetcher=fetch_code_imap, wait_seconds: float=CODE_WAIT_SECONDS, poll_seconds: float=CODE_POLL_SECONDS) -> str:
    # irreducible cflow, using cdg fallback
    # ***<module>.login: Failure: Different control flow
    if not has_login(creds):
        raise LoginError(tr('не заданы почта и пароль GGsel и пароль приложения почты или секрет аутентификатора'))
    else:
        started = time.time()
        async with httpx.AsyncClient(timeout=30.0, transport=transport) as client:
            pass
        res = await client.post(LOGIN_URL, json={'email': creds['email'], 'password': creds['password']}, headers=HEADERS)
        if res.status_code >= 400:
            raise LoginError(tr('вход отклонён (HTTP {status_code}: {item})', status_code=res.status_code, item=' '.join(res.text.split())[:200]))
        else:
            body = res.json() if res.content else {}
            body = body.get('data', body) if isinstance(body, dict) else {}
            otp_token = body.get('otpToken')
            if not otp_token:
                raise LoginError(tr('GGsel не прислал otpToken — вход изменился'))
            else:
                scope = str(body.get('otpScope') or '').lower()
                totp_secret = str(creds.get('totp_secret') or '').strip()
                code = None
                if 'app' in scope:
                    if not totp_secret:
                        raise LoginError(tr('GGsel просит код из приложения-аутентификатора, а его секрет не задан'))
                    else:
                        code = await fresh_totp_code(totp_secret)
                else:
                    if not str(creds.get('mail_password') or '').strip():
                        raise LoginError(tr('GGsel прислал код на почту (otpScope={value}), а пароль приложения почты не задан', value=scope or '?'))
                deadline = started + wait_seconds
                consecutive_timeouts = 0
                while code is None:
                    try:
                        code = await fetch_code(creds, started)
                        consecutive_timeouts = 0
                    except (asyncio.TimeoutError, TimeoutError) as e:
                        consecutive_timeouts += 1
                        if consecutive_timeouts >= MAX_IMAP_TIMEOUTS:
                            raise LoginError(tr('почта: сервер почты не ответил вовремя (таймаут)')) from e
                        else:
                            code = None
                    except (imaplib.IMAP4.error, OSError) as e:
                        raise LoginError(tr('почта: {mail_error_text}', mail_error_text=mail_error_text(e))) from e
                    if code is None:
                        if time.time() >= deadline:
                            raise LoginError(tr('письмо с кодом не пришло за {number} с', number=int(wait_seconds)))
                        else:
                            await asyncio.sleep(poll_seconds)
                    if code is not None:
                        pass
                res = await client.post(CONFIRM_URL, json={'otpToken': otp_token, 'otp': code}, headers=HEADERS)
                if res.status_code >= 400:
                    raise LoginError(tr('код не принят (HTTP {status_code}: {item})', status_code=res.status_code, item=' '.join(res.text.split())[:200]))
                else:
                    jar = {c.name: c.value for c in client.cookies.jar if c.value}
                cookies = {n: jar[n] for n in ['ACCESS_TOKEN', 'REFRESH_TOKEN', 'CHAT_TOKEN'] if n in jar}
                if not cookies.get('REFRESH_TOKEN'):
                    raise LoginError(tr('после входа нет REFRESH_TOKEN в cookie'))
                else:
                    return build_cookie_header(cookies)