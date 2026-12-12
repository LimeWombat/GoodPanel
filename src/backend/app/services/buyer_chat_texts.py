# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/buyer_chat_texts.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import re
from dataclasses import dataclass
from typing import Any, Mapping, Optional, Sequence
from app.core.i18n import effective_lang, tr
from app.services.funpay_listing.spec import INPUT_NONE, INPUT_PLAYER_ID, INPUT_STEAM_FRIEND_LINK, INPUT_STEAM_LOGIN, INPUT_TG_USERNAME
CALL_SELLER_PHRASE = 'позвать продавца'
CALL_SELLER_PHRASE_EN = 'call the seller'
CALL_SELLER_HINT = '💡 Если у вас возникли трудности или вопрос, напишите в чат: Позвать продавца'
_SERVER_TITLE = re.compile('server|zone|сервер|зон', re.I)
_ZONE_TITLE = re.compile('zone|зон', re.I)
SERVER_EXAMPLES = {'azur lane': ('12345', 'Amagi'), 'mobile legends': ('12345678', '1234'), 'honkai': ('123456789', 'Europe'), 'genshin': ('123456789', 'Europe')}
STRICT_NOTE = 'Строго в таком формате и без лишних слов, иначе заказ не пройдёт.'
def _strict_note() -> str:
    return tr('Строго в таком формате и без лишних слов, иначе заказ не пройдёт.')
def _call_seller_hint() -> str:
    from app.services.buyer_alert_templates import substitute_template
    from app.services.buyer_notification_service import BuyerNotificationService
    custom = (BuyerNotificationService.custom_call_seller_hint or '').strip()
    if custom:
        return substitute_template(custom, working_hours=BuyerNotificationService.hours_label()).strip()
    else:
        return tr('💡 Если у вас возникли трудности или вопрос, напишите в чат: Позвать продавца')
ID_EXAMPLE = '512345678'
SHORT_ID_EXAMPLE = '12345'
STEAM_LINK_EXAMPLE = 'https://s.team/p/abcd-efgh/ABCDEFGH'
def with_call_seller_hint(text: str) -> str:
    body = (text or '').rstrip()
    low = body.lower()
    hint = _call_seller_hint()
    if not hint or CALL_SELLER_PHRASE in low or CALL_SELLER_PHRASE_EN in low or (hint.lower() in low):
        return body
    else:
        return f'{body}\n\n{hint}' if body else hint
@dataclass(frozen=True)
class InputHint:
    label_ru: str
    label_en: str
    example: str
    format_ru: str = ''
    format_en: str = ''
    def ask_ru(self) -> str:
        fmt = f' в формате {self.format_ru}' if self.format_ru else ''
        return f'{self.label_ru}{fmt}, например: {self.example}'
    def ask(self) -> str:
        if effective_lang() == 'en':
            return self.ask_en()
        else:
            return self.ask_ru()
    def ask_en(self) -> str:
        fmt = f' in the format {self.format_en}' if self.format_en else ''
        return f'{self.label_en}{fmt}, for example: {self.example}'
def _id_server_example(game: str, titles: Sequence[str]) -> str:
    low = (game or '').lower()
    for key, (uid, server) in SERVER_EXAMPLES.items():
        if key in low:
            return f'{uid}:{server}'
    if any((_ZONE_TITLE.search(t or '') for t in titles)):
        return '12345678:1234'
    else:
        return f'{SHORT_ID_EXAMPLE}:Europe'
def input_hint(kind: str, titles: Sequence[str]=(), game: str='') -> Optional[InputHint]:
    if kind == INPUT_STEAM_FRIEND_LINK:
        return InputHint('ссылку для быстрого добавления в друзья Steam', 'your Steam quick friend invite link', STEAM_LINK_EXAMPLE)
    else:
        if kind == INPUT_STEAM_LOGIN:
            return InputHint('логин Steam (не пароль!)', 'your Steam login (not the password)', 'mylogin123')
        else:
            if kind == INPUT_TG_USERNAME:
                return InputHint('ваш @username в Telegram', 'your Telegram @username', '@username')
            else:
                if kind == INPUT_PLAYER_ID:
                    if any((_SERVER_TITLE.search(t or '') for t in titles)):
                        return InputHint('игровой ID и сервер', 'your game ID and server', _id_server_example(game, titles), format_ru='UID:Server', format_en='UID:Server')
                    else:
                        return InputHint('игровой ID', 'your game ID', ID_EXAMPLE)
