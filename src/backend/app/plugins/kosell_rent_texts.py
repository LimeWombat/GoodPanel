# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/plugins/kosell_rent_texts.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from __future__ import annotations
import asyncio
from datetime import datetime
from typing import Any, Callable, Dict, Optional
from sqlalchemy.ext.asyncio import AsyncSession
from app.connectors.kosell_client import KosellClient, KosellError, clean_api_key, find_product
from app.core.i18n import tr_key
from app.models import kosell as km
from app.models.kosell import KosellRentalStatus, aware, msk, positive_int
from app.models.order import OrderStatus
from app.plugins.messages import BuyerMessage, say
from app.plugins.seller import MessageContext, Outcome, PluginResult
from app.plugins.steam_rent_periods import CMD_CODE, CMD_EXTEND, CMD_STOCK, CMD_TIME, flag
from app.plugins.steam_rent_texts import left_text
CODE_COOLDOWN_SECONDS = 10.0
def _m(key: str, label: str, label_en: str, default: str, *vars: str, optional: tuple=()) -> BuyerMessage:
    return BuyerMessage(key, label, label_en, default, tuple(vars), tuple(optional))
MSG_HEAD = _m('head', 'Выдача: заголовок', 'Delivery: heading', tr_key('Аренда аккаунта Steam «{title}»'), 'title')
MSG_LOGIN = _m('login', 'Выдача: логин', 'Delivery: login', tr_key('Логин: {login}'), 'login')
MSG_PASSWORD = _m('password', 'Выдача: пароль', 'Delivery: password', tr_key('Пароль: {password}'), 'password')
MSG_TIME = _m('time', 'Выдача: срок', 'Delivery: rent time', tr_key('Время: {hours} ч, до {end} (МСК)'), 'hours', 'end')
MSG_INSTR = _m('instructions', 'Выдача: инструкция', 'Delivery: instructions', tr_key('Войдите в Steam с этими данными. Не меняйте пароль, почту и настройки защиты — это нарушает условия аренды. Если Steam попросит код Steam Guard, напишите в этот чат !код. Когда время выйдет, доступ закроется автоматически.'))
MSG_CMDS = _m('commands', 'Выдача: команды', 'Delivery: commands', tr_key('Команды: !код — код Steam Guard, !время — сколько осталось, !продлить — как продлить, !наличие — свободные аккаунты.'))
MSG_EXTENDED = _m('extended', 'Аренда продлена', 'Rent extended', tr_key('Аренда продлена на {hours} ч — теперь до {end} (МСК). Аккаунт и пароль те же.'), 'hours', 'end')
MSG_NONE_REFUND = _m('none_free_refund', 'Нет свободных — возврат', 'None free — refund', tr_key('Сейчас свободных аккаунтов нет — продавец вернёт деньги. Извините!'))
MSG_NONE_WAIT = _m('none_free_wait', 'Нет свободных — ожидание', 'None free — wait', tr_key('Сейчас свободных аккаунтов нет — продавец выдаст доступ, как только аккаунт освободится.'))
MSG_CODE = _m('code', 'Код Steam Guard', 'Steam Guard code', tr_key('Код Steam Guard: {code}'), 'code')
MSG_CODE_OVER = _m('code_over', '!код после конца аренды', '!код after the rent', tr_key('Аренда закончилась — коды Steam Guard больше не выдаются.'))
MSG_CODE_ERROR = _m('code_error', 'Код не получился', 'Code failed', tr_key('Не удалось сгенерировать код Steam Guard — напишите продавцу в этом чате.'))
MSG_STOCK = _m('stock', 'Ответ на !наличие', 'Reply to !наличие', tr_key('Свободных аккаунтов: {count}'), 'count')
MSG_EXTEND_HOW = _m('extend_how', '!продлить: как продлить', '!продлить: how to extend', tr_key('Чтобы продлить, оплатите этот лот ещё раз на нужное время — оно добавится к текущей аренде на том же аккаунте.'))
MSG_EXTEND_OFF = _m('extend_off', '!продлить: продление выключено', '!продлить: extension off', tr_key('Продавец не продлевает аренду: когда время выйдет, оформите новый заказ.'))
MSG_TIME_LEFT = _m('time_left', 'Ответ на !время', 'Reply to !время', tr_key('Осталось {left} — до {end} (МСК).'), 'left', 'end')
MSG_TIME_OVER = _m('time_over', '!время после конца', '!время after the rent', tr_key('Аренда закончилась {end} (МСК).'), 'end')
MSG_NO_RENT = _m('no_rent', 'Нет аренды по заказу', 'No rent for the order', tr_key('По этому заказу аренды нет.'))
MSG_WARN = _m('warn', 'Предупреждение за 10 мин', '10-minute warning', tr_key('Аренда по заказу #{order} закончится меньше чем через 10 мин, в {end} (МСК). Продлить: напишите !продлить.'), 'end', optional=('order',))
MSG_ENDED = _m('ended', 'Аренда закончилась', 'Rent is over', tr_key('Аренда по заказу #{order} закончилась — спасибо! Доступ к аккаунту закрыт.'), optional=('order',))
MSG_REFUNDED = _m('refunded', 'Заказ возвращён', 'Order refunded', tr_key('Заказ #{order} возвращён — аренда прервана.'), optional=('order',))
BUYER_MESSAGES = (MSG_HEAD, MSG_LOGIN, MSG_PASSWORD, MSG_TIME, MSG_INSTR, MSG_CMDS, MSG_EXTENDED, MSG_NONE_REFUND, MSG_NONE_WAIT, MSG_CODE, MSG_CODE_OVER, MSG_CODE_ERROR, MSG_STOCK, MSG_EXTEND_HOW, MSG_EXTEND_OFF, MSG_TIME_LEFT, MSG_TIME_OVER, MSG_NO_RENT, MSG_WARN, MSG_ENDED, MSG_REFUNDED)
def delivery_text(title: str, login: str, password: str, hours: int, expires_at: datetime, settings: Dict[str, Any]) -> str:
    return '\n'.join([say(settings, MSG_HEAD, title=title or login), say(settings, MSG_LOGIN, login=login), say(settings, MSG_PASSWORD, password=password), say(settings, MSG_TIME, hours=hours, end=msk(expires_at)), '', say(settings, MSG_INSTR), '', say(settings, MSG_CMDS)])
