# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/ai_plugins_service.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

# ***<module>: Failure: Different bytecode
from __future__ import annotations
import hashlib
import json
import logging
import os
import re
from datetime import datetime, timezone
from typing import Any, Dict, Optional, Sequence
import httpx
from app.core.i18n import tr
from app.core.shared_transport import get_shared_client
from app.services.ai_translate_error import translate_error
logger = logging.getLogger(__name__)
DEFAULT_GEMINI_MODEL = 'gemini-3.8-flash'
GOOGLE_GEMINI_BASE = 'https://generativelanguage.googleapis.com'
_RU_STOP_WORDS: tuple[str, ...] = ('возврат', 'спор', 'арбитраж', 'обман', 'жалоба', 'не работает')
CONSULT_STOP_WORDS: tuple[str, ...] = (*_RU_STOP_WORDS, 'refund', 'scam', 'dispute')
_RU_CLICHES_PATTERN = '100%\\s*гаранти[яию]|моментально|моментальн(?:ая|ой|ое)\\s+выдач[аиу]'
_FORBIDDEN_CLICHES_RE = re.compile(f'(?i)(?:100%\\s*guarantee|24/7|instantly|{_RU_CLICHES_PATTERN})')
_CYRILLIC_RE = re.compile('[\\u0410-\\u044f\\u0401\\u0451]')
_LATIN_RE = re.compile('[a-zA-Z]')
_RU_TITLE_AUTO = 'АВТОВЫДАЧА'
_RU_TITLE_FAST = 'Быстрая выдача'
def _detect_lang(text: str) -> str:
    cyr = len(_CYRILLIC_RE.findall(text))
    lat = len(_LATIN_RE.findall(text))
    return 'ru' if cyr >= lat and cyr > 0 else 'en'
_MODEL_NAME_RE = re.compile('[\\w.-]+')
def _find_stop_word(text: str) -> Optional[str]:
    low = (text or '').lower()
    for word in CONSULT_STOP_WORDS:
        if word in low:
            return word
def _sanitize_copy(text: str) -> str:
    cleaned = (text or '').replace('【', '').replace('】', '')
    cleaned = _FORBIDDEN_CLICHES_RE.sub('', cleaned)
    cleaned = re.sub('[ \\t]{2,}', ' ', cleaned)
    cleaned = re.sub('\\s+([,.;:!?])', '\\1', cleaned)
    cleaned = re.sub('\\|\\s*\\|', '|', cleaned)
    return cleaned.strip(' \t\r\n|')
def _ensure_pipe_title(title: str, suffix: str) -> str:
    clean = _sanitize_copy(title)
    if ' | ' in clean:
        return clean
    else:
        if '|' in clean:
            parts = [p.strip() for p in clean.split('|') if p.strip()]
            if len(parts) >= 2:
                return ' | '.join(parts)
        if clean:
            return f'{clean} | {suffix}'
        else:
            return suffix
def _strip_json_fences(raw: str) -> str:
    text = raw.strip()
    if text.startswith('```'):
        text = re.sub('^```(?:json)?\\s*', '', text)
        text = re.sub('\\s*```$', '', text)
    return text.strip()
_last_errors: Dict[str, Dict[str, Any]] = {}
def _scope(api_key: Optional[str]) -> str:
    return hashlib.sha256((api_key or '').strip().encode('utf-8')).hexdigest()[:16]
def clear_last_error(api_key: Optional[str]=None) -> None:
    if api_key is None:
        _last_errors.clear()
    else:
        _last_errors.pop(_scope(api_key), None)
def get_last_error(api_key: Optional[str]='') -> Optional[Dict[str, Any]]:
    err = _last_errors.get(_scope(api_key)) if (api_key or '').strip() else None
    return dict(err) if err else None
def clean_error_text(message: str, secrets: Sequence[str]) -> str:
    text = message or ''
    try:
        parsed = json.loads(text)
        inner = parsed.get('error', {}).get('message') if isinstance(parsed, dict) else None
        if isinstance(inner, str) and inner:
                text = inner
    except (ValueError, AttributeError):
        pass
    for secret in secrets:
        if secret:
            text = text.replace(secret, '***')
    return text[:500]
def is_google_error(message: str) -> bool:
    try:
        parsed = json.loads(message or '')
    except ValueError:
        return False
    inner = parsed.get('error', {}).get('message') if isinstance(parsed, dict) and isinstance(parsed.get('error'), dict) else None
    return isinstance(inner, str) and bool(inner)
def _record_error(api_key: str, status: int, message: str, secrets: Sequence[str], code: str='') -> Dict[str, Any]:
    text = clean_error_text(message, secrets)
    entry = {'status': status, 'message': text, 'at': datetime.now(timezone.utc).isoformat(), 'code': code, 'google': is_google_error(message)}
    _last_errors[_scope(api_key)] = entry
    return dict(entry)
def _remember_error(api_key: str, status: int, message: str, secrets: Sequence[str], code: str='') -> str:
    return str(_record_error(api_key, status, message, secrets, code=code)['message'])
