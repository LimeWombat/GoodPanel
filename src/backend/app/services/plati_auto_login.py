# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/plati_auto_login.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import logging
from typing import Dict, Optional
import httpx
from app.core.i18n import tr
from app.services.ggsel_session_keeper import build_cookie_header
from app.services.rucaptcha_client import RuCaptchaClient, RuCaptchaError
logger = logging.getLogger(__name__)
LOGIN_URL = 'https://my.digiseller.com/inside/ad.asp?redirecturl='
PAGE_URL = 'https://my.digiseller.com/inside/ad.asp'
DIGISELLER_RECAPTCHA_SITEKEY = '6LdzPwsTAAAAAPSaG_ma2p3HrmNEX5VrgRApINqu'
HEADERS = {'Content-Type': 'application/x-www-form-urlencoded', 'Origin': 'https://my.digiseller.com', 'Referer': 'https://my.digiseller.com/inside/ad.asp', 'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/153.0.0.0 Safari/537.36'}
REQUIRED_FIELDS = ('login', 'password', 'rucaptcha_key')
class LoginError(Exception):
    pass
class WebMoneyLoginRequired(LoginError):
    pass
def has_plati_login(creds: object) -> bool:
    if not isinstance(creds, dict):
        return False
    else:
        return all((bool(str(creds.get(k) or '').strip()) for k in REQUIRED_FIELDS))
async def login(creds: Dict[str, str], proxy: Optional[str]=None, transport: Optional[httpx.AsyncBaseTransport]=None, captcha_solver: Optional[RuCaptchaClient]=None) -> str:
    # irreducible cflow, using cdg fallback
    # ***<module>.login: Failure: Compilation Error
    login_val = str(creds.get('login') or '').strip()
    password_val = str(creds.get('password') or '').strip()
    rucaptcha_key = str(creds.get('rucaptcha_key') or '').strip()
    if not login_val or not password_val:
        raise LoginError(tr('Логин и пароль my.digiseller.com обязательны'))
    else:
        if not rucaptcha_key and captcha_solver is None:
            raise LoginError(tr('API-ключ RuCaptcha обязателен для решения капчи'))
        else:
            solver = captcha_solver or RuCaptchaClient(api_key=rucaptcha_key, proxy=proxy, transport=transport)
            logger.info(f'[PlatiAutoLogin] Solving reCAPTCHA for {login_val}...')
            try:
                recaptcha_token = await solver.solve_recaptcha_v2(sitekey=DIGISELLER_RECAPTCHA_SITEKEY, pageurl=PAGE_URL)
            except RuCaptchaError as e:
                raise LoginError(tr('Ошибка решения капчи: {e}', e=e)) from e
            payload = {'login': login_val, 'password': password_val, 'g-recaptcha-response': recaptcha_token, 'returnpage': ''}
            async with httpx.AsyncClient(proxy=proxy, transport=transport, timeout=30.0, headers=HEADERS, follow_redirects=True) as client:
                pass
        try:
            res = await client.post(LOGIN_URL, data=payload)
        except httpx.HTTPError as e:
            raise LoginError(tr('Сетевая ошибка при отправке формы входа: {e}', e=e)) from e
        cookies_dict = {c.name: c.value for c in client.cookies.jar if c.value}
                if 'web.money' in str(res.url) or any(('web.money' in str(h.headers.get('location', '')) for h in res.history)):
                    raise WebMoneyLoginRequired(tr('Digiseller перенаправляет вход на WebMoney Login (login.web.money): автовход по логину невозможен, вставьте cookie из браузера'))
                else:
                    text_lower = res.text.lower()
                    if 'неверный логин' in text_lower or 'неверный пароль' in text_lower or 'неверное имя пользователя' in text_lower:
                        raise LoginError(tr('Digiseller отклонил вход: неверный логин или пароль'))
                    else:
                        if 'не пройдена проверка' in text_lower or ('капч' in text_lower and 'ошибк' in text_lower):
                            raise LoginError(tr('Digiseller отклонил капчу: попробуйте снова'))
                        else:
                            if 'ad.asp' in str(res.url) and ('placeholder=\"логин\"' in text_lower or 'id=\"password\"' in text_lower):
                                raise LoginError(tr('Авторизация не удалась (форма входа показана повторно)'))
                            else:
                                if not cookies_dict:
                                    raise LoginError(tr('Digiseller не вернул cookie сессии в ответе'))
                                else:
                                    cookie_header = build_cookie_header(cookies_dict)
                                    logger.info(f'[PlatiAutoLogin] Login successful for {login_val}, {len(cookies_dict)} cookies received')
                                    return cookie_header