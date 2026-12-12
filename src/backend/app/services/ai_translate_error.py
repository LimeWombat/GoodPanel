# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/ai_translate_error.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import re
from typing import Any, Dict, Mapping, Optional
from app.core.i18n import tr
from app.services.gemini_region import region_message
_HTML = re.compile('<\\s*/?\\s*(!doctype|html|head|body|title|h1|center|div|p)\\b', re.IGNORECASE)
def is_html_page(text: str) -> bool:
    return bool(_HTML.search(text or ''))
def relay_error_message(status: int) -> str:
    return tr('Сервер ИИ (релей или шлюз) ответил {status}. Ключ Gemini тут ни при чём — повторите позже или обратитесь в поддержку.', status=status)
def translate_error(api_key: Optional[str], last: Optional[Mapping[str, Any]]) -> Dict[str, str]:
    if not (api_key or '').strip():
        return {'code': 'no_key', 'message': tr('Не задан ключ Gemini. Укажите его в левом меню: «Плагины» → «Автоперевод чата» (поле «Ключ Gemini API»).')}
    else:
        last = last or {}
        status = int(last.get('status') or 0)
        code = str(last.get('code') or '')
        if code == 'truncated':
            return {'code': 'truncated', 'message': tr('Перевод не поместился в ответ ИИ и оборвался. Переведите по частям или впишите сами.')}
        else:
            if code == 'timeout':
                return {'code': 'timeout', 'message': tr('ИИ не ответил вовремя. Попробуйте ещё раз через минуту.')}
            else:
                reason = str(last.get('message') or '').strip()
                low = reason.lower()
                if status == 429 and (not is_html_page(reason)) and last.get('google', True):
                    return {'code': 'rate_limit', 'message': tr('Лимит запросов Gemini исчерпан. Повторите через минуту или проверьте тариф ключа.')}
                else:
                    if status >= 400 and (is_html_page(reason) or not last.get('google', True)):
                        if status in (401, 403):
                            return {'code': 'relay', 'message': tr('Сервис перевода недоступен: сервер перевода ответил {status}. Ключ Gemini тут ни при чём — повторите позже или обратитесь в поддержку.', status=status)}
                        else:
                            return {'code': 'failed', 'message': tr('Сервер перевода вернул ошибку {status}, повторите позже: обычно хватает минуты.', status=status)}
                    else:
                        if 'location is not supported' in low:
                            return {'code': 'region', 'message': region_message()}
                        else:
                            if 'has not been used in project' in low or 'is disabled' in low or 'service_disabled' in low:
                                return {'code': 'api_disabled', 'message': tr('В проекте Google этого ключа не включён Generative Language API. Включите его в Google Cloud или возьмите ключ в Google AI Studio.')}
                            else:
                                if status in (401, 403) or 'api key' in low or 'api_key' in low:
                                    message = tr('Gemini не принял ключ. Проверьте его в настройках плагина «Автоперевод чата».')
                                    if reason:
                                        message = tr('Gemini не принял ключ: «{reason}». Проверьте его в настройках плагина «Автоперевод чата».', reason=reason[:160])
                                    return {'code': 'bad_key', 'message': message}
                                else:
                                    if reason and status >= 400:
                                        if status in [500, 502, 503, 504] or 'overloaded' in low or 'unavailable' in low:
                                            return {'code': 'failed', 'message': tr('ИИ не вернул перевод: Gemini ответил «{reason}». Это временно: повторите через минуту или впишите текст сами.', reason=reason[:160])}
                                        else:
                                            return {'code': 'failed', 'message': tr('ИИ не вернул перевод: Gemini ответил «{reason}». Впишите текст сами.', reason=reason[:160])}
                                    else:
                                        return {'code': 'failed', 'message': tr('ИИ не вернул перевод. Попробуйте ещё раз или впишите текст сами.')}