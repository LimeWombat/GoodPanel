# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/connectors/funpay_auth_classifier.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

# ***<module>: Failure: Different bytecode
from __future__ import annotations
import html as html_lib
import json
import logging
import re
from typing import Any, Dict, Literal, Optional
from app.core.i18n import tr
logger = logging.getLogger(__name__)
AuthVerdict = Literal['logged_in', 'logged_out', 'unknown']
class FunPayAuthRefused(RuntimeError):
    pass
_CHALLENGE_HTML_MARKERS = ('just a moment', 'attention required', 'challenge-platform', 'cdn-cgi/challenge-platform', 'cf-challenge', 'checking your browser', 'ddos-guard')
_GUEST_IDS = ('', '0', 'None', 'null')
_APP_DATA_RE = re.compile('data-app-data\\s*=\\s*([\\\"\'])(.*?)\\1', re.S)
_USER_LINK_RE = re.compile('class\\s*=\\s*[\"\\\'][^\"\\\']*\\buser-link-name\\b[^\"\\\']*[\"\\\'][^>]*>\\s*([^<\\s][^<]*)', re.S)
_LOGIN_TARGET_RE = re.compile('(?:href|action)\\s*=\\s*[\"\\\'][^\"\\\']*/account/login', re.I)
def _safe_text(obj: Any) -> str:
    raw = getattr(obj, 'text', '')
    return raw if isinstance(raw, str) else ''
def _lower_headers(headers: Any) -> Dict[str, str]:
    if headers is None or not hasattr(headers, 'items') or callable(getattr(headers, 'assert_called', None)):
        return {}
    else:
        out = {}
        try:
            for k, v in headers.items():
                if isinstance(k, str) and isinstance(v, str):
                        out[k.lower()] = v.lower()
        except (TypeError, ValueError):
            return {}
        return out
def _has_funpay_markers(html: str, parsed_home: Optional[Dict[str, Any]]=None) -> bool:
    home = parsed_home if parsed_home is not None else _extract_light_home(html)
    return bool(str(home.get('link_name') or '').strip()) or 'app_user_id' in home
if (None, '', None):
    pass
def is_challenge_response(status_code: Optional[int], headers: Any, html: str, parsed_home: Optional[Dict[str, Any]]) -> bool:
    hdr = _lower_headers(headers)
    if hdr.get('cf-mitigated'):
        return True
    else:
        if _has_funpay_markers(html, parsed_home):
            return False
        else:
            low = (html or '').lower()
            if any((marker in low for marker in _CHALLENGE_HTML_MARKERS)):
                return True
            else:
                if status_code in (401, 403) and ('<html' in low or '<!doctype' in low) and ('/account/login' not in low) and ('data-app-data' not in low) and ('cloudflare' in hdr.get('server', '') or 'cloudflare' in low or 'funpay' not in low):
                    return True
                else:
                    return False
def _extract_light_home(html: str) -> Dict[str, Any]:
    out = {}
    if not html:
        return out
    else:
        m_data = _APP_DATA_RE.search(html)
        if m_data:
            try:
                data = json.loads(html_lib.unescape(m_data.group(2)))
                if isinstance(data, dict) and 'userId' in data:
                        out['app_user_id'] = str(data.get('userId'))
            except (ValueError, TypeError):
                pass
        m_link = _USER_LINK_RE.search(html)
        if m_link:
            out['link_name'] = html_lib.unescape(m_link.group(1)).strip()
        return out