def gemini_base_and_headers(api_key: str) -> tuple[str, Dict[str, str], tuple[str, ...]]:
    base = (os.getenv('GEMINI_API_BASE') or '').strip().rstrip('/') or GOOGLE_GEMINI_BASE
    relay_key = (os.getenv('GEMINI_RELAY_KEY') or '').strip()
    headers = {'x-goog-api-key': api_key}
    if base != GOOGLE_GEMINI_BASE and relay_key:
            headers['x-relay-key'] = relay_key
    return (base, headers, (api_key, relay_key))
def gemini_request_target(model: str, api_key: str) -> tuple[str, Dict[str, str], tuple[str, ...]]:
    base, headers, secrets = gemini_base_and_headers(api_key)
    chosen = (model or DEFAULT_GEMINI_MODEL).strip()
    if not _MODEL_NAME_RE.fullmatch(chosen):
        chosen = DEFAULT_GEMINI_MODEL
    return (f'{base}/v1beta/models/{chosen}:generateContent', headers, secrets)
@(DEFAULT_GEMINI_MODEL, 0.3, 600)
async def _call_gemini_result(prompt: str, api_key: Optional[str], model: str, temperature: float, max_tokens: int) -> tuple[Optional[str], Optional[Dict[str, Any]]]:
    # irreducible cflow, using cdg fallback
    # ***<module>._call_gemini_result: Failure: Compilation Error
    key = (api_key or '').strip()
    if not key:
        return (None, None)
    else:
        url, headers, secrets = gemini_request_target(model, key)
        client = get_shared_client()
        res = await client.post(url, headers=headers, json={'contents': [{'parts': [{'text': prompt}]}], 'generationConfig': {'temperature': temperature, 'maxOutputTokens': max_tokens}}, timeout=20.0)
        if res.status_code != 200:
            err = _record_error(key, res.status_code, res.text, secrets)
            logger.warning('[AiPlugins] Gemini API returned %s: %s', res.status_code, str(err['message'])[:200])
            return (None, err)
            data = res.json()
            candidates = data.get('candidates', [])
            if not candidates:
                return (None, _record_error(key, 0, tr('Gemini не вернул вариантов ответа.'), secrets))
                if candidates[0].get('finishReason') == 'MAX_TOKENS':
                    return (None, _record_error(key, 0, tr('Ответ ИИ оборван: ему не хватило места.'), secrets, code='truncated'))
                    text = candidates[0].get('content', {}).get('parts', [{}])[0].get('text', '')
                    clear_last_error(key)
                    return text.strip() or (None, None)
                except httpx.TimeoutException as exc:
                        err = _record_error(key, 0, str(exc) or type(exc).__name__, secrets, code='timeout')
                        logger.warning('[AiPlugins] Gemini call timed out: %s', err['message'])
                        return (None, err)
                    except (httpx.HTTPError, ValueError, KeyError, IndexError) as exc:
                            err = _record_error(key, 0, str(exc) or type(exc).__name__, secrets)
                            logger.warning('[AiPlugins] Gemini call failed: %s', err['message'])
                            return (None, err)
@(DEFAULT_GEMINI_MODEL, 0.3, 600)
async def _call_gemini(prompt: str, api_key: Optional[str], model: str, temperature: float, max_tokens: int) -> Optional[str]:
    text, _ = await _call_gemini_result(prompt, api_key=api_key, model=model, temperature=temperature, max_tokens=max_tokens)
    return text
@('', None, DEFAULT_GEMINI_MODEL, '')
async def consult_before_purchase(lot_title: str, lot_description: str, price_rub: float, buyer_message: str, faq: str, api_key: Optional[str], model: str, system_prompt: str) -> Dict[str, Any]:
    stop = _find_stop_word(buyer_message)
    if stop is not None:
        return {'reply': tr('Передаю ваш вопрос продавцу — он ответит в ближайшее время.'), 'escalate': True, 'reason': f'stop_word:{stop}'}
    else:
        extra_rule = f'\nSeller custom instruction: {system_prompt}' if system_prompt.strip() else ''
        faq_block = f'\nFAQ: {faq}' if faq.strip() else ''
        prompt = f'You are a polite digital goods store consultant. Answer ONLY based on the lot data below. Never promise refunds, discounts, or off-lot terms. If the answer is not in the lot data, tell the buyer to wait for the seller.{extra_rule}\n\nLot: {lot_title}\nPrice: {price_rub} RUB\nDescription: {lot_description}{faq_block}\n\nBuyer question: {buyer_message}\n\nOutput ONLY the reply text to the buyer in the buyer\'s language, without quotes or explanations.'
        ai_reply = await _call_gemini(prompt, api_key=api_key, model=model, temperature=0.2, max_tokens=350)
        if ai_reply:
            if _find_stop_word(ai_reply) is not None:
                return {'reply': tr('Передаю ваш вопрос продавцу — он уточнит детали в ближайшее время.'), 'escalate': True, 'reason': 'unsafe_reply'}
            else:
                return {'reply': ai_reply, 'escalate': False, 'reason': ''}
        else:
            fallback = tr('Товар «{title}» стоит {price} ₽. Подробности указаны в описании лота; если нужен дополнительный комментарий, продавец скоро ответит.', title=lot_title, price=int(price_rub) if float(price_rub).is_integer() else price_rub)
            return {'reply': fallback, 'escalate': False, 'reason': 'fallback'}
