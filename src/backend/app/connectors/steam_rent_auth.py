# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/connectors/steam_rent_auth.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

global _time_offset
global _time_synced_at
# ***<module>: Failure: Different bytecode
from __future__ import annotations
import base64
import hashlib
import hmac
import json
import logging
import secrets
import struct
import time
import uuid
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from typing import Any, AsyncIterator, Dict, Optional
from urllib.parse import urlparse
import httpx
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from app.core.i18n import tr
from app.core.shared_transport import RequestGate, pooled_transport
from app.plugins.steam_guard_totp import generate_steam_guard_code
logger = logging.getLogger(__name__)
LOGIN_GAP_SECONDS = 30.0
RATE_LIMIT_COOLDOWN_SECONDS = 60.0
_TIME_SYNC_TTL = 3600.0
_MOBILE_UA = 'Mozilla/5.0 (Linux; Android 13; Pixel 7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36'
_proxy_gates: Dict[str, RequestGate] = {}
_time_offset: int = 0
_time_synced_at: float = 0.0
class SteamRentError(Exception):
    pass
class SteamRateLimitError(SteamRentError):
    pass
class SteamFatalAuthError(SteamRentError):
    pass
class SteamTransientError(SteamRentError):
    pass
@dataclass
class SteamSession:
    steamid: str
    access_token: str
    refresh_token: str
    sessionid: str
    cookies: Dict[str, str] = field(default_factory=dict)
    proxy: Optional[str] = None
    time_offset: int = 0
class _SteamHttpClient:
    def __init__(self, proxy: Optional[str]=None) -> None:
        self.client = httpx.AsyncClient(transport=pooled_transport(proxy or None), timeout=httpx.Timeout(20.0, connect=10.0), follow_redirects=False, headers={'User-Agent': _MOBILE_UA})
@asynccontextmanager
async def open_client(proxy: Optional[str]=None) -> AsyncIterator[httpx.AsyncClient]:
    async with _SteamHttpClient(proxy).client as client:
        yield client
def _evict_idle_gate() -> None:
    now = time.monotonic()
    for key, gate in list(_proxy_gates.items()):
        if gate._cooldown_until <= now and gate._next_slot <= now:
                del _proxy_gates[key]
                break
def _gate_for(proxy: Optional[str]) -> RequestGate:
    key = (proxy or '').strip() or '__direct__'
    gate = _proxy_gates.get(key)
    if gate is None or gate.min_interval != LOGIN_GAP_SECONDS:
        if key not in _proxy_gates and len(_proxy_gates) >= 128:
                _evict_idle_gate()
        gate = RequestGate(min_interval=LOGIN_GAP_SECONDS)
        _proxy_gates[key] = gate
    return gate
def report_rate_limit(proxy: Optional[str], delay: Optional[float]=None) -> None:
    _gate_for(proxy).report_rate_limited(RATE_LIMIT_COOLDOWN_SECONDS if delay is None else delay)
def parse_json_response(resp: httpx.Response, step: str) -> Dict[str, Any]:
    if resp.status_code == 429:
        raise SteamRateLimitError(tr('Steam вернул 429 на шаге {step}', step=step))
    else:
        if resp.status_code in [401, 403]:
            raise SteamFatalAuthError(tr('Steam отклонил сессию ({code}) на шаге {step}', code=resp.status_code, step=step))
        else:
            if resp.status_code >= 500:
                raise SteamTransientError(tr('Steam ответил {code} на шаге {step}', code=resp.status_code, step=step))
            else:
                loc = resp.headers.get('Location') or ''
                if resp.status_code in [301, 302, 303, 307, 308]:
                    if '/login' in loc.lower():
                        raise SteamFatalAuthError(tr('Сессия Steam не принята на шаге {step}', step=step))
                    else:
                        raise SteamTransientError(tr('Неожиданное перенаправление Steam на шаге {step}', step=step))
                else:
                    if resp.status_code >= 400:
                        raise SteamTransientError(tr('Steam ответил {code} на шаге {step}', code=resp.status_code, step=step))
                    else:
                        try:
                            data = resp.json()
                        except ValueError as e:
                            raise SteamTransientError(tr('Steam вернул не-JSON ответ на шаге {step}', step=step)) from e
                        if not isinstance(data, dict):
                            raise SteamTransientError(tr('Steam вернул не-JSON ответ на шаге {step}', step=step))
                        else:
                            return data
def validate_proxy(proxy_url: str) -> str:
    raw = (proxy_url or '').strip()
    if not raw:
        return ''
    else:
        parsed = urlparse(raw)
        if parsed.scheme not in ('http', 'https', 'socks5', 'socks5h') or not parsed.hostname or (not parsed.port):
            raise ValueError(tr('Некорректный прокси: нужен формат http://... или socks5://user:pass@host:port'))
        else:
            return raw
