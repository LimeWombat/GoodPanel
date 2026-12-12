# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/plugins/steam_rent_texts.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from __future__ import annotations
from datetime import datetime
from app.core.i18n import tr, tr_key
from app.plugins.messages import BuyerMessage
from app.services import steam_rent_store as store
def left_text(ends_at: datetime, now: datetime) -> str:
    minutes = max(0, int((store.aware(ends_at) - now).total_seconds() // 60))
    return tr('{hours} ч {minutes} мин', hours=minutes // 60, minutes=minutes % 60)
def _m(key: str, label: str, label_en: str, default: str, *vars: str, optional: tuple=()) -> BuyerMessage:
    return BuyerMessage(key, label, label_en, default, tuple(vars), tuple(optional))
MSG_HEAD = _m('head', 'Выдача: заголовок', 'Delivery: heading', tr_key('Аренда аккаунта Steam «{title}»'), 'title')
MSG_LOGIN = _m('login', 'Выдача: логин', 'Delivery: login', tr_key('Логин: {login}'), 'login')
MSG_PASSWORD = _m('password', 'Выдача: пароль', 'Delivery: password', tr_key('Пароль: {password}'), 'password')
MSG_TIME = _m('time', 'Выдача: срок', 'Delivery: rent time', tr_key('Время: {hours} ч, до {end} (МСК)'), 'hours', 'end')
MSG_INSTR = _m('instructions', 'Выдача: инструкция (без .maFile)', 'Delivery: instructions (no .maFile)', tr_key('Войдите в Steam с этими данными. Не меняйте пароль, почту и настройки защиты — это нарушает условия аренды. Если Steam попросит код Steam Guard, напишите в этот чат — продавец пришлёт его. Когда время выйдет, продавец сменит доступ к аккаунту.'))
MSG_INSTR_AUTO = _m('instructions_auto', 'Выдача: инструкция (есть .maFile)', 'Delivery: instructions (with .maFile)', tr_key('Войдите в Steam с этими данными. Не меняйте пароль, почту и настройки защиты — это нарушает условия аренды. Если Steam попросит код Steam Guard, напишите в этот чат !код — код придёт автоматически. Когда время выйдет, доступ вернётся автоматически: Steam выйдет на всех устройствах, пароль сменится.'))
MSG_CMDS_AUTO = _m('commands_auto', 'Выдача: команды (есть .maFile)', 'Delivery: commands (with .maFile)', tr_key('Команды: !код — код Steam Guard, !время — сколько осталось, !продлить — как продлить, !наличие — свободные аккаунты.'))
MSG_CMDS = _m('commands', 'Выдача: команды (без .maFile)', 'Delivery: commands (no .maFile)', tr_key('Команды: !время — сколько осталось, !продлить — как продлить, !наличие — свободные аккаунты.'))
MSG_EXTENDED = _m('extended', 'Аренда продлена', 'Rent extended', tr_key('Аренда продлена на {hours} ч — теперь до {end} (МСК). Аккаунт и пароль те же.'), 'hours', 'end')
MSG_NONE_REFUND = _m('none_free_refund', 'Нет свободных — возврат', 'None free — refund', tr_key('Сейчас свободных аккаунтов нет — продавец вернёт деньги. Извините!'))
MSG_NONE_WAIT = _m('none_free_wait', 'Нет свободных — ожидание', 'None free — wait', tr_key('Сейчас свободных аккаунтов нет — продавец выдаст доступ, как только аккаунт освободится.'))
MSG_CODE_OVER = _m('code_over', '!код после конца аренды', '!код after the rent', tr_key('Аренда закончилась — коды Steam Guard больше не выдаются.'))
MSG_NO_RENT = _m('no_rent', 'Нет аренды по заказу', 'No rent for the order', tr_key('По этому заказу аренды нет.'))
MSG_NO_MAFILE = _m('no_mafile', '!код без .maFile', '!код without .maFile', tr_key('У этого аккаунта не загружен .maFile — запросите код у продавца в этом чате.'))
MSG_CODE_ERROR = _m('code_error', 'Код не получился', 'Code failed', tr_key('Не удалось сгенерировать код Steam Guard — напишите продавцу в этом чате.'))
MSG_CODE_LIMIT = _m('code_limit', 'Лимит кодов', 'Code limit reached', tr_key('Достигнут лимит кодов Steam Guard на эту аренду ({limit}). Напишите продавцу.'), 'limit')
MSG_CODE = _m('code', 'Код Steam Guard', 'Steam Guard code', tr_key('Код Steam Guard: {code}'), 'code')
MSG_STOCK = _m('stock', 'Ответ на !наличие', 'Reply to !наличие', tr_key('Свободных аккаунтов: {count}'), 'count')
MSG_EXTEND_HOW = _m('extend_how', '!продлить: как продлить', '!продлить: how to extend', tr_key('Чтобы продлить, оплатите этот лот ещё раз на нужное время — оно добавится к текущей аренде на том же аккаунте.'))
MSG_EXTEND_OFF = _m('extend_off', '!продлить: продление выключено', '!продлить: extension off', tr_key('Продавец не продлевает аренду: когда время выйдет, оформите новый заказ.'))
MSG_TIME_OVER = _m('time_over', '!время после конца', '!время after the rent', tr_key('Аренда закончилась {end} (МСК).'), 'end')
MSG_TIME_LEFT = _m('time_left', 'Ответ на !время', 'Reply to !время', tr_key('Осталось {left} — до {end} (МСК).'), 'left', 'end')
MSG_REFUNDED = _m('refunded', 'Заказ возвращён', 'Order refunded', tr_key('Заказ #{order} возвращён — аренда прервана.'), optional=('order',))
MSG_ENDED = _m('ended', 'Аренда закончилась', 'Rent is over', tr_key('Аренда по заказу #{order} закончилась — спасибо! Доступ к аккаунту сейчас будет сменён.'), optional=('order',))
MSG_WARN = _m('warn', 'Предупреждение за 10 мин', '10-minute warning', tr_key('Аренда по заказу #{order} закончится меньше чем через 10 мин, в {end} (МСК). Продлить: напишите !продлить.'), 'end', optional=('order',))
MSG_BONUS = _m('review_bonus', 'Бонус за отзыв', 'Review bonus', tr_key('Спасибо за отзыв! К аренде добавлено {hours} ч — теперь до {end} (МСК).'), 'hours', 'end')
BUYER_MESSAGES = (MSG_HEAD, MSG_LOGIN, MSG_PASSWORD, MSG_TIME, MSG_INSTR_AUTO, MSG_INSTR, MSG_CMDS_AUTO, MSG_CMDS, MSG_EXTENDED, MSG_NONE_REFUND, MSG_NONE_WAIT, MSG_CODE, MSG_CODE_OVER, MSG_NO_MAFILE, MSG_CODE_ERROR, MSG_CODE_LIMIT, MSG_STOCK, MSG_EXTEND_HOW, MSG_EXTEND_OFF, MSG_TIME_LEFT, MSG_TIME_OVER, MSG_NO_RENT, MSG_WARN, MSG_BONUS, MSG_ENDED, MSG_REFUNDED)