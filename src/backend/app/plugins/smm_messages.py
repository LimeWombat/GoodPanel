# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/plugins/smm_messages.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

# ***<module>: Failure: Different bytecode
from __future__ import annotations
from typing import Any, Mapping, Tuple
from app.core.i18n import tr_key
from app.plugins.messages import BuyerMessage, say
from app.plugins.seller import SettingField
CMD_HELP = ('!помощь', '!команды')
CMD_SWITCHABLE = ('!чек', '!рефилл')
# return {'required': ((),), 'reason': True, 'reason_en': '', 'command': ''}
def _smm_msg(key: str, label: str, label_en: str, default: str, vars: Tuple[str, ...], *, required: bool, reason: str, reason_en: str, command: str) -> BuyerMessage:
    return BuyerMessage(key, label, label_en, default, vars, required=required, reason=reason, reason_en=reason_en, command=command, commands_switchable=CMD_SWITCHABLE)
MSG_ACCEPTED = _smm_msg('accepted', 'Заказ принят в работу', 'Order accepted', tr_key('Заказ принят в работу: {quantity} шт. → {link}. Обычно выполнение начинается в течение часа.\nУзнать статус: !чек\nВсе команды: !помощь'), ('quantity', 'link'), required=False)
MSG_HELP = _smm_msg('help', 'Список команд (!помощь)', 'Command list (!помощь)', tr_key('Команды этого заказа:\n!чек — статус выполнения\n!рефилл — восстановить списанное (после выполнения, раз в сутки)\n!помощь — этот список'), reason=tr_key('Это список команд: он нужен, чтобы покупатель знал, что может написать'), command='!помощь')
MSG_ASK_LINK = _smm_msg('ask_link', 'Просьба прислать ссылку', 'Ask for the link', tr_key('Пришлите ссылку, куда доставить заказ (разрешены: {allowed})\nКоманды: !помощь'), ('allowed',), reason=tr_key('Без этого сообщения покупатель не узнает, что нужно прислать ссылку, и заказ не пойдёт'))
MSG_CHECK_NO_ORDER = _smm_msg('check_no_order', '!чек: заказ ещё не отправлен', '!чек: not sent yet', tr_key('Заказ пока не отправлен в панель'), required=False, command='!чек')
MSG_CHECK_WAITING_LINK = _smm_msg('check_waiting_link', '!чек: ждём ссылку', '!чек: waiting for the link', tr_key('Жду от вас ссылку — пришлите её одним сообщением'), required=False, command='!чек')
MSG_CHECK_SUBMITTING = _smm_msg('check_submitting', '!чек: заказ отправляется', '!чек: being sent', tr_key('Заказ отправляется в панель, подождите немного'), required=False, command='!чек')
MSG_CHECK_UNKNOWN = _smm_msg('check_unknown', '!чек: отправка прервалась', '!чек: sending was interrupted', tr_key('Заказ отправляется в панель, продавец уже проверяет его'), required=False, command='!чек')
MSG_CHECK_REFUSED = _smm_msg('check_refused', '!чек: панель отказала', '!чек: the panel refused', tr_key('Панель не приняла заказ — продавец уже разбирается'), required=False, command='!чек')
MSG_CHECK_COMPLETED = _smm_msg('check_completed', '!чек: выполнен', '!чек: completed', tr_key('Статус в панели: заказ выполнен'), required=False, command='!чек')
MSG_CHECK_PARTIAL = _smm_msg('check_partial', '!чек: выполнен частично', '!чек: partly done', tr_key('Статус в панели: выполнен частично (осталось {remains})'), ('remains',), required=False, command='!чек')
MSG_CHECK_CANCELED_REFUNDED = _smm_msg('check_canceled_refunded', '!чек: отменён, деньги возвращены', '!чек: canceled, refunded', tr_key('Статус в панели: заказ отменён, деньги вам возвращены'), required=False, command='!чек')
MSG_CHECK_CANCELED = _smm_msg('check_canceled', '!чек: отменён, возврат будет', '!чек: canceled, refund follows', tr_key('Статус в панели: заказ отменён, продавец вернёт деньги'), required=False, command='!чек')
MSG_CHECK_PENDING = _smm_msg('check_pending', '!чек: ожидает начала', '!чек: waiting to start', tr_key('Статус в панели: ожидает начала'), required=False, command='!чек')
MSG_CHECK_RUNNING = _smm_msg('check_running', '!чек: выполняется', '!чек: in progress', tr_key('Статус в панели: выполняется'), required=False, command='!чек')
MSG_CHECK_ACCEPTED = _smm_msg('check_accepted', '!чек: принят в работу', '!чек: accepted', tr_key('Статус в панели: принят в работу'), required=False, command='!чек')
MSG_CHECK_REMAINS = _smm_msg('check_remains', '!чек: сколько осталось (добавка к статусу)', '!чек: how much is left (added to the status)', tr_key('(осталось {remains})'), ('remains',), required=False, command='!чек')
MSG_REFILL_NOTHING = _smm_msg('refill_nothing', '!рефилл: заказ ещё не отправлен', '!рефилл: not sent yet', tr_key('Заказ ещё не отправлен в панель — восстанавливать пока нечего'), required=False, command='!рефилл')
MSG_REFILL_NOT_DONE = _smm_msg('refill_not_done', '!рефилл: заказ ещё не выполнен', '!рефилл: not done yet', tr_key('Восстановление возможно, когда заказ выполнен. Сейчас: !чек'), required=False, command='!рефилл')
MSG_REFILL_LIMIT = _smm_msg('refill_limit', '!рефилл: лимит исчерпан', '!рефилл: limit used up', tr_key('Лимит восстановлений по этому заказу исчерпан — напишите продавцу'), required=False, command='!рефилл')
MSG_REFILL_WAIT = _smm_msg('refill_wait', '!рефилл: повторить можно позже', '!рефилл: try again later', tr_key('Запрос на восстановление уже отправлен. Повторить можно через {hours} ч'), ('hours',), required=False, command='!рефилл')
MSG_REFILL_NO_PANEL = _smm_msg('refill_no_panel', '!рефилл: запрос не ушёл', '!рефилл: the request did not go out', tr_key('Не получилось отправить запрос — напишите продавцу'), required=False, command='!рефилл')
MSG_REFILL_DOWN = _smm_msg('refill_down', '!рефилл: панель не отвечает', '!рефилл: the panel is silent', tr_key('Панель сейчас не отвечает, попробуйте через полчаса'), required=False, command='!рефилл')
MSG_REFILL_REFUSED = _smm_msg('refill_refused', '!рефилл: панель отказала', '!рефилл: the panel refused', tr_key('Панель пока не может восстановить заказ: {reason}'), ('reason',), required=False, command='!рефилл')
MSG_REFILL_UNSUPPORTED = _smm_msg('refill_unsupported', '!рефилл: услуга без восстановления', '!рефилл: the service has no refill', tr_key('Для этой услуги восстановление не предусмотрено'), required=False, command='!рефилл')
MSG_REFILL_ALREADY = _smm_msg('refill_already', '!рефилл: запрос уже отправлен', '!рефилл: already requested', tr_key('Запрос на восстановление уже отправлен'), required=False, command='!рефилл')
MSG_REFILL_DECLINED = _smm_msg('refill_declined', '!рефилл: панель не приняла запрос', '!рефилл: the panel did not take it', tr_key('Панель не приняла запрос на восстановление — напишите продавцу'), required=False, command='!рефилл')
MSG_REFILL_SENT = _smm_msg('refill_sent', '!рефилл: запрос отправлен', '!рефилл: request sent', tr_key('Запрос на восстановление отправлен (№{id}). Панель обычно выполняет его в течение суток'), ('id',), required=False, command='!рефилл')
MSG_DONE = _smm_msg('done', 'Заказ выполнен', 'Order done', tr_key('Готово: заказ выполнен панелью'), reason=tr_key('Это сообщение и есть выдача заказа: без него заказ не закроется'))
MSG_REFUND_CANCELED = _smm_msg('refund_canceled', 'Панель отменила заказ, деньги возвращены', 'The panel canceled, money refunded', tr_key('Панель не смогла выполнить заказ — мы вернули вам {amount} ₽. Приносим извинения.'), ('amount',), required=False)
MSG_REFUND_ALL = _smm_msg('refund_all', 'Выполнен частично, возврат всей суммы', 'Partly done, full refund', tr_key('Заказ выполнен частично ({done} из {total}). Мы вернули вам всю сумму: {amount} ₽.'), ('done', 'total', 'amount'), required=False)
MSG_REFUND_PART = _smm_msg('refund_part', 'Выполнен частично, возврат за остаток', 'Partly done, refund of the rest', tr_key('Заказ выполнен частично ({done} из {total}). Мы вернули вам {amount} ₽ за невыполненную часть.'), ('done', 'total', 'amount'), required=False)
BUYER_MESSAGES = (MSG_ACCEPTED, MSG_HELP, MSG_ASK_LINK, MSG_CHECK_NO_ORDER, MSG_CHECK_WAITING_LINK, MSG_CHECK_SUBMITTING, MSG_CHECK_UNKNOWN, MSG_CHECK_REFUSED, MSG_CHECK_COMPLETED, MSG_CHECK_PARTIAL, MSG_CHECK_CANCELED_REFUNDED, MSG_CHECK_CANCELED, MSG_CHECK_PENDING, MSG_CHECK_RUNNING, MSG_CHECK_ACCEPTED, MSG_CHECK_REMAINS, MSG_REFILL_NOTHING, MSG_REFILL_NOT_DONE, MSG_REFILL_LIMIT, MSG_REFILL_WAIT, MSG_REFILL_NO_PANEL, MSG_REFILL_DOWN, MSG_REFILL_REFUSED, MSG_REFILL_UNSUPPORTED, MSG_REFILL_ALREADY, MSG_REFILL_DECLINED, MSG_REFILL_SENT, MSG_DONE, MSG_REFUND_CANCELED, MSG_REFUND_ALL, MSG_REFUND_PART)
MARGIN_FIELD = SettingField('min_margin_rub', 'Минимальная маржа с заказа, ₽', 'Minimum margin per order, RUB', help=tr_key('В рублях, не в процентах: сколько минимум должно остаться после комиссии площадки и оплаты услуги. Пусто — 0.'), help_en='In roubles, not percent: the least that must be left after the marketplace fee and the service\'s cost. Empty means 0.')
def accepted_text(settings: Mapping[str, Any], quantity: int, link: str) -> str:
    return say(settings, MSG_ACCEPTED, quantity=quantity, link=link)