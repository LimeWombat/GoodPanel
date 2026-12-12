# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/listing_templates/templates_funpay.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from typing import Dict, List, Optional, Sequence, Tuple
from .inserts import steam_wallet
from .templates_title import Lang, Voice, _opt
_HEADINGS: Dict[Tuple[str, str], Dict[str, str]] = {('funpay', 'ru'): {'about': 'Что вы получаете', 'how': 'Как получить', 'note': 'Обратите внимание'}, ('funpay', 'en'): {'about': 'What you get', 'how': 'How to receive', 'note': 'Please note'}, ('ggsel', 'ru'): {'about': '✅ Преимущества', 'how': '🚀 Как получить', 'note': '⚠️ Регион аккаунта'}, ('ggsel', 'en'): {'about': '✅ Benefits', 'how': '🚀 How to receive', 'note': '⚠️ Account Region'}}
def _compose(voice: Voice, lang: Lang, intro: str, sections: Sequence[Tuple[str, List[str]]]) -> str:
    heads = _HEADINGS[voice, lang]
    bullet = '• ' if voice == 'funpay' else '- '
    order = ('about', 'how', 'note') if voice == 'funpay' else ('note', 'how', 'about')
    by_key = {k: [l for l in lines if l] for k, lines in sections}
    parts = [intro] if intro else []
    for key in order:
        lines = by_key.get(key)
        if not lines:
            continue
        else:
            if key == 'how':
                body = '\n'.join((f'{i}. {l}' for i, l in enumerate(lines, 1)))
            else:
                if key == 'note' and voice == 'ggsel':
                    body = '\n'.join((l for l in lines))
                else:
                    body = '\n'.join((f'{bullet}{l}' for l in lines))
            parts.append(f'{heads[key]}:\n{body}')
    return '\n\n'.join(parts)
def _steps(text: Optional[str]) -> List[str]:
    import re
    out = []
    for line in (text or '').splitlines():
        line = re.sub('^\\s*\\d+[.)]\\s*', '', line).strip()
        if line:
            out.append(line)
    return out
