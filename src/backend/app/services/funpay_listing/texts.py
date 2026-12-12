# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/funpay_listing/texts.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import re
from typing import Dict, Optional, Tuple
from app.services import supplier_modules
from app.services.listing_templates.inserts import CIS_GIFT_COUNTRIES_EN, CIS_GIFT_COUNTRIES_RU, pad_english
from app.services.lot_conditions import Conditions, merge_into_description
from app.services.redeem_guides import Guide, apply_to_description, card_guide, topup_guide
TITLE_MAX = 100
REGION_ORDER = ('RU', 'KZ', 'UA', 'BY', 'TR', 'AR', 'CIS')
REGION_TITLE_RU = {'RU': 'РОССИЯ', 'KZ': 'КАЗАХСТАН', 'UA': 'УКР. UA', 'BY': 'БЕЛАРУСЬ', 'TR': 'ТУРЦИЯ', 'AR': 'АРГЕНТИНА', 'CIS': 'СНГ БЕЗ РФ, РБ И UA'}
REGION_FULL_RU = {'RU': 'Россия (RU)', 'KZ': 'Казахстан (KZ)', 'UA': 'Укр. UA', 'BY': 'Беларусь (BY)', 'TR': 'Турция (TR)', 'AR': 'Аргентина (AR)', 'CIS': f'СНГ без России, Беларуси и Укр. UA: {CIS_GIFT_COUNTRIES_RU}'}
REGION_FULL_EN = {'RU': 'Russia (RU)', 'KZ': 'Kazakhstan (KZ)', 'UA': 'UA', 'BY': 'Belarus (BY)', 'TR': 'Turkey (TR)', 'AR': 'Argentina (AR)', 'CIS': f'CIS without Russia, Belarus and UA: {CIS_GIFT_COUNTRIES_EN}'}
EN_MIN_LEN = 800
PAY_EN_MIN_LEN = 200
_PAY_EN_NOTES = ('We will post the delivery status in this chat.', 'If something goes wrong, write here and the seller will help.', 'Please confirm the order after you receive the product.')
def pay_en(text: str, ru: str) -> str:
    # ***<module>.pay_en: Failure: Different bytecode
    out = ascii_en(text)
    need = max(PAY_EN_MIN_LEN, int(len(ru) * 0.85))
    for note in _PAY_EN_NOTES:
        if len(out) >= need:
            return out
            break
        else:
            out = f'{out} {note}'
    else:
        return out
