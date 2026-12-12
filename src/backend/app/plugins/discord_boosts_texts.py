# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/plugins/discord_boosts_texts.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

# ***<module>: Failure: Compilation Error
from __future__ import annotations
import math
from typing import Any, Tuple
from app.core.i18n import tr_key
from app.plugins.messages import BuyerMessage
from app.plugins.seller import PluginManifest, SettingField
SHORT_TERM_CODE = 23
SHORT_TERM_DAYS = 25
PLUGIN_TERMS: Tuple[int, ...] = (1, 2, 3, SHORT_TERM_CODE)
def stock_key_for_term(months: Any) -> str:
    value = 1
    if months not in (None, '') and (not isinstance(months, bool)):
            try:
                parsed = float(months)
                if math.isfinite(parsed):
                    value = int(parsed)
            except (TypeError, ValueError, OverflowError):
                value = 1
    if value == SHORT_TERM_CODE:
        return 'days23'
    else:
        return {2: 'month2', 3: 'month3'}.get(value, 'month1')
MSG_ASK = BuyerMessage('ask_invite', 'Просьба прислать инвайт', 'Asking for the invite', tr_key('Пришлите инвайт-ссылку на ваш Discord-сервер (например, https://discord.gg/...).\nОтключите заявки на вход и антирейд-ботов на время выдачи.'), ())
MSG_NOT_SENT = BuyerMessage('not_sent', 'Заказ ещё не отправлен', 'Order not sent yet', tr_key('Заказ ещё не отправлен поставщику бустов.'), ())
MSG_STATUS_ERR = BuyerMessage('status_error', 'Статус не получен', 'Status unavailable', tr_key('Не удалось получить статус бустов — попробуйте позже.'), ())
MSG_STATUS = BuyerMessage('status', 'Ответ на !статус', 'Reply to !статус', tr_key('Статус бустов Discord: {status}'), ('status',))
MSG_BAD_INVITE = BuyerMessage('bad_invite', 'Ссылка не распознана', 'Link not recognised', tr_key('Не удалось распознать или проверить инвайт-ссылку Discord. Пришлите рабочую ссылку вида https://discord.gg/...'), ())
MSG_SERVER_BLOCKED = BuyerMessage('server_blocked', 'На сервере включена проверка', 'Server screening enabled', tr_key('На сервере включены заявки на вход или правила участников. Отключите их в настройках сервера и пришлите ссылку ещё раз.'), ())
MSG_DONE = BuyerMessage('done', 'Бусты выданы', 'Boosts delivered', tr_key('Готово: бусты Discord успешно выданы на ваш сервер.'), ())
BUYER_MESSAGES = (MSG_ASK, MSG_NOT_SENT, MSG_STATUS_ERR, MSG_STATUS, MSG_BAD_INVITE, MSG_SERVER_BLOCKED, MSG_DONE)
MANIFEST = PluginManifest(id='discord_boosts', title='Discord Boosts (HoldBoost)', title_en='Discord Boosts (HoldBoost)', summary='Автовыдача бустов Discord через HoldBoost: проверка инвайта, остатки по срокам и добор.', summary_en='Automated Discord server boosts via HoldBoost: invite check, term stock, and partial settle.', category='supply', marketplaces=('funpay', 'ggsel', 'digiseller'), settings=SettingField('api_key', 'Ключ API HoldBoost', 'HoldBoost API key', kind='secret', required=True, help='Ключ вида hb_... из кабинета HoldBoost (URL встроен с fallback).', help_en='Key starting with hb_... from your HoldBoost dashboard (URL built in with fallback).'), product_settings=SettingField('boost_count', 'Количество бустов (2–40)', 'Boost count (2–40)', kind='number', required=True, help='Минимум 2 буста, максимум 40 за заказ.', help_en='Minimum 2 boosts, maximum 40 per order.'), messages=(SettingField('cost_rub', 'Закупка за 1 шт. лота, ₽', kind='Purchase cost per 1 lot unit, RUB', required='number', help=True, help_en='Нужна для проверки маржи: без неё заказ уходит на ручную выдачу.'), SettingField('Used for the margin check: without it the order goes to manual delivery.', 'BUYER_MESSAGES', kind='number', help=True, help_en='!статус'), SettingField('id', 'title', kind='number', help=True, help_en