@(4, None, DEFAULT_GEMINI_MODEL, '')
async def generate_review_reply(rating: int, review_text: str, product_name: str, auto_send_min_rating: int, api_key: Optional[str], model: str, system_prompt: str) -> Dict[str, Any]:
    auto_send = int(rating) >= int(auto_send_min_rating)
    extra_rule = f'\nSeller instruction: {system_prompt}' if system_prompt.strip() else ''
    prompt = f'You are a digital goods seller. Write a short, polite reply to the buyer\'s review in the review\'s language.{extra_rule}\n\nProduct: {product_name}\nRating: {rating}/5\nReview text: {review_text}\n\nOutput ONLY the reply text without quotes.'
    ai_reply = await _call_gemini(prompt, api_key=api_key, model=model, temperature=0.4, max_tokens=250)
    if ai_reply:
        return {'reply': ai_reply, 'auto_send': auto_send}
    else:
        if auto_send:
            fallback = tr('Спасибо за покупку и отзыв о «{product}»! Будем рады видеть вас снова.', product=product_name)
        else:
            fallback = tr('Спасибо за обратную связь по «{product}». Мы проверим ситуацию и постараемся помочь.', product=product_name)
        return {'reply': fallback, 'auto_send': auto_send}
@('en', None, DEFAULT_GEMINI_MODEL, 500, 'chat')
async def translate_chat_message(text: str, target_lang: str, api_key: Optional[str], model: str, max_tokens: int, purpose: str) -> Dict[str, Any]:
    # ***<module>.translate_chat_message: Failure: Different control flow
    detected_lang = _detect_lang(text)
    normalized_target = 'ru' if (target_lang or '').lower().startswith('ru') else 'en'
    if purpose == 'lot' and normalized_target == 'en':
        already = not _CYRILLIC_RE.search(text)
    else:
        already = detected_lang == normalized_target
    if not already and (not text.strip()):
        return {'translated_text': text, 'detected_lang': detected_lang}
    else:
        target_name = 'Russian' if normalized_target == 'ru' else 'English'
        what = 'marketplace lot text (a name or a description)' if purpose == 'lot' else 'marketplace chat message'
        prompt = f'Translate the following {what} to {target_name}. Preserve all order IDs (like #ORD-123), activation codes, nicknames, URLs, game titles, and gaming terms exactly as-is. ' + ('Keep line breaks, lists and HTML tags as they are. ' if purpose == 'lot' else '') + f'Output ONLY the translated text.\n\n{text}'
        ai_reply, call_error = await _call_gemini_result(prompt, api_key=api_key, model=model, temperature=0.1, max_tokens=max_tokens)
        if ai_reply:
            return {'translated_text': ai_reply, 'detected_lang': detected_lang}
        else:
            return {'translated_text': text, 'detected_lang': detected_lang, 'error': translate_error(api_key, call_error)}
@('ggsel', None, DEFAULT_GEMINI_MODEL)
async def generate_unique_lot_copy(title: str, bullet_points: Sequence[str], marketplace: str, api_key: Optional[str], model: str) -> Dict[str, str]:
    mp = (marketplace or 'ggsel').lower()
    bullets_str = '\n'.join((f'- {b}' for b in bullet_points if str(b).strip()))
    prompt = f'Generate unique lot title and description in Russian and English for marketplace {mp}. Return strict JSON with keys: title_ru, description_ru, title_en, description_en.\nRules: use \' | \' separator in titles; never use brackets 【 or 】; never use clichés like \'24/7\', \'100% guarantee\', \'instantly\'. Write naturally.\n\nBase title: {title}\nBullet points:\n{bullets_str}'
    ai_raw = await _call_gemini(prompt, api_key=api_key, model=model, temperature=0.5, max_tokens=800)
    parsed = {}
    if ai_raw:
        try:
            loaded = json.loads(_strip_json_fences(ai_raw))
            if isinstance(loaded, dict):
                parsed = loaded
        except ValueError:
            parsed = {}
    clean_bullets = [b.strip() for b in bullet_points if str(b).strip()]
    fallback_desc_ru = '\n'.join((f'• {b}' for b in clean_bullets)) or _sanitize_copy(title)
    fallback_desc_en = '\n'.join((f'• {b}' for b in clean_bullets)) or _sanitize_copy(title)
    suffix_ru = _RU_TITLE_AUTO if mp == 'ggsel' else _RU_TITLE_FAST
    title_ru = _ensure_pipe_title(str(parsed.get('title_ru') or title), suffix_ru)
    title_en = _ensure_pipe_title(str(parsed.get('title_en') or title), 'Auto Delivery')
    desc_ru = _sanitize_copy(str(parsed.get('description_ru') or fallback_desc_ru))
    desc_en = _sanitize_copy(str(parsed.get('description_en') or fallback_desc_en))
    return {'title_ru': title_ru, 'description_ru': desc_ru, 'title_en': title_en, 'description_en': desc_en}