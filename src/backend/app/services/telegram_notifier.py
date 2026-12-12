# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/telegram_notifier.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import asyncio
import html
import logging
import re
from typing import Any, Dict, List, Optional, Tuple
from app.core import service_health
from app.core.config import settings
from app.core.i18n import tr, tr_key
from app.core.shared_transport import get_shared_client
from app.services import telegram_http, telegram_topics_repair
logger = logging.getLogger(__name__)
_TG_TAG = re.compile('<(/?)(b|i|u|s|code|pre|a)\\b[^>]*>', re.I)
def trim_html(text: str, limit: int=4000) -> str:
    if len(text) <= limit:
        return text
    else:
        cut = text[:limit - 40]
        lt = cut.rfind('<')
        if lt > cut.rfind('>'):
            cut = cut[:lt]
        amp = cut.rfind('&')
        if amp > cut.rfind(';') and len(cut) - amp < 10:
                cut = cut[:amp]
        open_tags = []
        for m in _TG_TAG.finditer(cut):
            name = m.group(2).lower()
            if m.group(1):
                if name in open_tags:
                    open_tags.remove(name)
            else:
                open_tags.append(name)
        return cut + '…' + ''.join((f'</{t}>' for t in reversed(open_tags)))
RETRY_DELAYS = (1.0, 3.0)
SENT = 'sent'
RETRY = 'retry'
REFUSED = 'refused'
TOPIC_INFO = 'info'
TOPIC_IMPORTANT = 'important'
TOPIC_MESSAGES = 'messages'
TOPIC_TECH = 'tech'
TOPIC_NAMES = {TOPIC_INFO: tr_key('📊 Общая информация'), TOPIC_IMPORTANT: tr_key('🔔 Заказы'), TOPIC_MESSAGES: tr_key('💬 Сообщения'), TOPIC_TECH: tr_key('⚙️ Лоты и цены')}
def topic_name(topic: str) -> str:
    return tr(TOPIC_NAMES[topic])