def mask_proxy(proxy_url: str) -> str:
    raw = (proxy_url or '').strip()
    if not raw:
        return ''
    else:
        parsed = urlparse(raw)
        if not parsed.hostname:
            return '***'
        else:
            port = f':{parsed.port}' if parsed.port else ''
            return f'{parsed.scheme}://{parsed.hostname}{port}'
def _b64_secret(value: Any) -> str:
    text = str(value or '').strip()
    if not text:
        return ''
    else:
        try:
            raw = base64.b64decode(text, validate=True)
        except (ValueError, TypeError):
            return ''
        return text if len(raw) >= 10 else ''
def parse_mafile(raw_json: str, expected_login: str='') -> Dict[str, str]:
    try:
        data = json.loads((raw_json or '').strip())
    except ValueError as e:
        raise ValueError(tr('Некорректный .maFile: нужен нешифрованный JSON с shared_secret и identity_secret')) from e
    if not isinstance(data, dict):
        raise ValueError(tr('Некорректный .maFile: нужен нешифрованный JSON с shared_secret и identity_secret'))
    else:
        shared = _b64_secret(data.get('shared_secret'))
        identity = _b64_secret(data.get('identity_secret'))
        if not shared or not identity or generate_steam_guard_code(shared) == 'ERROR':
            raise ValueError(tr('Некорректный .maFile: нужен нешифрованный JSON с shared_secret и identity_secret'))
        else:
            account_name = str(data.get('account_name') or '').strip()
            if expected_login and account_name and (account_name.lower() != expected_login.strip().lower()):
                raise ValueError(tr('Логин в .maFile ({ma_login}) не совпадает с логином аккаунта ({login})', ma_login=account_name, login=expected_login.strip()))
            else:
                sess = data.get('Session') if isinstance(data.get('Session'), dict) else {}
                raw_sid = data.get('steamid') or (sess.get('SteamID') if sess else None) or ''
                steamid = str(raw_sid).strip()
                if steamid and (not steamid.isdigit()):
                        steamid = ''
                device_id = str(data.get('device_id') or '').strip()
                if not device_id:
                    seed = steamid or account_name or expected_login or 'steam'
                    device_id = f"android:{uuid.uuid5(uuid.NAMESPACE_DNS, f'sellerist-steam-{seed}')}"
                return {'account_name': account_name or expected_login.strip(), 'shared_secret': shared, 'identity_secret': identity, 'device_id': device_id, 'steamid': steamid}
def _rsa_encrypt_password(password: str, mod_hex: str, exp_hex: str) -> str:
    pub = rsa.RSAPublicNumbers(int(exp_hex, 16), int(mod_hex, 16)).public_key()
    encrypted = pub.encrypt(password.encode('utf-8'), padding.PKCS1v15())
    return base64.b64encode(encrypted).decode('ascii')
def _steamid_from_jwt(token: str) -> str:
    # irreducible cflow, using cdg fallback
    # ***<module>._steamid_from_jwt: Failure: Compilation Error
    parts = token.split('.')
    if len(parts) < 2:
        return ''
        pad = '=' * (-len(parts[1]) % 4)
        payload = json.loads(base64.urlsafe_b64decode(parts[1] + pad).decode('utf-8'))
        sub = str(payload.get('sub') or '')
        return sub if sub.isdigit() else ''
        except (ValueError, TypeError, KeyError):
                return ''
                pass
def _eresult(resp: httpx.Response) -> Optional[int]:
    val = resp.headers.get('X-eresult') or resp.headers.get('x-eresult')
    if val and str(val).strip().isdigit():
        return int(str(val).strip())
    else:
        return None
def _raise_for_eresult(eresult: Optional[int], step: str) -> None:
    if eresult is None or eresult == 1:
        return None
    else:
        if eresult in (5, 88):
            raise SteamFatalAuthError(tr('Неверный пароль или код Steam Guard (eresult={code})', code=eresult))
        else:
            if eresult in (84, 85):
                raise SteamRateLimitError(tr('Лимит запросов Steam (eresult={code} на {step})', code=eresult, step=step))
            else:
                raise SteamTransientError(tr('Отказ Steam (eresult={code} на {step})', code=eresult, step=step))
async def _sync_time(client: httpx.AsyncClient) -> int:
    global _time_offset
    global _time_synced_at
    now = time.monotonic()
    if _time_synced_at and now - _time_synced_at < _TIME_SYNC_TTL:
        return _time_offset
    else:
        try:
            r = await client.post('https://api.steampowered.com/ITwoFactorService/QueryTime/v0001/', data={'steamid': '0'})
            if r.status_code == 200:
                srv = int(r.json().get('response', {}).get('server_time', 0) or 0)
                if srv > 0:
                    _time_offset = srv - int(time.time())
                    _time_synced_at = now
        except (httpx.HTTPError, ValueError, TypeError, AttributeError) as exc:
            logger.debug('[SteamRent] time sync skipped: %s', type(exc).__name__)
        return _time_offset
