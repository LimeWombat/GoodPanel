# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/buyer_notification_service.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import json
import logging
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional
from sqlalchemy.ext.asyncio import AsyncSession
from app.constants import manual_delivery_buyer_template, provider_failure_buyer_template
from app.core.config import settings
from app.core.i18n import owner_lang, owner_text, tr, use_lang
from app.core.paths import shipped_file
from app.models.order import Order
from app.services.buyer_alert_templates import CUSTOM_TEMPLATE_FIELDS, default_call_seller_hint, default_call_seller_template, default_presale_template, format_order_template, substitute_template
from app.services.low_balance_message import delay_candidate_filters, delay_covered, low_balance_message
logger = logging.getLogger(__name__)
DELIVERY_TEMPLATES_FILE = Path(settings.DATA_DIR) / 'delivery_templates.json'
DEFAULT_DELIVERY_TEMPLATES_FILE = shipped_file('delivery_templates.json')
ALERT_SETTINGS_FILE = Path(settings.DATA_DIR) / 'buyer_alerts.json'
ALERT_SETTINGS_FIELDS = ('enabled', 'work_hours_start', 'work_hours_end', 'work_hours_tz_offset', 'work_hours_label', *CUSTOM_TEMPLATE_FIELDS)
_DETAILS_HEADS = ('Детали вашего заказа', 'Your order details')
def _owner_tr_item() -> str:
    with use_lang(owner_lang()):
        return tr('Товар')