async def handle_buyer_command(db: AsyncSession, ctx: MessageContext, client_fn: Callable[[Dict[str, Any]], KosellClient], code_sent_at: Dict[int, float], monotonic_fn: Callable[[], float]) -> Optional[PluginResult]:
    words = ctx.text.strip().lower().split()
    cmd = words[0] if words else ''
    if cmd == CMD_EXTEND:
        tpl = MSG_EXTEND_HOW if flag(ctx.settings.get('allow_extend'), default=True) else MSG_EXTEND_OFF
        return PluginResult(Outcome.REPLY, message=say(ctx.settings, tpl))
    else:
        if cmd == CMD_STOCK:
            ks_pid = positive_int(ctx.product_settings.get('kosell_product_id'))
            if ks_pid is None or not clean_api_key(ctx.settings.get('api_key')):
                return PluginResult(Outcome.REPLY, message=say(ctx.settings, MSG_STOCK, count=0))
            else:
                try:
                    prod = find_product(await client_fn(ctx.settings).products(), ks_pid)
                except KosellError:
                    return
                cnt = max(0, int((prod or {}).get('available_accounts') or 0))
                return PluginResult(Outcome.REPLY, message=say(ctx.settings, MSG_STOCK, count=cnt))
        else:
            if cmd not in (CMD_CODE, CMD_TIME):
                return
            else:
                row = await km.rental_for_chat(db, ctx.order.id)
                if row is None:
                    return PluginResult(Outcome.REPLY, message=say(ctx.settings, MSG_NO_RENT))
                else:
                    now = km.utcnow()
                    active = ctx.order.status != OrderStatus.REFUNDED.value and row.status == KosellRentalStatus.ACTIVE.value and (row.expires_at is not None) and (aware(row.expires_at) > now)
                    if cmd == CMD_TIME:
                        if not active or row.expires_at is None:
                            return PluginResult(Outcome.REPLY, message=say(ctx.settings, MSG_TIME_OVER, end=msk(row.ended_at or row.expires_at or now)))
                        else:
                            return PluginResult(Outcome.REPLY, message=say(ctx.settings, MSG_TIME_LEFT, left=left_text(row.expires_at, now), end=msk(row.expires_at)))
                    else:
                        if not active or not row.rental_uid:
                            return PluginResult(Outcome.REPLY, message=say(ctx.settings, MSG_CODE_OVER))
                        else:
                            mono = monotonic_fn()
                            for rid in [k for k, ts in code_sent_at.items() if mono - ts >= 60.0 or mono < ts]:
                                code_sent_at.pop(rid, None)
                            last = code_sent_at.get(row.id)
                            if last is not None and 0.0 <= mono - last < CODE_COOLDOWN_SECONDS:
                                return
                            else:
                                code_sent_at[row.id] = mono
                                client = client_fn(ctx.settings)
                                try:
                                    res = await client.code(row.rental_uid)
                                    exp_in = res.get('expires_in')
                                    if isinstance(exp_in, (int, float)) and exp_in < 5:
                                            await asyncio.sleep(max(0.0, float(exp_in)) + 1.0)
                                            res = await client.code(row.rental_uid)
                                except KosellError:
                                    return PluginResult(Outcome.REPLY, message=say(ctx.settings, MSG_CODE_ERROR))
                                code = str(res.get('code') or '').strip()
                                return PluginResult(Outcome.REPLY, message=say(ctx.settings, MSG_CODE, code=code) if code else say(ctx.settings, MSG_CODE_ERROR))