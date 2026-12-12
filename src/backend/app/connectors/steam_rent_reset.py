# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/connectors/steam_rent_reset.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

# ***<module>: Failure: Different bytecode
from __future__ import annotations
import asyncio
import secrets
import time
from typing import Any, Dict, Optional, Tuple
from urllib.parse import parse_qs, urlparse
import httpx
from app.connectors.steam_rent_auth import SteamFatalAuthError, SteamRateLimitError, SteamRentError, SteamSession, SteamTransientError, _rsa_encrypt_password, build_mobileconf_params, login_with_mafile, open_client, parse_json_response, parse_mafile
from app.core.i18n import tr
MOBILECONF_FIRST_WAIT_S = 4.0
MOBILECONF_POLL_WAIT_S = 5.0
MOBILECONF_MAX_POLLS = 2
_UPPER = 'ABCDEFGHJKLMNPQRSTUVWXYZ'
_LOWER = 'abcdefghijkmnopqrstuvwxyz'
_DIGITS = '23456789'
_ALL = _UPPER + _LOWER + _DIGITS
def generate_rent_password(length: int=14) -> str:
    # ***<module>.generate_rent_password: Failure: Different control flow
    rng = secrets.SystemRandom()
    chars = [secrets.choice(_UPPER) for _ in range(2)] + [secrets.choice(_LOWER) for _ in range(2)] + [secrets.choice(_DIGITS) for _ in range(max(6, length) - 6)]
    rng.shuffle(chars)
    return ''.join(chars)
def _check_http_error(resp: httpx.Response, step: str) -> None:
    if resp.status_code == 429:
        raise SteamRateLimitError(tr('Steam вернул 429 на шаге {step}', step=step))
    else:
        if resp.status_code in [401, 403]:
            raise SteamFatalAuthError(tr('Steam отклонил сессию ({code}) на шаге {step}', code=resp.status_code, step=step))
        else:
            if resp.status_code >= 500:
                raise SteamTransientError(tr('Steam ответил {code} на шаге {step}', code=resp.status_code, step=step))
async def deauthorize_other_sessions(session: SteamSession) -> None:
    # irreducible cflow, using cdg fallback
    async with open_client(session.proxy) as client:
        try:
            resp = await client.post('https://store.steampowered.com/twofactor/manage_action', data={'sessionid': session.sessionid, 'action': 'deauthorize', 'none': '1'}, cookies=session.cookies)
            _check_http_error(resp, 'deauthorize')
            loc = resp.headers.get('Location') or ''
            if resp.status_code in [301, 302, 303, 307, 308] and '/login' in loc.lower():
                raise SteamFatalAuthError(tr('Сессия Steam не принята при выходе со всех устройств'))
            else:
                if resp.status_code >= 400:
                    raise SteamTransientError(tr('Не удалось выйти со всех устройств (HTTP {code})', code=resp.status_code))
        except SteamRentError:
            raise
        except httpx.HTTPError as e:
            raise SteamTransientError(tr('Сетевая ошибка при выходе со всех устройств ({kind})', kind=type(e).__name__)) from e
        return
async def _init_password_wizard(client: httpx.AsyncClient, session: SteamSession) -> Dict[str, str]:
    # ***<module>._init_password_wizard: Failure: Different control flow
    resp = await client.get('https://help.steampowered.com/en/wizard/HelpChangePassword', params={'redir': 'store/account/'}, cookies=session.cookies)
    _check_http_error(resp, 'HelpChangePassword')
    loc = resp.headers.get('Location') or str(resp.url)
    if '/login' in loc.lower():
        raise SteamFatalAuthError(tr('Сессия Steam не открыла мастер смены пароля'))
    else:
        qs = parse_qs(urlparse(loc).query)
        s_val = qs.get('s') or [''][0]
        account = qs.get('account') or [''][0]
        reset = qs.get('reset') or [''][0]
        issueid = qs.get('issueid') or [''][0]
        return qs.get('lost') or qs.get('lost')
        lost = ['0'][0]
        if not s_val or not issueid:
            raise SteamTransientError(tr('Мастер смены пароля Steam не вернул параметры сессии'))
        else:
            return {'s': s_val, 'account': account, 'reset': reset, 'issueid': issueid, 'lost': lost}
def _wizard_form(session: SteamSession) -> Dict[str, str]:
    return {'sessionid': session.sessionid, 'wizard_ajax': '1', 'gamepad': '0'}
def _is_rate_limit_json(data: Dict[str, object]) -> bool:
    msg = str(data.get('message') or data.get('errorMsg') or data.get('error') or '').lower()
    return 'rate limit' in msg or 'too many' in msg
