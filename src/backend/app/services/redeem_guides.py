# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/redeem_guides.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import re
from typing import List, Optional, Sequence, Tuple
from app.services.redeem_guides_consoles import CARDS_CONSOLES, Guide
from app.services.redeem_guides_shops_a import CARDS_SHOPS_A
from app.services.redeem_guides_shops_b import CARDS_SHOPS_B
_CARDS: List[Tuple[str, Guide]] = CARDS_CONSOLES + CARDS_SHOPS_A + CARDS_SHOPS_B
_CARDS_COMPILED = [(re.compile(p), g) for p, g in _CARDS]
def card_guide(category_id: Optional[str]) -> Optional[Guide]:
    cid = str(category_id or '').strip().lower()
    for rx, guide in _CARDS_COMPILED:
        if rx.search(cid):
            return guide
    return
_RECEIVE_RU = 'Игровая валюта зачисляется прямо на ваш аккаунт по ID, который вы укажете при заказе. Код или ключ не выдаётся и вводить ничего в игре не нужно. Статус придёт в чат заказа.'
_RECEIVE_EN = 'The in-game currency is credited straight to your account by the ID you give in the order. No code or key is issued and nothing has to be entered in the game. The status is posted in the order chat.'
_LOGIN_RECEIVE_RU = 'Пополнение выполняется через вход в ваш аккаунт: понадобятся логин (email) и пароль, указанные при заказе. Код не выдаётся; после зачисления рекомендуем сменить пароль.'
_LOGIN_RECEIVE_EN = 'The top-up is made by signing in to your account: the login (email) and password you give in the order are needed. No code is issued; change the password after the credit.'
_ID_HELP: List[Tuple[str, Tuple[str, ...], Tuple[str, ...]]] = [('^mobile_legends', ('Нажмите на аватар в левом верхнем углу игры: под ником показаны User ID и Zone ID, например 12345678 (1234).', 'Длинное число — в поле Player ID, число в скобках — в поле Server/Zone ID. Не перепутайте.', 'В чат заказа отправьте их одним сообщением в том же виде: 12345678 (1234).'), ('Tap your avatar at the top left of the game: User ID and Zone ID are shown under the nickname, e.g. 12345678 (1234).', 'The long number goes to Player ID, the number in brackets to Server/Zone ID. Do not swap them.', 'In the order chat send them in one message in the same form: 12345678 (1234).')), ('^(genshin_impact|honkai_star_rail)', ('UID (9 цифр) виден в правом нижнем углу экрана игры и в меню профиля под аватаром.', 'Сервер определяется по первой цифре UID: 6 — America, 7 — Europe, 8 или 18 — Asia, 9 — TW/HK/MO.'), ('The UID (9 digits) is shown at the bottom right of the game screen and in the profile menu under the avatar.', 'The server follows the first digit of the UID: 6 America, 7 Europe, 8 or 18 Asia, 9 TW/HK/MO.')), ('^(zenless_zone_zero|wuthering_waves)', ('UID виден в правом нижнем углу экрана игры и в меню профиля.', 'Сервер в заказе должен совпадать с сервером вашего аккаунта (виден при входе в игру).'), ('The UID is shown at the bottom right of the game screen and in the profile menu.', "The server in the order must match your account's server (shown when you enter the game).")), ('^(garena_free_fire|free_fire)', ('Player ID виден, если нажать на аватар в левом верхнем углу главного экрана Free Fire.', 'Аккаунт должен быть из того же региона, что и выбранный товар.'), ('The Player ID is shown when you tap the avatar at the top left of the Free Fire main screen.', 'The account must be from the same region as the chosen product.')), ('^pubg_mobile', ('Character ID виден в профиле игрока: нажмите на аватар в левом верхнем углу главного экрана.',), ('The Character ID is shown in the player profile: tap the avatar at the top left of the main screen.',))]
_ID_HELP_COMPILED = [(re.compile(p), r, e) for p, r, e in _ID_HELP]
_GENERIC_HELP_RU = ('ID игрока обычно указан в профиле игры (нажмите на аватар или откройте раздел «Профиль»/«Настройки»).', 'Если не можете найти ID — напишите нам в чат заказа до оплаты, подскажем.')
_GENERIC_HELP_EN = ('The player ID is usually shown in the game profile (tap the avatar or open Profile/Settings).', 'If you cannot find the ID, write to us in the order chat before paying and we will help.')
def topup_guide(category_id: Optional[str], input_method: Optional[str]=None) -> Guide:
    cid = str(category_id or '').strip().lower()
    login = input_method == 'login' or cid.endswith('_login')
    help_ru = ()
    help_en = ()
    if not login:
        for rx, r, e in _ID_HELP_COMPILED:
            if rx.search(cid):
                help_ru, help_en = (r, e)
                break
        else:
            help_ru, help_en = (_GENERIC_HELP_RU, _GENERIC_HELP_EN)
    return Guide('topup', _LOGIN_RECEIVE_RU if login else _RECEIVE_RU, _LOGIN_RECEIVE_EN if login else _RECEIVE_EN, (), (), help_ru, help_en)