def meta_input_hint(meta: Mapping[str, Any], game: str='') -> Optional[InputHint]:
    kind = meta.get('input') or INPUT_NONE
    if kind == INPUT_NONE:
        return
    else:
        hint = input_hint(kind, meta.get('input_titles') or [], game)
        extras = meta.get('extra_fields') or []
        if hint and extras:
                from app.services.funpay_listing import buyer_fields
                lines = [f'ID: {ID_EXAMPLE}'] + [buyer_fields.example_line(f) for f in extras]
                asked = ', '.join((buyer_fields.ask_label(f) for f in extras))
                hint = InputHint(f'игровой ID и {asked}, каждое с новой строки', 'your game ID and ' + ', '.join((buyer_fields.label_en(f) for f in extras)) + ', one per line', '\n' + '\n'.join(lines))
        return hint
def after_payment_steps(meta: Mapping[str, Any], game: str='') -> str:
    item = meta.get('item_type')
    hint = meta_input_hint(meta, game)
    ask = tr('Пришлите в этот чат {ask}. {note}', ask=hint.ask(), note=_strict_note()) if hint else ''
    if item == 'key':
        return tr('Ключ придёт в этот чат автоматически. Активация: Steam → Игры → Активировать продукт в Steam.')
    else:
        if item == 'giftcard':
            return tr('Код карты придёт в этот чат автоматически.')
        else:
            if item == 'steam_gift':
                return tr('{ask} Бот добавит вас в друзья и отправит подарок. Регион аккаунта должен совпадать с регионом лота.', ask=ask)
            else:
                if item == 'steam_topup':
                    return tr('{ask} Баланс пополнится автоматически, статус напишем в чат.', ask=ask)
                else:
                    if item in ['telegram_stars', 'telegram_premium']:
                        return tr('{ask} Пароль и коды из Telegram не нужны.', ask=ask)
                    else:
                        if item == 'mobile':
                            return tr('{ask} Пополнение придёт на аккаунт автоматически, статус напишем в чат.', ask=ask)
                        else:
                            return ask
def presale_message(lot_title: Optional[str]=None, steps: str='') -> str:
    from app.services.buyer_alert_templates import substitute_template
    from app.services.buyer_notification_service import BuyerNotificationService
    if steps:
        header = tr('По товару «{lot_title}» после оплаты:', lot_title=lot_title) if lot_title else tr('После оплаты:')
        steps_block = f'{header}\n{steps}'
    else:
        steps_block = tr('После оплаты в этот чат придёт сообщение с инструкцией, что именно нужно сделать.')
    custom = (BuyerNotificationService.custom_presale_template or '').strip()
    if custom:
        body = substitute_template(custom, product_name=lot_title or tr('Товар'), steps=steps_block, working_hours=BuyerNotificationService.hours_label()).strip()
        return with_call_seller_hint(body)
    else:
        head = tr('👋 Здравствуйте! Наш магазин работает полностью автоматически: ждать ответа продавца не нужно, можно спокойно оформлять заказ.')
        return with_call_seller_hint(f'{head}\n\n{steps_block}')
def input_reminder(hint: Optional[InputHint], product_name: str, buyer_wrote: bool, attempt: int) -> str:
    what = hint.ask() if hint else tr('данные, которые указаны в описании товара')
    if buyer_wrote:
        head = tr('🤖 [Автовыдача]: Не получилось распознать данные из ваших сообщений.')
    else:
        head = tr('🤖 [Автовыдача]: Заказ «{product_name}» оплачен, но мы пока не получили ваши данные.', product_name=product_name)
    tail = tr('Это последнее напоминание: без этих данных мы не сможем выдать заказ.') if attempt >= 2 else ''
    ask = tr('Пришлите одним сообщением {what}.', what=what)
    return with_call_seller_hint(f'{head}\n{ask}\n{_strict_note()}\n{tail}'.strip())
def wrong_format_message(hint: Optional[InputHint], buyer_text: str) -> str:
    what = hint.ask() if hint else tr('данные, которые указаны в описании товара')
    quoted = ' '.join((buyer_text or '').split())
    quoted = f'{quoted[:80]}…' if len(quoted) > 80 else quoted
    return with_call_seller_hint(tr('❌ [Автовыдача]: Не удалось распознать данные из вашего сообщения «{quoted}».\n', quoted=quoted) + tr('Пришлите, пожалуйста, ещё раз одним сообщением {what}.\n', what=what) + _strict_note())