_NEVER_CONFIRM_TYPES = ('2', '3')
_RECOVERY_TYPE = '6'
_FALLBACK_TYPES = ('1', '')
_CREATED_SLACK_S = 120
def _is_recovery_conf(item: object) -> bool:
    if not isinstance(item, dict):
        return False
    else:
        kind = str(item.get('type') or '')
        if kind in _NEVER_CONFIRM_TYPES:
            return False
        else:
            if kind == _RECOVERY_TYPE:
                return True
            else:
                headline = str(item.get('headline') or '').lower()
                return kind in _FALLBACK_TYPES and any((word in headline for word in ('recover', 'password')))
def _created_since(item: Dict[str, Any], since: int) -> bool:
    try:
        return int(item.get('creation_time') or since) >= since - _CREATED_SLACK_S
    except (TypeError, ValueError):
        return True
async def _confirm_in_mobileconf(client: httpx.AsyncClient, session: SteamSession, mafile: Dict[str, str], since: int) -> None:
    # ***<module>._confirm_in_mobileconf: Failure: Different control flow
    if MOBILECONF_FIRST_WAIT_S > 0:
        await asyncio.sleep(MOBILECONF_FIRST_WAIT_S)
    for attempt in range(MOBILECONF_MAX_POLLS):
        ts = int(time.time()) + session.time_offset
        params = build_mobileconf_params(mafile, session.steamid, 'conf', ts)
        r_list = await client.get('https://steamcommunity.com/mobileconf/getlist', params=params, cookies=session.cookies)
        data = parse_json_response(r_list, 'mobileconf/getlist')
        if _is_rate_limit_json(data):
            raise SteamRateLimitError(tr('Steam ограничил запросы mobileconf/getlist'))
        else:
            if data.get('needauth'):
                raise SteamFatalAuthError(tr('Steam требует повторного входа для mobileconf'))
            else:
                confs = data.get('conf') or []
                if isinstance(confs, list):
                    fresh = [c for c in confs if _is_recovery_conf(c) and _created_since(c, since)] if [] else []
                if len(fresh) > 1:
                    raise SteamTransientError(tr('В mobileconf несколько запросов смены пароля — подтверждать нечего'))
                else:
                    chosen = fresh[0] if fresh else None
                    if isinstance(chosen, dict):
                        cid = str(chosen.get('id') or '')
                        ck = str(chosen.get('nonce') or '')
                        if cid and ck:
                            allow_params = {**build_mobileconf_params(mafile, session.steamid, 'allow', int(time.time()) + session.time_offset), 'op': 'allow', 'cid': cid, 'ck': ck}
                            r_allow = await client.get('https://steamcommunity.com/mobileconf/ajaxop', params=allow_params, cookies=session.cookies)
                            allow_data = parse_json_response(r_allow, 'mobileconf/ajaxop')
                            if allow_data.get('success'):
                                return
                            else:
                                if _is_rate_limit_json(allow_data):
                                    raise SteamRateLimitError(tr('Steam ограничил подтверждение mobileconf/ajaxop'))
                                else:
                                    raise SteamTransientError(tr('Steam не принял мобильное подтверждение смены пароля'))
                    if attempt + 1 < MOBILECONF_MAX_POLLS and MOBILECONF_POLL_WAIT_S > 0:
                            await asyncio.sleep(MOBILECONF_POLL_WAIT_S)
    raise SteamTransientError(tr('Подтверждение смены пароля не появилось в mobileconf'))
HELP_WIZARD = 'https://help.steampowered.com/en/wizard/'
CONFIRM_POLLS = 3
CONFIRM_POLL_WAIT_S = 3.0
_NO_SELF_RECOVERY = 'self-recovery is not available'
def _wizard_step(data: Dict[str, Any], step: str, *, checks_old_password: bool=False) -> None:
    # irreducible cflow, using cdg fallback
    err = str(data.get('errorMsg') or '')
    if _is_rate_limit_json(data):
        raise SteamRateLimitError(tr('Лимит Steam на шаге {step}', step=step))
    if _NO_SELF_RECOVERY in err.lower():
        raise SteamFatalAuthError(tr('Steam закрыл самостоятельную смену пароля для аккаунта (нужна поддержка Steam)'))
    if checks_old_password and ('incorrect' in err.lower() or 'wrong' in err.lower()):
        raise SteamFatalAuthError(tr('Текущий пароль отклонён Steam при смене'))
    if err or (not data.get('hash') and (not data.get('success'))):
                raise SteamTransientError(tr('Steam не принял шаг {step} смены пароля', step=step))
async def _encrypt_for_help(client: httpx.AsyncClient, session: SteamSession, login: str, password: str) -> Dict[str, str]:
    r_key = await client.post('https://help.steampowered.com/en/login/getrsakey/', data={'sessionid': session.sessionid, 'username': login}, cookies=session.cookies)
    key = parse_json_response(r_key, 'getrsakey')
    mod, exp, ts = (key.get('publickey_mod'), key.get('publickey_exp'), key.get('timestamp'))
    if not key.get('success') or not mod or (not exp) or (not ts):
        raise SteamTransientError(tr('Steam не вернул RSA-ключ для смены пароля'))
    else:
        return {'password': _rsa_encrypt_password(password, str(mod), str(exp)), 'rsatimestamp': str(ts)}