_LABELS = {('ggsel', 'ru'): {'receive': '📦 Что вы получите:', 'how': '🚀 Как получить:', 'help': '🔎 Где найти данные:'}, ('ggsel', 'en'): {'receive': '📦 What you get:', 'how': '🚀 How to receive:', 'help': '🔎 Where to find the data:'}, ('funpay', 'ru'): {'receive': '📦 Что придёт:', 'how': '⚙️ Как получить:', 'help': '🔎 Где найти данные:'}, ('funpay', 'en'): {'receive': 'What you get:', 'how': 'How to receive:', 'help': 'Where to find the data:'}}
_HOW_STARTS = ('🚀', '⚙️', 'How to receive', 'Как получить')
_AFTER_HOW = ('✅', '⚠️', 'Поиск', 'Search', '🤖', 'Special', 'Benefits')
def _numbered(steps: Sequence[str]) -> str:
    return '\n'.join((f'{i}. {s}' for i, s in enumerate(steps, 1)))
def apply_to_description(description: str, guide: Guide, lang: str='ru', voice: str='ggsel') -> str:
    text = description or ''
    lab = _LABELS[voice, lang]
    receive = guide.receive_ru if lang == 'ru' else guide.receive_en
    if lab['receive'] in text:
        return text
    else:
        parts = text.split('\n\n')
        how_idx = next((i for i, p in enumerate(parts) if p.lstrip().startswith(_HOW_STARTS)), None)
        bullet = '• ' if voice == 'funpay' and lang == 'ru' else '- '
        receive_block = f"{lab['receive']}\n{bullet}{receive}"
        if guide.kind == 'card':
            steps = guide.steps_ru if lang == 'ru' else guide.steps_en
            pay = 'Оплатите заказ — код придёт в чат заказа.' if lang == 'ru' else 'Pay for the order: the code arrives in the order chat.'
            how = f"{lab['how']}\n" + _numbered(((pay,) if voice == 'funpay' else ()) + tuple(steps))
            if how_idx is None:
                parts.extend([receive_block, how])
            else:
                parts[how_idx] = how
                parts.insert(how_idx, receive_block)
            return '\n\n'.join(parts)
        else:
            help_lines = guide.help_ru if lang == 'ru' else guide.help_en
            blocks = [receive_block]
            if help_lines:
                blocks.append(f"{lab['help']}\n" + '\n'.join((f'{bullet}{h}' for h in help_lines)))
            start = how_idx + 1 if how_idx is not None else len(parts)
            while start < len(parts) and (not parts[start].lstrip().startswith(_AFTER_HOW)):
                    start += 1
            parts[start:start] = blocks
            return '\n\n'.join(parts)
def instructions(guide: Guide, lang: str='ru') -> str:
    if guide.kind == 'card':
        return _numbered(guide.steps_ru if lang == 'ru' else guide.steps_en)
    else:
        lines = list(guide.help_ru if lang == 'ru' else guide.help_en)
        head = 'Укажите данные для зачисления в полях заказа.' if lang == 'ru' else 'Fill in the top-up details in the order fields.'
        return _numbered([head] + lines)
def delivery_template(guide: Guide, name: str) -> str:
    steps = '\n'.join((f'{i}. {s}' for i, s in enumerate(guide.steps_ru, 1)))
    return f'Код карты {name}: {{payload}}\n\nФормат: {guide.receive_ru}\n\nКак активировать:\n{steps}'