def _funpay_body(category: str, lang: Lang, ctx: dict) -> Optional[str]:
    # ***<module>._funpay_body: Failure detected at line number 76 and instruction offset 806: Different bytecode
    ru = lang == 'ru'
    v = 'funpay'
    name = ctx.get('name') or ('Товар' if ru else 'Product')
    edition = ctx.get('edition')
    region = ctx.get('region_label')
    if category == 'gamekeys':
        plat = ctx.get('platform') or 'Steam'
        svc = ctx.get('platform_service') or plat
        restr = ctx.get('restriction_summary')
        dlc = bool(ctx.get('dlc'))
        reg_line = None
        if region:
            reg_line = (f'Регион: {region}' if ru else f'Region: {region}') + (f' ({restr})' if restr else '')
        if ru:
            intro = f"Ключ {('дополнения' if dlc else 'активации')} {name} для {svc}. Приходит в чат заказа сразу после оплаты."
            about = [f'Ключ {name} ({plat})', _opt(edition, name, 'Издание: {}'), reg_line, 'Дополнение остаётся в вашей библиотеке после активации' if dlc else 'Игра остаётся в вашей библиотеке после активации']
        else:
            intro = f"{('DLC' if dlc else 'Activation')} key for {name} on {svc}. Sent to the order chat right after payment."
            about = [f'{name} key ({plat})', _opt(edition, name, 'Edition: {}'), reg_line, 'The DLC stays in your library after activation' if dlc else 'The game stays in your library after activation']
        return _compose(v, lang, intro, [('about', about), ('how', _steps(ctx.get('activation')))])
    else:
        if category == 'steam_gifts':
            if ru:
                return _compose(v, lang, f'{name} подарком в Steam. Бот добавит вас в друзья и отправит игру.', [('about', [f'Игра {name} в Steam', _opt(edition, name, 'Издание: {}'), f'Регион: {region}' if region else None]), ('how', ['Оплатите заказ и пришлите ссылку для добавления в друзья Steam (Friend Link).', 'Примите заявку в друзья от бота.', 'Примите подарок в клиенте Steam.'])])
            else:
                return _compose(v, lang, f'{name} as a Steam gift. The bot adds you as a friend and sends the game.', [('about', [f'{name} on Steam', _opt(edition, name, 'Edition: {}'), f'Region: {region}' if region else None]), ('how', ['Pay and send your Steam friend invite link.', "Accept the bot's friend request.", 'Accept the gift in the Steam client.'])])
        else:
            if category == 'giftcards':
                if ru:
                    return _compose(v, lang, f'Код подарочной карты {name}. Приходит в чат заказа сразу после оплаты.', [('about', [f'Код {name}', _opt(edition, name, 'Номинал: {}'), f'Регион: {region}' if region else None, 'Вход в ваш аккаунт не нужен']), ('how', ['Скопируйте код из чата заказа.', f'Откройте раздел активации кодов {name} (Redeem Code).', 'Введите код и подтвердите.'])])
                else:
                    return _compose(v, lang, f'{name} gift card code. Sent to the order chat right after payment.', [('about', [f'{name} code', _opt(edition, name, 'Value: {}'), f'Region: {region}' if region else None, 'No access to your account needed']), ('how', ['Copy the code from the order chat.', f'Open the {name} code redemption page.', 'Enter the code and confirm.'])])
            else:
                if category == 'mobile_topup':
                    field = ctx.get('input_label') or 'Player ID / UID'
                    login = ctx.get('input_method') == 'login'
                    if ru:
                        return _compose(v, lang, [(f'Пополнение {name}. Нужно указать {field}.', ['about', f'Пакет: {edition}' if edition else None, f'Регион или сервер: {region}' if region else None, f'Пополнение через вход в ваш аккаунт' if login else 'Пароль от аккаунта не нужен']), ('how', [f'Укажите {field} в заказе.', 'Оплатите.', 'Проверьте баланс в игре через несколько минут.'])])
                    else:
                        return _compose(v, lang, [(f'{name} top-up. You need to provide your {field}.', ['about', f'Package: {edition}' if edition else None, f'Region or server: {region}' if region else None, 'Credited by signing in to your account' if login else 'No account password needed']), ('how', [f'Enter your {field} in the order.', 'Pay.', 'Check your in-game balance in a few minutes.'])])
                else:
                    if category == 'subscriptions':
                        if ru:
                            return _compose(v, lang, f'Подписка {name}.', [('about', [_opt(edition, name, 'Срок: {}'), f'Регион: {region}' if region else None]), ('how', ['Оплатите заказ.', 'Следуйте инструкции из чата заказа.', 'Проверьте статус подписки в аккаунте.'])])
                        else:
                            return _compose(v, lang, f'{name} subscription.', [('about', [_opt(edition, name, 'Period: {}'), f'Region: {region}' if region else None]), ('how', ['Pay for the order.', 'Follow the instructions in the order chat.', 'Check the subscription status in your account.'])])
                    else:
                        if category == 'tg_stars':
                            pkg = ctx.get('edition')
                            if ru:
                                intro = f'Звёзды Telegram ({pkg} шт.) на ваш аккаунт по @username.' if pkg else 'Звёзды Telegram на ваш аккаунт по @username.'
                                return _compose(v, lang, intro, [('about', ['Нужен только публичный @username, вход в аккаунт не нужен', 'Звёздами платят в ботах и мини-приложениях, за подарки и реакции']), ('how', ['Укажите @username в заказе.', 'Оплатите.', 'Звёзды придут обычно за минуту.'])])
                            else:
                                intro = f'Telegram Stars ({pkg}) to your account by @username.' if pkg else 'Telegram Stars to your account by @username.'
                                return _compose(v, lang, intro, [('about', ['Only your public @username is needed, no login', 'Stars pay for bots, mini apps, gifts and reactions']), ('how', ['Enter your @username in the order.', 'Pay.', 'Stars usually arrive within a minute.'])])
                        else:
                            if category == 'tg_premium':
                                return _compose(v, lang, 'Telegram Premium подарком на ваш @username.', [('about', ['Пароль и вход в аккаунт не нужны', 'Лимиты выше, файлы до 4 ГБ, расшифровка голосовых, без рекламы в каналах']), ('how', ['Укажите @username в заказе.', 'Оплатите.', 'Примите подарок в Telegram.'])]) if ru else _compose(v, lang, 'Telegram Premium as a gift to your @username.', [('about', ['No password or login needed', 'Higher limits, 4 GB uploads, voice transcription, no ads in channels']), ('how', ['Enter your @username in the order.', 'Pay.', 'Accept the gift in Telegram.'])])
                            else:
                                if category == 'steam_topup':
                                    code, wallet = steam_wallet(ctx.get('currency'))
                                    cur = wallet[0 if ru else 1] if wallet else code
                                    if ru:
                                        return _compose(v, lang, f'Пополнение кошелька Steam по логину, валюта: {cur}.', [('about', ['Пароль не нужен, только логин Steam', 'Логин можно посмотреть на store.steampowered.com/account/', 'Деньги можно тратить на игры, DLC и Торговую площадку']), ('how', ['Укажите логин Steam (не ник) в заказе.', 'Оплатите.', 'Средства поступят на баланс в ближайшее время.'])])
                                    else:
                                        return _compose(v, lang, f'Steam wallet top-up by login, currency: {cur}.', [('about', ['No password, only your Steam login', 'Find your login at store.steampowered.com/account/', 'Funds work for games, DLC and the Community Market']), ('how', ['Enter your Steam login (not nickname) in the order.', 'Pay.', 'The balance is topped up shortly.'])])