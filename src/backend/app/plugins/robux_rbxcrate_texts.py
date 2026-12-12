# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/plugins/robux_rbxcrate_texts.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from __future__ import annotations
from app.core.i18n import tr, tr_key
from app.plugins.messages import BuyerMessage
MSG_ASK = BuyerMessage('ask_target', 'Просьба прислать ник', 'Asking for the nickname', tr_key('Пришлите ваш ник в Roblox для выдачи Robux'), ())
MSG_NOT_SENT = BuyerMessage('not_sent', 'Заказ ещё не отправлен', 'Order not sent yet', tr_key('Заказ ещё не отправлен поставщику RBXCrate'), ())
MSG_STATUS_ERR = BuyerMessage('status_error', 'Статус не получен', 'Status unavailable', tr_key('Не удалось получить статус RBXCrate: {error}'), ('error',))
MSG_STATUS = BuyerMessage('status', 'Ответ на !статус', 'Reply to !статус', tr_key('Статус заказа RBXCrate: {status}'), ('status',))
MSG_DONE = BuyerMessage('done', 'Robux отправлены', 'Robux delivered', tr_key('Robux успешно отправлены на ваш аккаунт'), ())
MSG_LINK = BuyerMessage('link', 'Ссылка для получения Robux', 'Link to receive the Robux', tr_key('Заказ принят. Чтобы получить Robux, откройте ссылку и войдите в свой аккаунт Roblox сами: {link}\nКод подтверждения (2FA) и капчу вводите только на этой странице, пароль в чат не присылайте. Как идёт заказ — команда !статус.'), ('link',))
MSG_LINKS = BuyerMessage('links', 'Ссылки для получения Robux (несколько штук)', 'Links to receive the Robux (multiple units)', tr_key('Заказ принят. Откройте ссылки по очереди и войдите в свой аккаунт Roblox сами:\n{links}\nКод подтверждения (2FA) и капчу вводите только на открывшейся странице, пароль в чат не присылайте. Как идёт заказ — команда !статус.'), ('links',))
BUYER_MESSAGES = (MSG_ASK, MSG_LINK, MSG_LINKS, MSG_NOT_SENT, MSG_STATUS_ERR, MSG_STATUS, MSG_DONE)
ACTIVE = ('queued', 'awaiting_recipient', 'authorizing', 'purchasing', 'paused')
def status_text(status: str) -> str:
    if status == 'queued':
        return tr('в очереди')
    else:
        if status == 'awaiting_recipient':
            return tr('ждём, пока вы откроете ссылку и войдёте в аккаунт Roblox')
        else:
            if status == 'authorizing':
                return tr('проверяем вход в аккаунт')
            else:
                if status == 'purchasing':
                    return tr('покупаем Robux')
                else:
                    if status == 'paused':
                        return tr('на паузе, поставщик продолжит сам')
                    else:
                        if status == 'completed':
                            return tr('Robux выданы')
                        else:
                            if status == 'partially_completed':
                                return tr('выдана часть Robux, продавец разбирается')
                            else:
                                if status == 'cancelled':
                                    return tr('заказ отменён')
                                else:
                                    if status == 'expired':
                                        return tr('время ссылки вышло, напишите продавцу')
                                    else:
                                        return tr('ошибка, продавец разбирается')