async def server_time_offset(proxy: Optional[str]=None) -> int:
    # irreducible cflow, using cdg fallback
    # ***<module>.server_time_offset: Failure: Compilation Error
    now = time.monotonic()
    if _time_synced_at and now - _time_synced_at < _TIME_SYNC_TTL:
        return _time_offset
        async with open_client(proxy) as client:
            return await _sync_time(client)
            except (httpx.HTTPError, OSError, ValueError, TypeError, AttributeError, ImportError):
                return _time_offset
def build_mobileconf_params(mafile: Dict[str, str], steamid: str, tag: str, ts: int) -> Dict[str, str]:
    identity_bytes = base64.b64decode(mafile['identity_secret'])
    msg = struct.pack('>Q', int(ts)) + tag.encode('ascii')
    sig = base64.b64encode(hmac.new(identity_bytes, msg, hashlib.sha1).digest()).decode('ascii')
    return {'p': mafile['device_id'], 'a': steamid, 'k': sig, 't': str(int(ts)), 'm': 'react', 'tag': tag}
pass
async def login_with_mafile(login: str, password: str, mafile: Dict[str, str], proxy: Optional[str]) -> SteamSession:
    # irreducible cflow, using cdg fallback
    # ***<module>.login_with_mafile: Failure: Different control flow
    if not login or not password:
        raise SteamFatalAuthError(tr('Не заданы логин или пароль аккаунта'))
    else:
        await _gate_for(proxy).acquire()
        async with open_client(proxy) as client:
            pass
        try:
            offset = await _sync_time(client)
            r_rsa = await client.get('https://api.steampowered.com/IAuthenticationService/GetPasswordRSAPublicKey/v1/', params={'account_name': login})
            rsa_data = parse_json_response(r_rsa, 'RSA').get('response', {})
            mod_hex = rsa_data.get('publickey_mod')
            exp_hex = rsa_data.get('publickey_exp')
            rsa_ts = rsa_data.get('timestamp')
            if not mod_hex or not exp_hex or (not rsa_ts):
                raise SteamTransientError(tr('Steam не вернул RSA-ключ для входа'))
            else:
                enc_pw = _rsa_encrypt_password(password, mod_hex, exp_hex)
                r_begin = await client.post('https://api.steampowered.com/IAuthenticationService/BeginAuthSessionViaCredentials/v1/', data={'account_name': login, 'encrypted_password': enc_pw, 'encryption_timestamp': str(rsa_ts), 'remember_login': '1', 'persistence': '1', 'website_id': 'Community', 'device_friendly_name': 'Sellerist'})
                _raise_for_eresult(_eresult(r_begin), 'BeginAuth')
                begin_resp = parse_json_response(r_begin, 'BeginAuth').get('response', {})
                client_id = str(begin_resp.get('client_id') or '')
                request_id = str(begin_resp.get('request_id') or '')
                steamid = str(begin_resp.get('steamid') or mafile.get('steamid') or '')
                if not client_id or not request_id:
                    raise SteamTransientError(tr('Steam не открыл сессию авторизации'))
                else:
                    code = generate_steam_guard_code(mafile['shared_secret'], int(time.time()) + offset)
                    if code == 'ERROR':
                        raise SteamFatalAuthError(tr('Не удалось сгенерировать код Steam Guard из .maFile'))
                    else:
                        r_upd = await client.post('https://api.steampowered.com/IAuthenticationService/UpdateAuthSessionWithSteamGuardCode/v1/', data={'client_id': client_id, 'steamid': steamid, 'code': code, 'code_type': '3'})
                        _raise_for_eresult(_eresult(r_upd), 'UpdateAuthCode')
                        parse_json_response(r_upd, 'UpdateAuthCode')
                        r_poll = await client.post('https://api.steampowered.com/IAuthenticationService/PollAuthSessionStatus/v1/', data={'client_id': client_id, 'request_id': request_id})
                        _raise_for_eresult(_eresult(r_poll), 'PollAuth')
                        poll_resp = parse_json_response(r_poll, 'PollAuth').get('response', {})
                        access_token = str(poll_resp.get('access_token') or '')
                        refresh_token = str(poll_resp.get('refresh_token') or '')
                        if not access_token:
                            raise SteamTransientError(tr('Steam не выдал access_token после подтверждения'))
                        else:
                            if not steamid:
                                steamid = _steamid_from_jwt(access_token)
                            if not steamid:
                                raise SteamFatalAuthError(tr('Не удалось определить SteamID аккаунта'))
                            else:
                                sessionid = secrets.token_hex(12)
                                cookies = {'steamLoginSecure': f'{steamid}%7C%7C{access_token}', 'sessionid': sessionid, 'mobileClient': 'android', 'mobileClientVersion': '777777 3.6.4'}
                                return SteamSession(steamid=steamid, access_token=access_token, refresh_token=refresh_token, sessionid=sessionid, cookies=cookies, proxy=proxy, time_offset=offset)
        except SteamRentError:
            raise
        except httpx.HTTPError as e:
            raise SteamTransientError(tr('Сетевая ошибка при входе в Steam ({kind})', kind=type(e).__name__)) from e