def fit_title(head: str, tail: str, max_len: int=TITLE_MAX) -> str:
    head = re.sub('\\s+', ' ', head).strip()
    full = f'{head} | {tail}' if tail else head
    if len(full) <= max_len:
        return full
    else:
        room = max_len - len(tail) - 4
        cut = head[:room].rstrip()
        if ' ' in cut[room // 2:]:
            cut = cut[:cut.rfind(' ')].rstrip()
        return f'{cut}… | {tail}'
def fit_name_title(emoji: str, game: str, edition: str, tail: str, max_len: int=TITLE_MAX) -> str:
    full = fit_title(f'{emoji} {game} {edition}'.strip(), tail, max_len)
    if '…' not in full or not edition:
        return full
    else:
        words = game.split()
        while len(words) > 1:
            words.pop()
            cand = f"{emoji} {' '.join(words).rstrip(':,-')}… {edition} | {tail}"
            if len(cand) <= max_len:
                return cand
        return full
def ascii_en(text: str) -> str:
    t = re.sub('[А-Яа-яЁё]+', '', text or '')
    t = re.sub('[ \\t]+', ' ', t)
    t = re.sub('\\(\\s*\\)', '', t)
    return '\n'.join((line.strip() for line in t.splitlines())).strip()
def _desc(ru_lines, en_lines, name_en: str) -> Tuple[str, str]:
    ru = '\n'.join(ru_lines).strip()
    en = ascii_en('\n'.join(en_lines))
    en = pad_english(en, max(EN_MIN_LEN, int(len(ru) * 0.85)), name_en)
    return (ru, en)
def gift_texts(game: str, game_en: str, region: str) -> Dict[str, str]:
    reg_ru = REGION_FULL_RU[region]
    reg_en = REGION_FULL_EN[region]
    summary_ru = fit_title(f'🎁 {game.upper()}', f'STEAM ГИФТ | {REGION_TITLE_RU[region]} | АВТОВЫДАЧА')
    summary_en = fit_title(f'{ascii_en(game_en)}', f'Steam Gift | {region} | Auto delivery')
    ru, en = _desc([f'🎁 {game} — подарок Steam для аккаунта с регионом: {reg_ru}.', 'Игра приходит подарком от нашего бота и остаётся в вашей библиотеке навсегда.', '', '⚙️ Как получить:', '1. Оплатите заказ.', '2. Пришлите в чат заказа ссылку для быстрого добавления в друзья Steam', '   (Steam → Друзья → Добавить друга → ссылка вида s.team/p/…).', '3. Примите заявку в друзья от бота и затем подарок.', '', '⚠️ Важно:', '• Регион вашего аккаунта Steam должен совпадать с регионом лота, иначе Steam не даст принять подарок.', '• Регион аккаунта: Steam → Об аккаунте → Страна.', '• Подарок нельзя вернуть после того, как он принят.', '', '🤖 Выдача автоматическая. Если бот задержится, продавец доведёт заказ вручную.'], [f'{game_en} - Steam gift for an account with region: {reg_en}.', 'The game arrives as a gift from our bot and stays in your library.', '', 'How to receive:', '1. Pay for the order.', '2. Send your Steam quick friend invite link (s.team/p/...) to the order chat.', '3. Accept the friend request from the bot and then the gift.', '', 'Important: your Steam account region must match the lot region, otherwise Steam blocks the gift.'], game_en)
    pay_ru = f"Спасибо за покупку! 🎁\nПришлите сюда ссылку для быстрого добавления в друзья Steam (вид s.team/p/…): Steam → Друзья → Добавить друга → «Ссылка для быстрого приглашения».\nРегион вашего аккаунта должен быть: {REGION_FULL_RU[region].split(':')[0]}.\nБот добавит вас в друзья и отправит подарок, статус напишем в этот чат."
    pay_en = 'Thank you for your purchase! Please send your Steam quick friend invite link (s.team/p/...) to this chat. The bot will add you as a friend and send the gift. We will post the status here.'
    return {'summary_ru': summary_ru, 'summary_en': summary_en, 'desc_ru': ru, 'desc_en': en, 'payment_msg_ru': pay_ru, 'payment_msg_en': pay_en}
KEY_REGION_TITLE = {'CIS': 'РФ + СНГ', 'GLOBAL': 'ВЕСЬ МИР + РФ', 'RU': 'РОССИЯ'}
KEY_REGION_RU = {'CIS': 'Россия и страны СНГ', 'GLOBAL': 'весь мир, включая Россию', 'RU': 'Россия'}
KEY_REGION_EN = {'CIS': 'Russia and CIS', 'GLOBAL': 'worldwide incl. Russia', 'RU': 'Russia'}
def key_texts(game: str, game_en: str, edition: str, region: str, is_dlc: bool) -> Dict[str, str]:
    # ***<module>.key_texts: Failure: Different bytecode
    emoji = '🧩' if is_dlc else '🔑'
    name = f'{game} {edition}'.strip() if edition else game
    kind = 'КЛЮЧ STEAM (DLC)' if is_dlc else 'КЛЮЧ STEAM'
    summary_ru = fit_name_title(emoji, game.upper(), edition.upper(), f'{kind} | {KEY_REGION_TITLE[region]} | АВТОВЫДАЧА')
    name_en = ascii_en(f'{game_en} {edition}'.strip())
    summary_en = fit_title(name_en, f"Steam Key{(' DLC' if is_dlc else '')} | {region} | Auto delivery")
    dlc_ru = ['• Это дополнение: для запуска нужна основная игра на том же аккаунте.'] if is_dlc else []
    ru, en = _desc([f'{emoji} {name} — ключ для активации в Steam.', f'🌍 Активация: {KEY_REGION_RU[region]}.', '', '⚙️ Как активировать:', '1. Оплатите заказ — ключ придёт в чат заказа.', '2. Steam → Игры → Активировать продукт в Steam.', '3. Вставьте ключ и подтвердите.', '', '⚠️ Важно:', *dlc_ru, '• Ключ одноразовый, после выдачи вернуть его нельзя.', '• Если ключ не активируется, пришлите в чат скриншот ошибки — разберёмся.', '', '🤖 Выдача автоматическая. Если бот задержится, продавец доведёт заказ вручную.', f'{name_en} - Steam activation key.', f'Activation region: {KEY_REGION_EN[region]}.', '', 'How to activate: Steam - Games - Activate a Product on Steam, paste the key and confirm.', 'The key is sent to the order chat after payment.', 'If the key does not work, send a screenshot of the error to the order chat.'], name_en)
    pay_ru = 'Спасибо за покупку! 🔑 Ключ придёт в этот чат автоматически через несколько минут.\nАктивация: Steam → Игры → Активировать продукт в Steam.'
    pay_en = 'Thank you! The key will be sent to this chat automatically in a few minutes.'
    return {'summary_ru': summary_ru, 'summary_en': summary_en, 'desc_ru': ru, 'desc_en': en, 'payment_msg_ru': pay_ru, 'payment_msg_en': pay_en}
_FUNPAY_ONLY = {'lineage2m': Conditions(ru=('Только для серверов Bartz, Siegfried, Leona и Erica (регион RU / EU East). Другие серверы не подходят.',), en=('Only for the Bartz, Siegfried, Leona and Erica servers (RU / EU East). Other servers are not supported.',))}
def _with_conditions(ru: str, en: str, category_id: Optional[str], name: str, guide: Optional[Guide]=None) -> Tuple[str, str]:
    cond = None
    if category_id and supplier_modules.available():
            from app.services.nova_conditions import conditions_for
            cond = conditions_for(category_id, name)
    if cond:
        ru, en = (merge_into_description(ru, cond, 'ru', 'funpay'), merge_into_description(en, cond, 'en', 'funpay'))
    only = _FUNPAY_ONLY.get(str(category_id or ''))
    if only:
        ru, en = (merge_into_description(ru, only, 'ru', 'funpay'), merge_into_description(en, only, 'en', 'funpay'))
    if guide:
        ru, en = (apply_to_description(ru, guide, 'ru', 'funpay'), apply_to_description(en, guide, 'en', 'funpay'))
    return (ru, en)
def card_texts(brand: str, denom: str, region_ru: str, region_en: str, redeem_hint_ru: Optional[str]=None, category_id: Optional[str]=None) -> Dict[str, str]:
    summary_ru = fit_title(f'💳 {brand.upper()} {denom}', f'ПОДАРОЧНАЯ КАРТА {region_ru.upper()} | КОД | АВТОВЫДАЧА')
    summary_en = fit_title(f'{ascii_en(brand)} {denom}', f'Gift Card {region_en} | Code | Auto delivery')
    steps = [redeem_hint_ru] if redeem_hint_ru else ['Активируйте код в своём аккаунте сервиса (раздел «Пополнить / Redeem»).']
    ru, en = _desc([f'💳 {brand} {denom} — код подарочной карты, регион: {region_ru}.', '', '⚙️ Как получить:', '1. Оплатите заказ — код придёт в чат заказа.', f'2. {steps[0]}', '', '⚠️ Важно:', '• Карта работает только на аккаунте того же региона и валюты.', '• Код одноразовый, после выдачи вернуть его нельзя.', '', '🤖 Выдача автоматическая. Если бот задержится, продавец доведёт заказ вручную.'], [f'{ascii_en(brand)} {denom} - gift card code, region: {region_en}.', 'The code is sent to the order chat after payment.', 'The card works only on an account of the same region and currency.'], f'{ascii_en(brand)} {denom}')
    ru, en = _with_conditions(ru, en, category_id, brand, card_guide(category_id))
    return {'summary_ru': summary_ru, 'summary_en': summary_en, 'desc_ru': ru, 'desc_en': en, 'payment_msg_ru': 'Спасибо за покупку! 💳 Код карты придёт в этот чат автоматически через несколько минут.', 'payment_msg_en': 'Thank you! The card code will be sent to this chat automatically in a few minutes.'}
def mobile_payment_msg(fields_ru: str, fields_en: str, category_id: Optional[str]) -> Tuple[str, str]:
    guide = topup_guide(category_id) if category_id else None
    where_ru = 'Где найти: ' + ' '.join(guide.help_ru) + '\n' if guide and guide.help_ru else ''
    where_en = 'Where to find it: ' + ' '.join(guide.help_en) + '\n' if guide and guide.help_en else ''
    ru = f'Спасибо за покупку! 💎 Пришлите сюда одним сообщением: {fields_ru}.\n{where_ru}Как только данные придут, бот отправит пополнение и напишет статус.'
    en = f'Thank you! Please send to this chat in one message: {fields_en}.\n{where_en}'
    return (ru, en)
def mobile_texts(game: str, package: str, fields_ru: str, fields_en: str, category_id: Optional[str]=None) -> Dict[str, str]:
    summary_ru = fit_title(f'💎 {game.upper()} {package}', 'ДОНАТ ПО ID | АВТОВЫДАЧА')
    summary_en = fit_title(f'{ascii_en(game)} {ascii_en(package)}', 'Top-up by ID | Auto delivery')
    ru, en = _desc([f'💎 {game}: {package} — пополнение по игровому ID, без передачи пароля.', '', '⚙️ Как получить:', '1. Оплатите заказ.', f'2. Пришлите в чат заказа: {fields_ru}.', '3. Пополнение придёт на аккаунт, статус напишем в этот чат.', '', '⚠️ Важно:', '• Проверьте ID внимательно: пополнение на чужой ID вернуть нельзя.', '', '🤖 Выдача автоматическая. Если бот задержится, продавец доведёт заказ вручную.'], [f'{ascii_en(game)}: {ascii_en(package)} - top-up by in-game ID, no password needed.', f'After payment send to the order chat: {fields_en}.', 'Double-check the ID: a top-up sent to a wrong ID cannot be returned.'], ascii_en(game))
    ru, en = _with_conditions(ru, en, category_id, game, topup_guide(category_id) if category_id else None)
    pay_ru, pay_en_msg = mobile_payment_msg(fields_ru, fields_en, category_id)
    return {'summary_ru': summary_ru, 'summary_en': summary_en, 'desc_ru': ru, 'desc_en': en, 'payment_msg_ru': pay_ru, 'payment_msg_en': pay_en_msg}
def steam_topup_texts(currency: str, min_amount: Optional[float]=None, max_amount: Optional[float]=None) -> Dict[str, str]:
    limits_ru = limits_en = ''
    if min_amount and max_amount:
            limits_ru = f' В заказе от {min_amount:g} до {max_amount:g} {currency}.'
            limits_en = f' Order from {min_amount:g} to {max_amount:g} {currency}.'
    ru, en = _desc([f'💰 Пополнение кошелька Steam в {currency} по логину аккаунта. АВТОВЫДАЧА.', f'Цена указана за 1 {currency}: укажите нужную сумму в поле количества.{limits_ru}', '', '⚙️ Как получить:', '1. Оплатите заказ.', '2. Пришлите в чат заказа ЛОГИН Steam (не никнейм!) — его видно в Steam → Об аккаунте.', '3. Деньги придут на кошелёк, статус напишем в этот чат.', '', '⚠️ Важно:', f'• Валюта кошелька вашего аккаунта должна быть {currency}.', '• Пополнение на чужой логин вернуть нельзя — проверьте логин.', '', '🤖 Выдача автоматическая. Если бот задержится, продавец доведёт заказ вручную.'], [f'Steam wallet top-up in {currency} by account login. Price is per 1 {currency}.', f'{limits_en.strip()} After payment send your Steam LOGIN (not nickname) to the order chat.', f'Your wallet currency must be {currency}.'], f'Steam {currency}')
    return {'summary_ru': '', 'summary_en': '', 'desc_ru': ru, 'desc_en': en, 'payment_msg_ru': 'Спасибо за покупку! 💰 Пришлите сюда ЛОГИН вашего аккаунта Steam (не никнейм) — его видно в Steam → Об аккаунте. Бот пополнит кошелёк и напишет статус.', 'payment_msg_en': 'Thank you! Please send your Steam account LOGIN (not nickname) to this chat.'}
def stars_texts(stars: int) -> Dict[str, str]:
    ru, en = _desc([f'⭐ {stars} Telegram Stars на ваш аккаунт по @username. АВТОВЫДАЧА.', 'Вход в аккаунт и пароль не нужны.', '', '⚙️ Как получить:', '1. Оплатите заказ.', '2. Пришлите в чат заказа ваш @username в Telegram.', '3. Звёзды придут на аккаунт, статус напишем в этот чат.', '', '⚠️ Проверьте @username: звёзды на чужой аккаунт вернуть нельзя.', '', '🤖 Выдача автоматическая. Если бот задержится, продавец доведёт заказ вручную.'], [f'{stars} Telegram Stars to your account by @username. No login or password needed.', 'After payment send your Telegram @username to the order chat.'], f'{stars} Telegram Stars')
    return {'summary_ru': '', 'summary_en': '', 'desc_ru': ru, 'desc_en': en, 'payment_msg_ru': 'Спасибо за покупку! ⭐ Пришлите сюда ваш @username в Telegram — бот отправит звёзды.', 'payment_msg_en': 'Thank you! Please send your Telegram @username to this chat.'}
def premium_texts(months: int) -> Dict[str, str]:
    summary_ru = f'✈️ TELEGRAM PREMIUM {months} МЕС. | ПОДАРКОМ ПО @USERNAME | АВТОВЫДАЧА'
    summary_en = f'Telegram Premium {months} months | Gift by @username | Auto delivery'
    ru, en = _desc([f'✈️ Telegram Premium на {months} мес. — приходит подарком на ваш @username.', 'Вход в аккаунт и пароль не нужны.', '', '⚙️ Как получить:', '1. Оплатите заказ.', '2. Пришлите в чат заказа ваш @username в Telegram.', '3. Подписка придёт подарком, статус напишем в этот чат.', '', '⚠️ Проверьте @username: подарок на чужой аккаунт вернуть нельзя.', '', '🤖 Выдача автоматическая. Если бот задержится, продавец доведёт заказ вручную.'], [f'Telegram Premium for {months} months, sent as a gift to your @username.', 'No login or password needed. After payment send your @username to the order chat.'], f'Telegram Premium {months} months')
    return {'summary_ru': summary_ru, 'summary_en': summary_en, 'desc_ru': ru, 'desc_en': en, 'payment_msg_ru': 'Спасибо за покупку! ✈️ Пришлите сюда ваш @username в Telegram — бот отправит подарок.', 'payment_msg_en': 'Thank you! Please send your Telegram @username to this chat.'}