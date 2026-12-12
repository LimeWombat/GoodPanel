# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/gemini_chat_service.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import logging
import os
from typing import List, Optional
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.i18n import tr
from app.models.chat import ChatConversation, ChatMessage, ChatSettingsModel
from app.models.order import Order
from app.schemas.chat import AiSuggestResponse
from app.services.ai_plugins_service import DEFAULT_GEMINI_MODEL, _remember_error, clean_error_text, gemini_request_target, is_google_error
from app.services.ai_reply_common import redact, secret_fragments
from app.services.ai_translate_error import is_html_page, relay_error_message
logger = logging.getLogger(__name__)
class GeminiChatService:
    @classmethod
    async def get_or_create_settings(cls, db: AsyncSession) -> ChatSettingsModel:
        stmt = select(ChatSettingsModel).limit(1)
        res = await db.execute(stmt)
        settings_row = res.scalar_one_or_none()
        if not settings_row:
            settings_row = ChatSettingsModel(gemini_enabled=False, gemini_model=DEFAULT_GEMINI_MODEL, sound_enabled=True, desktop_notifications_enabled=False, auto_pause_autoresponder=True, autoresponder_pause_minutes=30)
            db.add(settings_row)
            await db.commit()
            await db.refresh(settings_row)
        return settings_row
    @classmethod
    async def generate_suggested_reply(cls, db: AsyncSession, conversation_id: int, custom_instruction: Optional[str]=None) -> AiSuggestResponse:
        settings_row = await cls.get_or_create_settings(db)
        if not settings_row.gemini_enabled:
            raise HTTPException(status_code=400, detail=tr('Интеграция с Gemini AI Copilot отключена в настройках чата. Включите ее для генерации ответов.'))
        else:
            api_key = settings_row.gemini_api_key or os.getenv('GEMINI_API_KEY')
            if not api_key:
                raise HTTPException(status_code=400, detail=tr('API ключ Gemini не настроен. Укажите действительный Gemini API ключ в настройках чата.'))
            else:
                conv = await db.get(ChatConversation, conversation_id)
                if not conv:
                    raise HTTPException(status_code=404, detail=tr('Диалог не найден.'))
                else:
                    order_info = ''
                    secrets = []
                    if conv.order_id:
                        order = await db.get(Order, conv.order_id)
                        if order:
                            secrets = secret_fragments(order.delivery_payload_delivered)
                            order_info = f"\nДанные заказа #{order.external_order_id}:\n- Товар: {order.product_name or 'Цифровой товар'}\n- Статус заказа: {order.status}\n- Сумма: {order.total_price} {order.currency}\n- Товар выдан покупателю: {('да' if order.delivery_payload_delivered else 'еще нет')}\n"
                    stmt = select(ChatMessage).where(ChatMessage.conversation_id == conversation_id).order_by(ChatMessage.created_at.desc()).limit(10)
                    msg_res = await db.execute(stmt)
                    messages = list(reversed(msg_res.scalars().all()))
                    history_lines = []
                    for m in messages:
                        role = 'Покупатель' if m.sender_type == 'buyer' else 'Продавец / Бот'
                        history_lines.append(f"{role}: {redact(m.content or '', secrets)}")
                    chat_history = '\n'.join(history_lines) if history_lines else 'История сообщений пуста.'
                    system_prompt = settings_row.gemini_system_prompt or 'Ты — вежливый сотрудник службы поддержки маркетплейса цифровых товаров. Отвечай кратко, по делу и дружелюбно. Если покупатель задает вопрос о товаре или доставке, используй предоставленные данные заказа.'
                    user_prompt = f'Системная инструкция: {system_prompt}\n\nПлощадка: {conv.marketplace}\nИмя покупателя: {conv.buyer_name}\n{order_info}\nХронология переписки:\n{chat_history}\n\n'
                    if custom_instruction:
                        user_prompt += f'Дополнительное указание оператора: {custom_instruction}\n\n'
                    user_prompt += 'Сгенерируй готовый текст ответа покупателю от лица продавца. Выводи ТОЛЬКО текст сообщения без кавычек, префиксов \'Продавец:\' и пояснений.'
                    model = settings_row.gemini_model or DEFAULT_GEMINI_MODEL
                    url, headers, secrets = gemini_request_target(model, api_key)
                    try:
                        from app.core.shared_transport import get_shared_client
                        client = get_shared_client()
                        res = await client.post(url, headers=headers, json={'contents': [{'parts': [{'text': user_prompt}]}], 'generationConfig': {'temperature': 0.3, 'maxOutputTokens': 500}}, timeout=20.0)
                        if res.status_code != 200:
                            shown = _remember_error(api_key, res.status_code, res.text, secrets)
                            logger.error('[GeminiChat] API error %s: %s', res.status_code, shown)
                            if is_html_page(shown) or not is_google_error(res.text):
                                raise HTTPException(status_code=502, detail=relay_error_message(res.status_code))
                            else:
                                raise HTTPException(status_code=502, detail=tr('Ошибка Gemini API: {status_code} - {item}', status_code=res.status_code, item=shown[:200]))
                        else:
                            data = res.json()
                            candidates = data.get('candidates', [])
                            if not candidates:
                                raise HTTPException(status_code=502, detail=tr('Gemini не вернул вариантов ответа.'))
                            else:
                                suggested_text = candidates[0].get('content', {}).get('parts', [{}])[0].get('text', '').strip()
                                return AiSuggestResponse(suggested_reply=suggested_text, model_used=model, context_summary=tr('Контекст: {buyer_name} ({marketplace})', buyer_name=conv.buyer_name, marketplace=conv.marketplace))
                    except HTTPException:
                        raise
                    except Exception as e:
                        shown = clean_error_text(str(e), (api_key, os.getenv('GEMINI_RELAY_KEY') or ''))
                        logger.error('[GeminiChat] Exception calling Gemini: %s', shown)
                        raise HTTPException(status_code=500, detail=tr('Внутренняя ошибка генерации ответа: {e}', e=shown))