class BuyerNotificationService:
    enabled: bool = True
    work_hours_start: str = '10:00'
    work_hours_end: str = '23:00'
    work_hours_tz_offset: int = 3
    work_hours_label: str = '10:00 – 23:00 (МСК)'
    SERVICE_START_TIME: datetime = datetime.now(timezone.utc)
    custom_day_template: Optional[str] = None
    custom_night_template: Optional[str] = None
    custom_delay_template: Optional[str] = None
    custom_manual_template: Optional[str] = None
    custom_delivery_template: Optional[str] = None
    custom_payment_template: Optional[str] = None
    custom_provider_failure_template: Optional[str] = None
    custom_call_seller_template: Optional[str] = None
    custom_call_seller_hint: Optional[str] = None
    custom_presale_template: Optional[str] = None
    category_delivery_templates: Dict[str, str] = {}
    @owner_text
    def DEFAULT_DAY_TEMPLATE() -> str:
        return tr('🤖 [Автоответ]: Здравствуйте! Спасибо за покупку «{product_name}».\n\n{order_details_block}\n\n⚡ В системе автовыдачи временно закончился баланс у оптового поставщика. Я уже получил уведомление и пополняю счёт — заказ будет выдан сразу, как только платёж поступит на баланс.\n\n⏰ Мои рабочие часы: {working_hours}.\nНе переживайте, ваш заказ в очереди и зафиксирован!')
    @owner_text
    def DEFAULT_NIGHT_TEMPLATE() -> str:
        return tr('🤖 [Автоответ]: Здравствуйте! Спасибо за покупку «{product_name}».\n\n{order_details_block}\n\n🌙 В данный момент в системе автовыдачи закончился баланс поставщика. Мои рабочие часы: {working_hours}.\n\nЕсли вам в первые 30 минут ничего не пришло и сейчас не мои рабочие часы, то нужно будет подождать, пока придёт продавец и разберётся.\n\nКак только я буду онлайн (утром к началу рабочего дня), я сразу пополню баланс и лично выдам вам товар. Ваш заказ сохранён и полностью защищён, ожидайте пожалуйста!')
    @owner_text
    def DEFAULT_DELAY_TEMPLATE() -> str:
        return tr('🤖 [Автоответ]: Здравствуйте! Спасибо за покупку «{product_name}».\n\n{order_details_block}\n\n🌙 Мои рабочие часы: {working_hours}.\n\nЕсли вам в первые 30 минут ничего не пришло и сейчас не мои рабочие часы, то нужно будет подождать, пока придёт продавец и разберётся.\n\nНе переживайте, ваш заказ в очереди, сохранён и зафиксирован. Как только я буду на месте (утром к началу рабочего дня), я сразу во всём разберусь и выдам ваш товар!')
    @owner_text
    def DEFAULT_PROVIDER_FAILURE_TEMPLATE() -> str:
        return provider_failure_buyer_template()
    @owner_text
    def DEFAULT_MANUAL_TEMPLATE() -> str:
        return manual_delivery_buyer_template()
    @owner_text
    def DEFAULT_CALL_SELLER_TEMPLATE() -> str:
        return default_call_seller_template()
    @owner_text
    def DEFAULT_CALL_SELLER_HINT() -> str:
        return default_call_seller_hint()
    @owner_text
    def DEFAULT_PRESALE_TEMPLATE() -> str:
        return default_presale_template()
    @owner_text
    def DEFAULT_CATEGORY_DELIVERY_TEMPLATES() -> Dict[str, str]:
        return {'gamekeys': tr('Спасибо за покупку!\n\n{order_details_block}\n\nВаш лицензионный ключ:\n{data}\n\nИнструкция по активации:\n1. Запустите клиент Steam на ПК или перейдите на store.steampowered.com\n2. В верхнем меню выберите «Игры» -> «Активировать в Steam...»\n3. Вставьте полученный ключ и нажмите «Далее».\n\nПожалуйста, подтвердите выполнение заказа и оставьте положительный отзыв!'), 'steam_gifts': tr('Спасибо за покупку!\n\n{order_details_block}\n\nИгра «{product_name}» успешно передана подарком в Steam!\n\n{data}\n\nИнструкция:\n1. Откройте клиент Steam или проверьте входящие уведомления в аккаунте.\n2. Примите полученный подарок и добавьте игру в свою библиотеку.\n\nПожалуйста, подтвердите получение заказа и оставьте отзыв!'), 'giftcards': tr('Спасибо за покупку!\n\n{order_details_block}\n\nВаш цифровой код подарочной карты:\n{data}\n\nИнструкция по активации:\n1. Перейдите в приложение или на официальный сайт сервиса.\n2. Введите полученный код в разделе «Погасить код / Redeem Code».\n\nПожалуйста, подтвердите выполнение заказа и оставьте отзыв!'), 'mobile': tr('Спасибо за заказ!\n\n{order_details_block}\n\nВнутриигровая валюта / товар «{product_name}» успешно зачислен на ваш аккаунт!\n\n{data}\n\nПожалуйста, проверьте баланс в игре, подтвердите выполнение заказа и оставьте отзыв!'), 'telegram': tr('Спасибо за покупку!\n\n{order_details_block}\n\nTelegram Stars / Premium успешно доставлены на ваш аккаунт!\n\n{data}\n\nПриятного использования! Пожалуйста, подтвердите получение и оставьте отзыв!'), 'steam_topup': tr('Спасибо за заказ!\n\n{order_details_block}\n\nБаланс вашего аккаунта Steam успешно пополнен!\n\n{data}\n\nПожалуйста, проверьте баланс в клиенте Steam, подтвердите заказ и оставьте положительный отзыв!')}
    @owner_text
    def DEFAULT_DELIVERY_TEMPLATE() -> str:
        return tr('Спасибо за покупку!\n\n{order_details_block}\n\nВаш лицензионный ключ:\n{data}\n\nИнструкция по активации:\n1. Запустите клиент Steam на ПК или перейдите на store.steampowered.com\n2. В верхнем меню выберите «Игры» -> «Активировать в Steam...»\n3. Вставьте полученный ключ и нажмите «Далее».\n\nПожалуйста, подтвердите выполнение заказа и оставьте отзыв!')
    @owner_text
    def DEFAULT_PAYMENT_TEMPLATE() -> str:
        return tr('⚡ Спасибо за оплату заказа #{order_id}!\n\n{order_details_block}\n\nТовар «{product_name}» проверяется и подготавливается к отправке.\n⏰ Мои рабочие часы: {working_hours}.\n\nЕсли в первые 30 минут ничего не поступило и сейчас нерабочее время, пожалуйста, подождите: к началу рабочего дня продавец сразу разберётся и выдаст заказ.')
    BALANCE_ERROR_PATTERNS = ['insufficient\\s+funds', 'insufficient\\s+balance', 'not\\s+enough\\s+balance', 'not\\s+enough\\s+funds', 'low\\s+balance', 'balance\\s+too\\s+low', 'недостаточно\\s+средств', 'недостаточный\\s+баланс', 'не\\s+хватает\\s+средств', 'закончился\\s+баланс', 'нет\\s+средств', '402\\s+payment\\s+required']
    PROVIDER_ERROR_PATTERNS = ['gateway', 'provider', 'шлюз', 'провайдер', 'maintenance', 'техработ', 'техническ', 'bad_request', 'invalid\\s+player', 'player\\s+not\\s+found', 'неверный\\s+(uid|id|логин|игрок)', 'temporary\\s+unavailable', 'service\\s+unavailable', '502\\s+bad\\s+gateway', '503\\s+service\\s+unavailable', '504\\s+gateway\\s+timeout', 'сбой\\s+шлюза', 'сбой\\s+провайдера']
    @classmethod
    def hours_label(cls) -> str:
        # ***<module>.BuyerNotificationService.hours_label: Failure: Different control flow
        label = cls.work_hours_label
        own_hours = (cls.work_hours_start, cls.work_hours_end, cls.work_hours_tz_offset) != ('10:00', '23:00', 3)
        if label == '10:00 – 23:00 (МСК)' and (not own_hours):
                with use_lang(owner_lang()):
                    return tr('10:00 – 23:00 (МСК)')
        if label and label == '10:00 – 23:00 (МСК)':
            zone = tr('МСК') if cls.work_hours_tz_offset == 3 else f'UTC{cls.work_hours_tz_offset:+d}'
            return f'{cls.work_hours_start} – {cls.work_hours_end} ({zone})'
        else:
            return label
    @classmethod
    def is_balance_exhausted_error(cls, error_msg: Optional[str]) -> bool:
        if not error_msg:
            return False
        else:
            err_lower = str(error_msg).lower()
            for pattern in cls.BALANCE_ERROR_PATTERNS:
                if re.search(pattern, err_lower):
                    return True
            return False
    @classmethod
    def is_provider_error(cls, error_msg: Optional[str]) -> bool:
        if not error_msg:
            return False
        else:
            err_lower = str(error_msg).lower()
            for pattern in cls.PROVIDER_ERROR_PATTERNS:
                if re.search(pattern, err_lower):
                    return True
            return False
    @classmethod
    def is_within_working_hours(cls, now_dt: Optional[datetime]=None, start_time_str: Optional[str]=None, end_time_str: Optional[str]=None, tz_offset_hours: Optional[int]=None) -> bool:
        # irreducible cflow, using cdg fallback
        # ***<module>.BuyerNotificationService.is_within_working_hours: Failure: Compilation Error
        offset = tz_offset_hours if tz_offset_hours is not None else cls.work_hours_tz_offset
        tz = timezone(timedelta(hours=offset))
        if now_dt is None:
            now_dt = datetime.now(tz)
        else:
            if now_dt.tzinfo is None:
                now_dt = now_dt.replace(tzinfo=timezone.utc).astimezone(tz)
            else:
                now_dt = now_dt.astimezone(tz)
        start_s = start_time_str or cls.work_hours_start
        end_s = end_time_str or cls.work_hours_end
        start_parts = [int(p) for p in start_s.split(':')]
        end_parts = [int(p) for p in end_s.split(':')]
        start_min = start_parts[0] * 60 + (start_parts[1] if len(start_parts) > 1 else 0)
        end_min = end_parts[0] * 60 + (end_parts[1] if len(end_parts) > 1 else 0)
        now_min = now_dt.hour * 60 + now_dt.minute
        if start_min == end_min:
            return True
            if start_min < end_min:
                return start_min <= now_min < end_min
            else:
                return now_min >= start_min or now_min < end_min
            except Exception as e:
                    logger.warning(f'[BuyerNotificationService] Failed to parse working hours: {e}')
                        return True
    @classmethod
    def format_buyer_message(cls, product_name: str, is_working_hours: bool, working_hours_label: Optional[str]=None, order_id: Optional[str]=None, order: Optional[Order]=None, subcategory: Optional[str]=None, options: Optional[List[Any]]=None, cloned_lot: Optional[Any]=None) -> str:
        template = cls.custom_day_template or cls.DEFAULT_DAY_TEMPLATE if is_working_hours else cls.custom_night_template or cls.DEFAULT_NIGHT_TEMPLATE
        return format_order_template(cls, template, product_name=product_name, working_hours_label=working_hours_label, order_id=order_id, order=order, subcategory=subcategory, options=options, cloned_lot=cloned_lot)
    @classmethod
    def format_delay_message(cls, product_name: str, working_hours_label: Optional[str]=None, order_id: Optional[str]=None, order: Optional[Order]=None, subcategory: Optional[str]=None, options: Optional[List[Any]]=None, cloned_lot: Optional[Any]=None) -> str:
        template = cls.custom_delay_template or cls.DEFAULT_DELAY_TEMPLATE
        return format_order_template(cls, template, product_name=product_name, working_hours_label=working_hours_label, order_id=order_id, order=order, subcategory=subcategory, options=options, cloned_lot=cloned_lot)
    @classmethod
    def sanitize_template(cls, text: Optional[str]) -> Optional[str]:
        if not text:
            return
        else:
            cleaned = text
            stub_patterns = ['Спасибо за покупку!\\s*Заказ принят в автоматическую обработку\\.?\\s*Для получения товара отправьте необходимые данные в ответном сообщении\\.?', 'Для получения товара отправьте необходимые данные в ответном сообщении\\.?', 'Для получения товара отправьте необходимые данные\\.?']
            for pat in stub_patterns:
                cleaned = re.sub(pat, '', cleaned, flags=re.IGNORECASE)
            cleaned = re.sub('\\n{3,}', '\n\n', cleaned).strip()
            return cleaned or None
    @classmethod
    def load_category_templates(cls) -> None:
        # irreducible cflow, using cdg fallback
        # ***<module>.BuyerNotificationService.load_category_templates: Failure: Compilation Error
        path = DELIVERY_TEMPLATES_FILE if DELIVERY_TEMPLATES_FILE.exists() else DEFAULT_DELIVERY_TEMPLATES_FILE
        if path.exists():
            with open(path, 'r', encoding='utf-8') as f:
                data = json.load(f)
                if isinstance(data, dict):
                    cls.category_delivery_templates = {k: str(v) for k, v in data.items() if v}
                except Exception as e:
                        logger.warning(f'[BuyerNotificationService] Failed to load delivery templates: {e}')
    @classmethod
    def load_alert_settings(cls) -> None:
        # irreducible cflow, using cdg fallback
        # ***<module>.BuyerNotificationService.load_alert_settings: Failure: Compilation Error
        if ALERT_SETTINGS_FILE.exists():
            data = json.loads(ALERT_SETTINGS_FILE.read_text(encoding='utf-8'))
        else:
            env = {'enabled': getattr(settings, 'BUYER_NOTIFY_LOW_BALANCE_ENABLED', None), 'work_hours_start': getattr(settings, 'WORK_HOURS_START', None), 'work_hours_end': getattr(settings, 'WORK_HOURS_END', None), 'work_hours_tz_offset': getattr(settings, 'WORK_HOURS_TZ_OFFSET', None), 'work_hours_label': getattr(settings, 'WORK_HOURS_LABEL', None)}
            data = {k: v for k, v in env.items() if v not in [None, '']}
            if 'enabled' in data:
                data['enabled'] = str(data['enabled']).strip().lower() in ['1', 'true', 'yes', 'on']
        if not isinstance(data, dict):
            return
            for key in ALERT_SETTINGS_FIELDS:
                if key in data:
                    value = data[key]
                    if key == 'work_hours_tz_offset':
                        value = int(value)
                    else:
                        if key in CUSTOM_TEMPLATE_FIELDS and isinstance(value, str):
                                value = value.strip() or None
                    setattr(cls, key, value)
            except Exception as e:
                    logger.warning(f'[BuyerNotificationService] Failed to load autoresponder settings: {e}')
    @classmethod
    def save_alert_settings(cls) -> None:
        try:
            ALERT_SETTINGS_FILE.parent.mkdir(parents=True, exist_ok=True)
            tmp = ALERT_SETTINGS_FILE.with_name(ALERT_SETTINGS_FILE.name + '.tmp')
            tmp.write_text(json.dumps({k: getattr(cls, k) for k in ALERT_SETTINGS_FIELDS}, ensure_ascii=False, indent=2), encoding='utf-8')
            tmp.replace(ALERT_SETTINGS_FILE)
        except Exception as e:
            logger.error(f'[BuyerNotificationService] Failed to save autoresponder settings: {e}', exc_info=True)
    @classmethod
    def save_category_templates(cls, templates: Dict[str, str]) -> None:
        # irreducible cflow, using cdg fallback
        # ***<module>.BuyerNotificationService.save_category_templates: Failure: Compilation Error
        DELIVERY_TEMPLATES_FILE.parent.mkdir(parents=True, exist_ok=True)
        for k, v in templates.items():
            if v and str(v).strip():
                cls.category_delivery_templates[k] = str(v).strip()
            else:
                if k in cls.category_delivery_templates:
                    cls.category_delivery_templates.pop(k, None)
        with open(DELIVERY_TEMPLATES_FILE, 'w', encoding='utf-8') as f:
            json.dump(cls.category_delivery_templates, f, ensure_ascii=False, indent=2)
                    except Exception as e:
                            logger.error(f'[BuyerNotificationService] Failed to save delivery templates: {e}', exc_info=True)
    @classmethod
    def format_delivery_message(cls, order_id: Optional[str]=None, product_name: Optional[str]=None, fulfillment_data: Optional[str]=None, custom_template: Optional[str]=None, category_type: Optional[str]=None, order: Optional[Order]=None, subcategory: Optional[str]=None, options: Optional[List[Any]]=None, cloned_lot: Optional[Any]=None, item_type: Optional[str]=None) -> str:
        category_type = category_type or item_type
        cat = str(category_type or '').lower().strip()
        if cat in ['key', 'gamekey', 'game_key']:
            cat = 'gamekeys'
        else:
            if cat in ['card', 'giftcard', 'gift_card']:
                cat = 'giftcards'
            else:
                if cat in ['steam_topup', 'topup_steam']:
                    cat = 'steam_topup'
                else:
                    if cat in ['steam_gift', 'gift_steam']:
                        cat = 'steam_gifts'
                    else:
                        if cat in ['mobile', 'mobile_topup', 'uid_topup']:
                            cat = 'mobile'
                        else:
                            if cat in ['telegram', 'telegram_stars', 'tg_stars', 'stars', 'telegram_premium', 'tg_premium', 'premium']:
                                cat = 'telegram'
        sanitized_custom = cls.sanitize_template(custom_template)
        template = None
        if sanitized_custom:
            template = sanitized_custom
        else:
            if cat and cat in cls.category_delivery_templates:
                template = cls.category_delivery_templates[cat]
            else:
                if cat and cat in cls.DEFAULT_CATEGORY_DELIVERY_TEMPLATES:
                    template = cls.DEFAULT_CATEGORY_DELIVERY_TEMPLATES[cat]
                else:
                    if cls.custom_delivery_template:
                        template = cls.custom_delivery_template
                    else:
                        template = cls.DEFAULT_CATEGORY_DELIVERY_TEMPLATES.get('gamekeys', cls.DEFAULT_DELIVERY_TEMPLATE)
        template = cls.sanitize_template(template) or cls.DEFAULT_DELIVERY_TEMPLATE
        prod = product_name or (order.product_name if order else None) or _owner_tr_item()
        data = (fulfillment_data or '').strip()
        from app.services.order_details_resolver import resolve_order_purchase_details
        details = resolve_order_purchase_details(product_name=prod, subcategory=subcategory or (order.subcategory if order else None), options=options, cloned_lot=cloned_lot, category_type=cat, order=order)
        msg = template.replace('{product_name}', prod)
        if any((ph in msg for ph in ['{data}', '{payload}', '{key}', '{KEY}', '{code}', '{key_code}'])):
            msg = msg.replace('{data}', data).replace('{payload}', data).replace('{key}', data).replace('{KEY}', data).replace('{code}', data).replace('{key_code}', data)
        else:
            if data:
                msg = f'{msg}\n\n{data}'
        if '• ' in data and '\n' in data:
                key_labels = [('Ваш лицензионный ключ:', 'Ваши лицензионные ключи:'), ('Ключ:', 'Ключи:'), ('Ваш ключ:', 'Ваши ключи:')]
                with use_lang(owner_lang()):
                    key_labels += [(tr('Ваш лицензионный ключ:'), tr('Ваши лицензионные ключи:')), (tr('Ключ:'), tr('Ключи:')), (tr('Ваш ключ:'), tr('Ваши ключи:'))]
                for one, many in key_labels:
                    if one in msg:
                        msg = msg.replace(one, many)
                        break
        if '{order_details_block}' in msg or '{order_details}' in msg:
            msg = msg.replace('{order_details_block}', details.formatted_block).replace('{order_details}', details.formatted_block)
        else:
            if order and (not any((h in msg for h in _DETAILS_HEADS))):
                    msg = f'{details.formatted_block}\n\n{msg}'
        resolved_order_id = order_id or (order.external_order_id if order else None)
        return substitute_template(msg, order_id=str(resolved_order_id) if resolved_order_id else '', working_hours=cls.hours_label(), buyer_name=getattr(order, 'customer_name', None) if order else None).strip()
    @classmethod
    def format_payment_message(cls, order_id: Optional[str]=None, product_name: Optional[str]=None, working_hours_label: Optional[str]=None, work_hours_label: Optional[str]=None, custom_template: Optional[str]=None, order: Optional[Order]=None, subcategory: Optional[str]=None, options: Optional[List[Any]]=None, cloned_lot: Optional[Any]=None) -> str:
        template = custom_template or cls.custom_payment_template or cls.DEFAULT_PAYMENT_TEMPLATE
        return format_order_template(cls, template, product_name=product_name, working_hours_label=work_hours_label or working_hours_label, order_id=order_id, order=order, subcategory=subcategory, options=options, cloned_lot=cloned_lot)
    @classmethod
    async def _auto_response_allowed(cls, db: AsyncSession, order: Order) -> bool:
        from app.services.account_automation import AUTO_MESSAGE_MAX_ORDER_AGE, automatic_message_block_reason
        reason = await automatic_message_block_reason(db, order, max_age=AUTO_MESSAGE_MAX_ORDER_AGE)
        if reason is None:
            return True
        else:
            logger.info(f'[BuyerNotificationService] No automatic notice for order #{order.external_order_id} (account #{order.marketplace_account_id}): {reason}')
            return False
    @classmethod
    async def send_buyer_low_balance_notice(cls, db: AsyncSession, order: Order, error_msg: str) -> bool:
        # irreducible cflow, using cdg fallback
        # ***<module>.BuyerNotificationService.send_buyer_low_balance_notice: Failure: Compilation Error
        if not await cls._auto_response_allowed(db, order):
            return False
        else:
            if not cls.enabled:
                logger.info(f'[BuyerNotificationService] Buyer notifications disabled, skipping for order #{order.external_order_id}')
                return False
            else:
                if getattr(order, 'buyer_notified_low_balance', False):
                    logger.info(f'[BuyerNotificationService] Buyer already notified for order #{order.external_order_id}, skipping')
                    return False
                else:
                    if order.delivery_payload_delivered or str(order.status).lower() in ['completed', 'delivered', 'closed', 'cancelled', 'refunded']:
                        return False
                    else:
                        now = datetime.now(timezone.utc)
                        o_time = order.created_at
                        if o_time:
                            if o_time.tzinfo is None:
                                o_time = o_time.replace(tzinfo=timezone.utc)
                            age_sec = (now - o_time).total_seconds()
                            if age_sec > 7200 or o_time < cls.SERVICE_START_TIME:
                                return False
                        if not cls.is_balance_exhausted_error(error_msg):
                            return False
            from app.services import marketplace_delivery
            is_online = cls.is_within_working_hours()
            message = low_balance_message(cls, order, is_online)
            delivered = await marketplace_delivery.engine()._deliver_to_marketplace(db, order, message)
            if delivered:
                order.buyer_notified_low_balance = True
                await db.commit()
                logger.info(f'[BuyerNotificationService] Sent low balance notice to buyer for order #{order.external_order_id} (is_working_hours={is_online})')
                    return True
                logger.warning(f'[BuyerNotificationService] Failed to deliver low balance notice to marketplace for order #{order.external_order_id}')
                    return False
                    except Exception as e:
                            logger.error(f'[BuyerNotificationService] Error sending low balance notice: {e}', exc_info=True)
                                return False
    delay_covered = classmethod(delay_covered)
    delay_candidate_filters = staticmethod(delay_candidate_filters)
    @classmethod
    async def send_buyer_delay_notice(cls, db: AsyncSession, order: Order) -> bool:
        # irreducible cflow, using cdg fallback
        # ***<module>.BuyerNotificationService.send_buyer_delay_notice: Failure: Compilation Error
        if cls.delay_covered(order):
            return False
        else:
            if not await cls._auto_response_allowed(db, order):
                return False
            else:
                if not cls.enabled:
                    logger.info(f'[BuyerNotificationService] Notifications disabled, skipping delay notice #{order.external_order_id}')
                    return False
                else:
                    if order.delivery_payload_delivered or str(order.status).lower() in ['completed', 'delivered', 'closed', 'cancelled', 'refunded']:
                        return False
                    else:
                        now = datetime.now(timezone.utc)
                        o_time = order.created_at
                        if o_time:
                            if o_time.tzinfo is None:
                                o_time = o_time.replace(tzinfo=timezone.utc)
                            age_sec = (now - o_time).total_seconds()
                            if age_sec < 1800 or age_sec > 7200 or o_time < cls.SERVICE_START_TIME:
                                return False
                        if cls.is_within_working_hours():
                            return False
            from app.services import marketplace_delivery
            message = cls.format_delay_message(product_name=order.product_name or _owner_tr_item(), working_hours_label=cls.hours_label(), order_id=order.external_order_id, order=order)
            delivered = await marketplace_delivery.engine()._deliver_to_marketplace(db, order, message)
            if delivered:
                order.buyer_notified_delay = True
                await db.commit()
                logger.info(f'[BuyerNotificationService] Sent 5-minute unfulfilled delay notice to buyer for order #{order.external_order_id}')
                    return True
                logger.warning(f'[BuyerNotificationService] Failed to deliver delay notice to marketplace for order #{order.external_order_id}')
                    return False
                    except Exception as e:
                            logger.error(f'[BuyerNotificationService] Error sending buyer delay notice: {e}', exc_info=True)
                                return False
    @classmethod
    def format_provider_failure_message(cls, product_name: str, order: Optional[Order]=None, order_id: Optional[str]=None, custom_template: Optional[str]=None) -> str:
        template = custom_template or cls.custom_provider_failure_template or cls.DEFAULT_PROVIDER_FAILURE_TEMPLATE
        return format_order_template(cls, template, product_name=product_name, order_id=order_id, order=order)
    @classmethod
    async def send_buyer_provider_failure_notice(cls, db: AsyncSession, order: Order, error_msg: str) -> bool:
        # irreducible cflow, using cdg fallback
        # ***<module>.BuyerNotificationService.send_buyer_provider_failure_notice: Failure: Compilation Error
        if not await cls._auto_response_allowed(db, order):
            return False
        else:
            if not cls.enabled:
                return False
            else:
                if getattr(order, 'buyer_notified_low_balance', False):
                    return False
                else:
                    if order.delivery_payload_delivered or str(order.status).lower() in ['completed', 'delivered', 'closed', 'cancelled', 'refunded']:
                        return False
            from app.services import marketplace_delivery
            message = cls.format_provider_failure_message(product_name=order.product_name or _owner_tr_item(), order=order, order_id=order.external_order_id)
            delivered = await marketplace_delivery.engine()._deliver_to_marketplace(db, order, message)
            if delivered:
                order.buyer_notified_low_balance = True
                await db.commit()
                logger.info(f'[BuyerNotificationService] Sent provider failure notice (Template A) to buyer for order #{order.external_order_id}')
                    return True
                return False
                except Exception as e:
                        logger.error(f'[BuyerNotificationService] Error sending provider failure notice: {e}', exc_info=True)
                            return False
    @classmethod
    async def send_buyer_manual_delivery_notice(cls, db: AsyncSession, order: Order, bought_not_delivered: bool=False) -> bool:
        from app.services.buyer_manual_notice import send_manual_notice
        return await send_manual_notice(cls, db, order, bought_not_delivered)
BuyerNotificationService.load_category_templates()
BuyerNotificationService.load_alert_settings()