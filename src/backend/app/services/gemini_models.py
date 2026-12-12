# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/gemini_models.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from __future__ import annotations
import hashlib
import json
import logging
import time
from typing import Any, Dict, List, Literal, get_args
import httpx
from app.core.i18n import tr
from app.core.shared_transport import get_shared_client
from app.services.ai_plugins_service import clean_error_text, gemini_base_and_headers, is_google_error
from app.services.ai_translate_error import is_html_page, relay_error_message
from app.services.gemini_region import region_message
logger = logging.getLogger(__name__)
GeminiReason = Literal['invalid_key', 'region', 'quota', 'timeout', 'unavailable', 'empty']
GEMINI_REASONS: tuple[str, ...] = get_args(GeminiReason)
CACHE_TTL_SECONDS = 300.0
CACHE_MAX_KEYS = 32
REQUEST_TIMEOUT = 10.0
_cache: Dict[str, tuple[float, List[Dict[str, str]]]] = {}
def clear_cache() -> None:
    _cache.clear()
_CHAT_FAMILIES = ('gemini-', 'gemma-')
_NOT_TEXT_CHAT = ('-tts', 'image', 'embedding', 'aqa', 'native-audio', 'live', 'computer-use')
def _is_text_chat(model_id: str) -> bool:
    low = model_id.lower()
    return low.startswith(_CHAT_FAMILIES) and (not any((mark in low for mark in _NOT_TEXT_CHAT)))
def parse_models(payload: Any) -> List[Dict[str, str]]:
    items = payload.get('models') if isinstance(payload, dict) else None
    out = []
    seen = set()
    for item in items if isinstance(items, list) else []:
        if not isinstance(item, dict):
            continue
        else:
            name, methods = (item.get('name'), item.get('supportedGenerationMethods'))
            if not isinstance(name, str) or not isinstance(methods, list) or 'generateContent' not in methods:
                continue
            else:
                model_id = name.removeprefix('models/').strip()
                if not model_id or model_id in seen or (not _is_text_chat(model_id)):
                    continue
                else:
                    seen.add(model_id)
                    label = item.get('displayName')
                    out.append({'id': model_id, 'label': label.strip() if isinstance(label, str) and label.strip() else model_id})
    return out
def _failure(reason: GeminiReason, message: str) -> Dict[str, Any]:
    return {'status': 'error', 'reason': reason, 'message': message, 'models': []}
def _is_region_refusal(body: str) -> bool:
    try:
        err = json.loads(body).get('error')
    except (ValueError, AttributeError):
        return False
    if not isinstance(err, dict):
        return False
    else:
        message = err.get('message')
        return err.get('status') == 'FAILED_PRECONDITION' or (isinstance(message, str) and 'location' in message.lower())
def _reason_for(status: int, body: str='') -> tuple[GeminiReason, str]:
    if status == 400 and _is_region_refusal(body):
        return ('region', region_message())
    else:
        if is_html_page(body) or not is_google_error(body):
            return ('unavailable', relay_error_message(status))
        else:
            if status in [400, 401, 403]:
                return ('invalid_key', tr('Google не принял ключ Gemini API. Проверьте его и права на Generative Language API.'))
            else:
                if status == 429:
                    return ('quota', tr('Google ограничил запросы по этому ключу. Подождите минуту и повторите.'))
                else:
                    return ('unavailable', tr('Google сейчас не отвечает. Повторите позже или введите модель вручную.'))
async def fetch_models(api_key: str) -> Dict[str, Any]:
    # irreducible cflow, using cdg fallback
    # ***<module>.fetch_models: Failure: Compilation Error
    key = (api_key or '').strip()
    if not key:
        return {'status': 'no_key', 'models': []}
    else:
        cache_id = hashlib.sha256(key.encode()).hexdigest()
        hit = _cache.get(cache_id)
        now = time.monotonic()
        if hit and now - hit[0] < CACHE_TTL_SECONDS:
            return {'status': 'ok', 'models': hit[1]}
        else:
            base, headers, secrets = gemini_base_and_headers(key)
        res = await get_shared_client().get(f'{base}/v1beta/models?pageSize=1000', headers=headers, timeout=REQUEST_TIMEOUT)
        if res.status_code != 200:
            reason, message = _reason_for(res.status_code, res.text)
            shown = clean_error_text(res.text, secrets)
            logger.warning('[GeminiModels] list answered %s: %s', res.status_code, shown[:200])
            return _failure(reason, message)
            models = parse_models(res.json())
                if not models:
                    return _failure('empty', tr('Google не вернул моделей для генерации текста. Введите модель вручную.'))
                else:
                    _cache.pop(cache_id, None)
                    for stale in [k for k, (at, _) in _cache.items() if now - at >= CACHE_TTL_SECONDS]:
                        del _cache[stale]
                    if len(_cache) >= CACHE_MAX_KEYS:
                        _cache.pop(next(iter(_cache)))
                    _cache[cache_id] = (now, models)
                    return {'status': 'ok', 'models': models}
                except httpx.TimeoutException:
                    return _failure('timeout', tr('Google не ответил вовремя. Повторите или введите модель вручную.'))
                    except (httpx.HTTPError, ValueError) as exc:
                            logger.warning('[GeminiModels] list failed: %s', clean_error_text(str(exc) or type(exc).__name__, secrets))
                            return _failure('unavailable', tr('Google сейчас не отвечает. Повторите позже или введите модель вручную.'))