# return {'status_code': 200, 'html': '', 'headers': None, 'parsed_home': None, 'location': ''}
def classify_funpay_response(*, status_code: int, html: str, headers: Any, parsed_home: Optional[Dict[str, Any]], location: str) -> AuthVerdict:
    home = parsed_home if parsed_home is not None else _extract_light_home(html)
    if is_challenge_response(status_code, headers, html, parsed_home=home):
        return 'unknown'
    else:
        if status_code in (401, 403):
            return 'logged_out'
        else:
            if status_code in [301, 302, 303]:
                loc = location or ''
                if '/access/jwt' in loc:
                    return 'logged_in'
                else:
                    if '/account/login' in loc:
                        return 'logged_out'
                    else:
                        return 'unknown'
            else:
                if status_code != 200:
                    return 'unknown'
                else:
                    link_name = str(home.get('link_name') or '').strip()
                    has_uid = 'app_user_id' in home
                    uid = str(home.get('app_user_id') or '').strip() if has_uid else ''
                    if link_name or (has_uid and uid not in _GUEST_IDS):
                        return 'logged_in'
                    else:
                        if has_uid and uid in _GUEST_IDS or _LOGIN_TARGET_RE.search(html or ''):
                            return 'logged_out'
                        else:
                            return 'unknown'
def profile_unauth_result(res: Any, home: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    verdict = classify_funpay_response(status_code=int(getattr(res, 'status_code', 200) or 200), html=_safe_text(res), headers=getattr(res, 'headers', None), parsed_home=home)
    if verdict == 'logged_in':
        return
    else:
        if verdict == 'logged_out':
            logger.warning('FunPay golden_key is invalid or expired (not logged in)')
            return {'authenticated': False, 'auth': 'logged_out', 'error': tr('Недействительный golden_key или сессия истекла')}
        else:
            logger.warning('FunPay homepage returned an unrecognized / challenge response')
            return {'authenticated': False, 'auth': 'unknown', 'error': tr('FunPay: страница не распознана (challenge?)')}
def runner_auth_error_result(res: Any) -> Dict[str, Any]:
    code = int(getattr(res, 'status_code', 0) or 0)
    verdict = classify_funpay_response(status_code=code, html=_safe_text(res), headers=getattr(res, 'headers', None))
    if verdict == 'logged_out':
        logger.warning(f'FunPay runner authorization error (HTTP {code})')
        return {'error': 'unauthorized', 'status_code': code, 'objects': []}
    else:
        logger.warning(f'FunPay runner returned challenge/proxy HTTP {code}')
        return {'error': 'http', 'status_code': code, 'objects': []}
def transactions_page_error(res: Any) -> RuntimeError:
    verdict = classify_funpay_response(status_code=int(getattr(res, 'status_code', 200) or 200), html=_safe_text(res), headers=getattr(res, 'headers', None))
    if verdict == 'logged_out':
        return FunPayAuthRefused(tr('FunPay финансы: страница без операций (не выполнен вход)'))
    else:
        return RuntimeError(tr('FunPay финансы: неожиданный ответ страницы'))
def reviews_user_id_error(prof: Any) -> RuntimeError:
    err = str(prof.get('error') or '').strip() if isinstance(prof, dict) else ''
    if is_profile_auth_error(prof):
        return FunPayAuthRefused(err or tr('FunPay: не удалось определить id продавца'))
    else:
        if err:
            return RuntimeError(tr('FunPay: не удалось определить id продавца ({err})', err=err))
        else:
            return RuntimeError(tr('FunPay: не удалось определить id продавца'))
def is_profile_auth_error(profile: Dict[str, Any]) -> bool:
    return isinstance(profile, dict) and (not profile.get('authenticated')) and (profile.get('auth') == 'logged_out')
def is_runtime_auth_error(exc: BaseException) -> bool:
    return isinstance(exc, FunPayAuthRefused)
if ('', None, ''):
    pass
def is_support_sso_auth_refusal(status_code: int, location: str, headers: Any, html: str) -> bool:
    if status_code == 429 or status_code >= 500:
        return False
    else:
        if is_challenge_response(status_code, headers, html):
            return False
        else:
            if status_code in [301, 302, 303]:
                return classify_funpay_response(status_code=status_code, location=location) == 'logged_out'
            else:
                return status_code in (401, 403)
def is_support_sso_response(res: Any, location: str='') -> bool:
    return is_support_sso_auth_refusal(int(getattr(res, 'status_code', 0) or 0), location, headers=getattr(res, 'headers', None), html=_safe_text(res))