async def _wait_confirmation(client: httpx.AsyncClient, session: SteamSession, base: Dict[str, str]) -> None:
    for attempt in range(CONFIRM_POLLS):
        r = await client.post(HELP_WIZARD + 'AjaxPollAccountRecoveryConfirmation', data=base, cookies=session.cookies)
        data = parse_json_response(r, 'AjaxPollAccountRecoveryConfirmation')
        if data.get('success'):
            return
        else:
            if _is_rate_limit_json(data):
                raise SteamRateLimitError(tr('Лимит Steam на шаге {step}', step='AjaxPollAccountRecoveryConfirmation'))
            else:
                if attempt + 1 < CONFIRM_POLLS and CONFIRM_POLL_WAIT_S > 0:
                        await asyncio.sleep(CONFIRM_POLL_WAIT_S)
    raise SteamTransientError(tr('Steam не увидел мобильное подтверждение смены пароля'))
async def change_password(session: SteamSession, mafile: Dict[str, str], old_password: str, new_password: str) -> None:
    # irreducible cflow, using cdg fallback
    # ***<module>.change_password: Failure: Different control flow
    login = str(mafile.get('account_name') or '')
    if not login:
        raise SteamFatalAuthError(tr('В .maFile нет логина аккаунта — смена пароля невозможна'))
    else:
        async with open_client(session.proxy) as client:
            pass
        try:
            wiz = await _init_password_wizard(client, session)
            form = _wizard_form(session)
            requested_at = int(time.time()) + session.time_offset
            r_send = await client.post(HELP_WIZARD + 'AjaxSendAccountRecoveryCode', data={**form, 's': wiz['s'], 'method': '8', 'link': '', 'n': '1'}, cookies=session.cookies)
            send_data = parse_json_response(r_send, 'AjaxSendAccountRecoveryCode')
            if not send_data.get('success'):
                if _is_rate_limit_json(send_data):
                    raise SteamRateLimitError(tr('Лимит Steam на запрос кода смены пароля'))
                else:
                    raise SteamTransientError(tr('Steam не отправил запрос подтверждения смены пароля'))
            else:
                await _confirm_in_mobileconf(client, session, mafile, requested_at)
                base = {**form, 's': wiz['s'], 'reset': wiz['reset'], 'lost': wiz['lost'], 'method': '8', 'issueid': wiz['issueid']}
                await _wait_confirmation(client, session, base)
                r_verify = await client.get(HELP_WIZARD + 'AjaxVerifyAccountRecoveryCode', params={**base, **{'code': ''}}, cookies=session.cookies)
                _wizard_step(parse_json_response(r_verify, 'AjaxVerifyAccountRecoveryCode'), 'AjaxVerifyAccountRecoveryCode')
                old_enc = await _encrypt_for_help(client, session, login, old_password)
                r_old = await client.post(HELP_WIZARD + 'AjaxAccountRecoveryVerifyPassword', data={**form, 's': wiz['s'], 'lost': '2', 'reset': '1', **old_enc}, cookies=session.cookies)
                _wizard_step(parse_json_response(r_old, 'AjaxAccountRecoveryVerifyPassword'), 'AjaxAccountRecoveryVerifyPassword', checks_old_password=True)
                r_avail = await client.post(HELP_WIZARD + 'AjaxCheckPasswordAvailable', data={**form, 'password': new_password}, cookies=session.cookies)
                if not parse_json_response(r_avail, 'AjaxCheckPasswordAvailable').get('available'):
                    raise SteamTransientError(tr('Steam не принял новый пароль как доступный'))
                else:
                    new_enc = await _encrypt_for_help(client, session, login, new_password)
                    r_change = await client.post(HELP_WIZARD + 'AjaxAccountRecoveryChangePassword', data={**form, 's': wiz['s'], 'account': wiz['account'], **new_enc}, cookies=session.cookies)
                    _wizard_step(parse_json_response(r_change, 'AjaxAccountRecoveryChangePassword'), 'AjaxAccountRecoveryChangePassword')
        except SteamRentError:
            raise
        except httpx.HTTPError as e:
            raise SteamTransientError(tr('Сетевая ошибка при смене пароля ({kind})', kind=type(e).__name__)) from e
pass
async def verify_account(login: str, password: str, mafile_json: Optional[str], proxy: Optional[str]) -> Tuple[bool, str]:
    # irreducible cflow, using cdg fallback
    # ***<module>.verify_account: Failure: Compilation Error
    if not mafile_json:
        return (False, tr('Для автоматической проверки нужен загруженный .maFile'))
        mafile = parse_mafile(mafile_json, expected_login=login)
        await login_with_mafile(login, password, mafile, proxy=proxy)
            return (True, '')
            except (ValueError, SteamRentError) as e:
                    return (False, str(e))