MARKETPLACE_LABELS = {'funpay': 'FunPay', 'ggsel': 'GGSel', 'digiseller': 'Plati'}
TOPIC_SETTINGS = {TOPIC_INFO: 'TELEGRAM_TOPIC_INFO_ID', TOPIC_IMPORTANT: 'TELEGRAM_TOPIC_IMPORTANT_ID', TOPIC_MESSAGES: 'TELEGRAM_TOPIC_MESSAGES_ID', TOPIC_TECH: 'TELEGRAM_TOPIC_TECH_ID'}
class TelegramNotifier:
    _override_token: Optional[str] = None
    _override_chat_id: Optional[str] = None
    @classmethod
    def configure(cls, bot_token: Optional[str]=None, chat_id: Optional[str]=None) -> None:
        if bot_token:
            cls._override_token = bot_token.strip()
        if chat_id:
            cls._override_chat_id = str(chat_id).strip()
    @classmethod
    def get_credentials(cls) -> Tuple[str, str]:
        token = cls._override_token or settings.TELEGRAM_BOT_TOKEN or ''
        chat_id = cls._override_chat_id or settings.TELEGRAM_ADMIN_CHAT_ID or ''
        return (token, chat_id)
    @classmethod
    def thread_for(cls, topic: str, chat_id: Optional[str]=None) -> Optional[int]:
        if chat_id and str(chat_id) != cls.get_credentials()[1]:
            return
        else:
            raw = str(getattr(settings, TOPIC_SETTINGS.get(topic, ''), '') or '').strip()
            return int(raw) if raw.lstrip('-').isdigit() else None
    @classmethod
    def message_payload(cls, chat_id: str, text: str, topic: str, reply_markup: Optional[Dict[str, Any]]=None) -> Dict[str, Any]:
        payload = {'chat_id': chat_id, 'text': text, 'parse_mode': 'HTML', 'disable_web_page_preview': True}
        thread_id = cls.thread_for(topic, chat_id)
        if thread_id:
            payload['message_thread_id'] = thread_id
        if reply_markup:
            payload['reply_markup'] = reply_markup
        return payload
    @classmethod
    async def post_once(cls, token: str, payload: Dict[str, Any], *, base: Optional[str]=None) -> Tuple[str, str]:
        # irreducible cflow, using cdg fallback
        # ***<module>.TelegramNotifier.post_once: Failure: Compilation Error
        url = telegram_http.bot_url(token, 'sendMessage', base=base)
            client = await telegram_http.pick_client(get_shared_client())
            resp = await client.post(url, json=payload, timeout=8.0)
            if 'message_thread_id' in payload and telegram_topics_repair.is_thread_error(resp.status_code, resp.text):
                    logger.warning(f"[TelegramNotifier] Topic {payload['message_thread_id']} is gone ({resp.text[:200]}); sending without it")
                    payload.pop('message_thread_id')
                    resp = await client.post(url, json=payload, timeout=8.0)
            if resp.status_code == 400:
                logger.warning(f'[TelegramNotifier] Telegram API returned 400 with parse_mode=HTML: {resp.text}. Retrying without parse_mode...')
                retry_payload = {k: v for k, v in payload.items() if k != 'parse_mode'}
                resp = await client.post(url, json=retry_payload, timeout=8.0)
                if resp.status_code == 400:
                    logger.error(f'[TelegramNotifier] Telegram retry returned {resp.status_code}: {resp.text}')
                    return (REFUSED, f'HTTP 400: {resp.text[:200]}')
                if resp.status_code == 200:
                    service_health.record_ok('telegram')
                    return (SENT, '')
                    if base is None:
                        telegram_http.note_relay_answer(resp, url)
                    problem = f'HTTP {resp.status_code}: {resp.text[:200]}'
                    if resp.status_code != 429 and resp.status_code < 500:
                        logger.error(f'[TelegramNotifier] Telegram API returned {problem}; not retrying')
                        return (REFUSED, problem)
                        return (RETRY, problem)
                        except Exception as e:
                                return (RETRY, f'{type(e).__name__}: {e}' if str(e) else type(e).__name__)
    @classmethod
    async def send_message(cls, text: str, token: Optional[str]=None, chat_id: Optional[str]=None, topic: str=TOPIC_TECH, reply_markup: Optional[Dict[str, Any]]=None, kind: Optional[str]=None, dedupe_key: Optional[str]=None) -> bool:
        from app.services import notification_prefs, telegram_outbox
        if kind is None:
            import sys
            kind = notification_prefs.kind_of_module(sys._getframe(1).f_globals.get('__name__', ''))
        if not notification_prefs.enabled(kind):
            return False
        else:
            tok = token or cls.get_credentials()[0]
            cid = chat_id or cls.get_credentials()[1]
            if not tok or not cid:
                logger.debug('[TelegramNotifier] Token or chat_id not configured, skipping')
                return False
            else:
                trimmed_text = trim_html(str(text))
                if token is None and telegram_outbox.running() and await telegram_outbox.enqueue(cid, topic, trimmed_text, reply_markup, dedupe_key=dedupe_key):
                    return True
                else:
                    payload = cls.message_payload(cid, trimmed_text, topic, reply_markup)
                    last_problem = ''
                    for attempt in range(len(RETRY_DELAYS) + 1):
                        outcome, last_problem = await cls.post_once(tok, payload)
                        if outcome == SENT:
                            return True
                        else:
                            if outcome == REFUSED:
                                return False
                            else:
                                if attempt < len(RETRY_DELAYS):
                                    logger.warning(f'[TelegramNotifier] Send failed ({last_problem}); retry {attempt + 1}/{len(RETRY_DELAYS)}')
                                    await asyncio.sleep(RETRY_DELAYS[attempt])
                    logger.error(f'[TelegramNotifier] Message NOT delivered after {len(RETRY_DELAYS) + 1} attempts: {last_problem}')
                    service_health.record_error('telegram', last_problem)
                    return False
    @classmethod
    async def ensure_topics(cls) -> Tuple[bool, str]:
        # irreducible cflow, using cdg fallback
        # ***<module>.TelegramNotifier.ensure_topics: Failure: Compilation Error
        from app.core.env_file import persist_env_var
        tok, cid = cls.get_credentials()
        if not tok or not cid:
            return (False, tr('Бот или chat id не настроены'))
        else:
            missing = [t for t in TOPIC_NAMES if not cls.thread_for(t)]
            if not missing:
                return (True, tr('Вкладки уже настроены'))
            else:
                for topic in missing:
                    resp = await telegram_http.post(tok, 'createForumTopic', {'chat_id': cid, 'name': topic_name(topic)}, direct=get_shared_client())
                        data = resp.json() if resp.status_code == 200 else {}
                        thread_id = (data.get('result') or {}).get('message_thread_id')
                        if not thread_id:
                            logger.info(f'[TelegramNotifier] createForumTopic refused: HTTP {resp.status_code} {resp.text[:200]}')
                            return (False, tr('Telegram не дал создать вкладки. Включите у бота режим тем: @BotFather → ваш бот → Bot Settings → Threaded Mode, затем здесь нажмите «Создать вкладки».'))
                        else:
                            key = TOPIC_SETTINGS[topic]
                            setattr(settings, key, str(thread_id))
                            persist_env_var(key, str(thread_id))
                            logger.info(f'[TelegramNotifier] Topic {topic} created: thread {thread_id}')
                return (True, tr('Вкладки созданы: ') + ', '.join((f'«{topic_name(t)}»' for t in missing)))
                        except Exception as e:
                                logger.info(f'[TelegramNotifier] createForumTopic failed: {type(e).__name__}')
                                return (False, telegram_http.plain_net_error(e))
    @classmethod
    async def sync_topic_names(cls, force: bool=False) -> List[str]:
        # ***<module>.TelegramNotifier.sync_topic_names: Failure: Different control flow
        tok, cid = cls.get_credentials()
        if not tok or not cid:
            return []
        else:
            signature = ','.join((f'{t}:{cls.thread_for(t)}:{topic_name(t)}' for t in TOPIC_NAMES if cls.thread_for(t)))
            if not force and signature == (getattr(settings, 'TELEGRAM_TOPIC_NAMES_SYNCED', '') or ''):
                return []
            else:
                done = []
                calls = [('editForumTopic', {'chat_id': cid, 'message_thread_id': thread, 'name': topic_name(t)}, topic_name(t)) for t in TOPIC_NAMES]
                for method, payload, label in calls:
                    try:
                        resp = await telegram_http.post(tok, method, payload, direct=get_shared_client())
                    except Exception as e:
                        logger.info(f'[TelegramNotifier] {method} failed: {type(e).__name__}')
                        pass
                    else:
                        if telegram_topics_repair.is_topic_unchanged(resp.status_code, resp.text):
                            done.append(label)
                        else:
                            logger.info(f'[TelegramNotifier] {method} refused: HTTP {resp.status_code} {resp.text[:200]}')
                if len(done) == len(calls):
                    from app.core.env_file import persist_env_var
                    settings.TELEGRAM_TOPIC_NAMES_SYNCED = signature
                    persist_env_var('TELEGRAM_TOPIC_NAMES_SYNCED', signature)
                return done
    @staticmethod
    def plain_error(status: int, body: str) -> str:
        low = (body or '').lower()
        if status in (401, 404) or 'unauthorized' in low:
            return tr('Telegram не принял токен бота: скопируйте его из @BotFather целиком, без пробелов')
        else:
            if 'chat not found' in low:
                return tr('Бот не знает этот чат: откройте своего бота в Telegram, нажмите «Запустить» (/start) и повторите')
            else:
                if 'bot was blocked' in low or 'user is deactivated' in low:
                    return tr('Бот заблокирован в этом чате: разблокируйте его в Telegram и нажмите /start')
                else:
                    if 'can\'t initiate conversation' in low or 'forbidden' in low:
                        return tr('Бот не может написать первым: откройте его в Telegram и нажмите «Запустить» (/start)')
                    else:
                        if status == 429:
                            return tr('Telegram просит подождать минуту: слишком много запросов')
                        else:
                            return tr('Telegram ответил ошибкой {status}', status=status)
    @classmethod
    async def get_bot_info(cls, token: Optional[str]=None) -> Dict[str, Any]:
        # irreducible cflow, using cdg fallback
        # ***<module>.TelegramNotifier.get_bot_info: Failure: Compilation Error
        token = (token if token is not None else cls.get_credentials()[0] or '').strip()
        if not token or ':' not in token:
            return {'ok': False, 'error': tr('Это не похоже на токен бота: он выглядит как 123456789:ABC...')}
            client = await telegram_http.pick_client(get_shared_client())
            resp = await client.get(telegram_http.bot_url(token, 'getMe'), timeout=10.0)
                if resp.status_code != 200:
                    from app.core.service_health import mask_secrets
                    logger.info(f'[TelegramNotifier] getMe refused: {mask_secrets(resp.text[:200])}')
                    return {'ok': False, 'error': cls.plain_error(resp.status_code, resp.text)}
                else:
                    me = (resp.json() or {}).get('result') or {}
                    return {'ok': True, 'username': me.get('username') or '', 'name': me.get('first_name') or ''}
                except Exception as e:
                        logger.info(f'[TelegramNotifier] getMe failed: {type(e).__name__}')
                        return {'ok': False, 'error': telegram_http.plain_net_error(e)}
    @classmethod
    async def send_test_message(cls, token: str, chat_id: str) -> Tuple[bool, str]:
        # irreducible cflow, using cdg fallback
        # ***<module>.TelegramNotifier.send_test_message: Failure: Compilation Error
        from app.services.supplier_modules import nova_on
        text = tr('<b>Тестовое сообщение из панели</b>\n\nУведомления работают: сюда придут новые заказы, сообщения покупателей и сбои автовыдачи') + (tr(' и низкий баланс Nova Gifts.') if nova_on() else '.') + tr('\nНапишите /menu — откроется сводка по площадкам.')
        payload = {'chat_id': chat_id.strip(), 'text': text[:4000], 'parse_mode': 'HTML'}
            resp = await telegram_http.post(token.strip(), 'sendMessage', payload, direct=get_shared_client(), timeout=8.0)
            if resp.status_code == 200:
                return (True, tr('Сообщение доставлено в Telegram'))
                from app.core.service_health import mask_secrets
                logger.info(f'[TelegramNotifier] Test message refused: {mask_secrets(resp.text[:200])}')
                return (False, cls.plain_error(resp.status_code, resp.text))
                    except Exception as e:
                            logger.info(f'[TelegramNotifier] Test message failed: {type(e).__name__}')
                            return (False, telegram_http.plain_net_error(e))
    @classmethod
    async def notify_new_order(cls, marketplace: str, order_id: str, product_name: str, price: float, currency: str, customer: str, details: Optional[List[str]]=None, delivered: bool=False) -> bool:
        safe_market = html.escape(str(marketplace).upper())
        safe_order_id = html.escape(str(order_id))
        safe_prod = html.escape(str(product_name))
        safe_curr = html.escape(str(currency))
        safe_customer = html.escape(str(customer))
        text = tr('💰 <b>Новый заказ на {safe_market}!</b>\n\n🛒 <b>Товар:</b> {safe_prod}\n🧾 <b>Заказ №:</b> <code>{safe_order_id}</code>\n💵 <b>Сумма:</b> {price} {safe_curr}\n👤 <b>Покупатель:</b> {safe_customer}', safe_market=safe_market, safe_prod=safe_prod, safe_order_id=safe_order_id, price=price, safe_curr=safe_curr, safe_customer=safe_customer)
        if delivered:
            text += '\n' + tr('⚡ <b>Автовыдача:</b> Успешно отправлено')
        if details:
            text += '\n' + '\n'.join(details)
        return await cls.send_message(text, topic=TOPIC_IMPORTANT, kind='order_new', dedupe_key=f'order_new:{marketplace}:{order_id}')
    @classmethod
    async def notify_order_delivered(cls, marketplace: str, order_id: str, product_name: str, price: float, currency: str, customer: str, details: Optional[List[str]]=None) -> bool:
        safe_market = html.escape(str(marketplace).upper())
        safe_order_id = html.escape(str(order_id))
        safe_prod = html.escape(str(product_name))
        safe_curr = html.escape(str(currency))
        safe_customer = html.escape(str(customer))
        text = tr('✅ <b>Заказ №<code>{safe_order_id}</code> успешно выдан!</b>\n\n🏪 <b>Площадка:</b> {safe_market}\n🛒 <b>Товар:</b> {safe_prod}\n💵 <b>Сумма:</b> {price} {safe_curr}\n👤 <b>Покупатель:</b> {safe_customer}\n⚡ <b>Статус:</b> Товар доставлен покупателю', safe_order_id=safe_order_id, safe_market=safe_market, safe_prod=safe_prod, price=price, safe_curr=safe_curr, safe_customer=safe_customer)
        if details:
            text += '\n' + '\n'.join(details)
        return await cls.send_message(text, topic=TOPIC_IMPORTANT, kind='order_delivered', dedupe_key=f'order_delivered:{marketplace}:{order_id}')
    @classmethod
    async def notify_manual_fulfillment_required(cls, marketplace: str, order_id: str, product_name: str, reason: str) -> bool:
        safe_market = html.escape(str(marketplace).upper())
        safe_order_id = html.escape(str(order_id))
        safe_prod = html.escape(str(product_name))
        safe_reason = html.escape(str(reason))
        text = tr('🚨 <b>ТРЕБУЕТСЯ РУЧНАЯ ВЫДАЧА!</b>\n\n🏪 <b>Площадка:</b> {safe_market}\n🧾 <b>Заказ №:</b> <code>{safe_order_id}</code>\n🛒 <b>Товар:</b> {safe_prod}\n❌ <b>Причина:</b> {safe_reason}\n\n👉 <i>Откройте панель управления и выдайте заказ вручную через кнопку «Ручная выдача».</i>', safe_market=safe_market, safe_order_id=safe_order_id, safe_prod=safe_prod, safe_reason=safe_reason)
        return await cls.send_message(text, topic=TOPIC_IMPORTANT, kind='order_manual')
    @classmethod
    async def notify_buyer_input_problem(cls, marketplace: str, order_id: str, product_name: str, buyer_name: str, buyer_text: str) -> bool:
        text = tr('⚠️ <b>{marketplace}: данные покупателя не распознаны</b>\n\n🧾 <b>Заказ №:</b> <code>{order_id}</code>\n🛒 <b>Товар:</b> {product}\n👤 <b>Покупатель:</b> {buyer}\n💬 <b>Прислал:</b> <i>«{text}»</i>\n\n🤖 <i>Бот попросил прислать данные в нужном формате. Заказ ждёт.</i>', marketplace=html.escape(str(marketplace).upper()), order_id=html.escape(str(order_id)), product=html.escape(str(product_name)), buyer=html.escape(str(buyer_name)), text=html.escape(str(buyer_text)[:300]))
        return await cls.send_message(text, topic=TOPIC_MESSAGES, kind='order_manual')
    @classmethod
    async def notify_out_of_stock(cls, marketplace: str, order_id: str, product_name: str) -> bool:
        safe_market = html.escape(str(marketplace).upper())
        safe_order_id = html.escape(str(order_id))
        safe_prod = html.escape(str(product_name))
        text = tr('⚠️ <b>ВНИМАНИЕ! ТОВАР ЗАКОНЧИЛСЯ!</b>\n\nПлощадка: {safe_market}\nЗаказ №: <code>{safe_order_id}</code>\nТовар: <b>{safe_prod}</b>\n❌ Автовыдача не удалась из-за отсутствия товара на складе поставщика!', safe_market=safe_market, safe_order_id=safe_order_id, safe_prod=safe_prod)
        return await cls.send_message(text, topic=TOPIC_IMPORTANT, kind='supplier_stock')
    @classmethod
    async def notify_low_balance(cls, balance: float, currency: str='USD', threshold: float=5.0) -> bool:
        safe_curr = html.escape(str(currency))
        text = tr('⚠️ <b>ВНИМАНИЕ: НИЗКИЙ БАЛАНС NOVA GIFTS!</b>\n\n💵 Текущий остаток: <b>${balance:.2f} {safe_curr}</b>\n📉 Порог предупреждения: <b>${threshold:.2f} {safe_curr}</b>\n\n⚡ <i>Пополните баланс Nova Gifts, чтобы избежать остановок автовыдачи и сбоев в доставке заказов.</i>', balance=balance, safe_curr=safe_curr, threshold=threshold)
        return await cls.send_message(text, topic=TOPIC_IMPORTANT, kind='low_balance')
    @classmethod
    async def notify_lot_status(cls, game_name: str, marketplace: str, status: str, reason: str) -> bool:
        safe_game = html.escape(str(game_name))
        safe_market = html.escape(str(marketplace).upper())
        safe_reason = html.escape(str(reason))
        if status == 'paused':
            text = tr('⏸️ <b>Лот временно скрыт на {safe_market}</b>\n\n🎮 <b>Товар:</b> {safe_game}\nℹ️ <b>Причина:</b> {safe_reason}\n<i>Как только товар снова появится у Nova Gifts, лот автоматически возобновит работу.</i>', safe_market=safe_market, safe_game=safe_game, safe_reason=safe_reason)
        else:
            if status == 'updated':
                text = tr('🔧 <b>Лот обновлён автоматически на {safe_market}</b>\n\n🎮 <b>Товар:</b> {safe_game}\nℹ️ <b>Что сделано:</b> {safe_reason}', safe_market=safe_market, safe_game=safe_game, safe_reason=safe_reason)
            else:
                text = tr('▶️ <b>Лот возобновлен на {safe_market}!</b>\n\n🎮 <b>Товар:</b> {safe_game}\n✅ <b>Статус:</b> Товар снова в наличии у поставщика Nova Gifts.', safe_market=safe_market, safe_game=safe_game)
        return await cls.send_message(text, kind='lot_status')
    @classmethod
    async def notify_call_seller(cls, marketplace: str, buyer_name: str, message_text: str, order_id: Optional[str]=None, product_name: Optional[str]=None) -> bool:
        safe_market = html.escape(str(marketplace).upper())
        safe_buyer = html.escape(str(buyer_name))
        safe_order = html.escape(str(order_id)) if order_id else None
        safe_prod = html.escape(str(product_name)) if product_name else None
        order_part = tr('\n🧾 <b>Заказ №:</b> <code>{safe_order}</code>', safe_order=safe_order) if safe_order else ''
        prod_part = tr('\n🛒 <b>Товар:</b> {safe_prod}', safe_prod=safe_prod) if safe_prod else ''
        escaped_msg = html.escape(str(message_text))
        text = tr('🚨🚨🚨 <b>ВЫЗОВ ПРОДАВЦА В ЧАТ!</b> 🚨🚨🚨\n\n🏪 <b>Площадка:</b> {safe_market}\n👤 <b>Покупатель:</b> {safe_buyer}{order_part}{prod_part}\n💬 <b>Сообщение покупателя:</b>\n<i>«{escaped_msg}»</i>\n\n⚡ <b>Покупатель запросил участие продавца! Перейдите в чат на {safe_market} для ответа клиенту.</b>', safe_market=safe_market, safe_buyer=safe_buyer, order_part=order_part, prod_part=prod_part, escaped_msg=escaped_msg)
        return await cls.send_message(text, topic=TOPIC_MESSAGES, kind='call_seller')
    @classmethod
    async def notify_circuit_breaker_tripped(cls, marketplace: str, order_id: str, product_name: str, selling_price: float, wholesale_cost: float, reason: str) -> bool:
        safe_market = html.escape(str(marketplace).upper())
        safe_order_id = html.escape(str(order_id))
        safe_prod = html.escape(str(product_name))
        safe_reason = html.escape(str(reason))
        text = tr('🛑 <b>ФИНАНСОВЫЙ ПРЕДОХРАНИТЕЛЬ: АВТОЗАКУПКА ЗАБЛОКИРОВАНА!</b> 🛑\n\n🏪 <b>Площадка:</b> {safe_market}\n🧾 <b>Заказ №:</b> <code>{safe_order_id}</code>\n🛒 <b>Товар:</b> {safe_prod}\n💵 <b>Цена продажи:</b> {selling_price:.2f} ₽\n📦 <b>Оптовая цена закупки:</b> {wholesale_cost:.2f} ₽\n⚠️ <b>Причина:</b> {safe_reason}\n\n🚨 <i>Автосписание средств остановлено во избежание финансового убытка. Проверьте товар вручную в панели управления!</i>', safe_market=safe_market, safe_order_id=safe_order_id, safe_prod=safe_prod, selling_price=selling_price, wholesale_cost=wholesale_cost, safe_reason=safe_reason)
        return await cls.send_message(text, topic=TOPIC_IMPORTANT, kind='delivery_stop')
    @classmethod
    async def notify_chat_message(cls, marketplace: str, buyer_name: str, messages: List[str], chat_url: Optional[str]=None, looking_title: Optional[str]=None, looking_url: Optional[str]=None, order_label: Optional[str]=None, is_purchase: bool=False) -> bool:
        safe_market = html.escape(MARKETPLACE_LABELS.get(marketplace, str(marketplace).upper()))
        who = tr('Продавец (ваша покупка)') if is_purchase else tr('Покупатель')
        lines = [tr('💬 <b>{safe_market}: новое сообщение</b>', safe_market=safe_market), '', f'👤 <b>{who}:</b> {html.escape(str(buyer_name))}']
        if looking_title:
            title = html.escape(looking_title[:300])
            link = f'<a href=\"{html.escape(looking_url, quote=True)}\">{title}</a>' if looking_url else title
            lines.append(tr('🛒 <b>Смотрит лот:</b> {link}', link=link))
        if order_label:
            lines.append(tr('🧾 <b>Заказ:</b> {order}', order=html.escape(order_label[:300])))
        lines.append('')
        body = '\n'.join((f'«{html.escape(m[:1000])}»' for m in messages[(-5):]))
        if len(messages) > 5:
            body = tr('…ещё {amount} раньше\n', amount=len(messages) - 5) + body
        lines.append(f'<i>{body}</i>')
        markup = {'inline_keyboard': [[{'text': tr('Открыть чат'), 'url': chat_url}]]} if chat_url else None
        return await cls.send_message('\n'.join(lines), topic=TOPIC_MESSAGES, reply_markup=markup, kind='chat_message')