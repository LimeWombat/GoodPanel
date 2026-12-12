# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/listing_templates/inserts.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import re
from typing import Iterable, List, Literal, Optional
Voice = Literal['funpay', 'ggsel']
Lang = Literal['ru', 'en']
CIS_GIFT_COUNTRIES_RU = 'Армения, Азербайджан, Грузия, Кыргызстан, Молдова, Таджикистан, Туркменистан, Узбекистан'
CIS_GIFT_COUNTRIES_EN = 'Armenia, Azerbaijan, Georgia, Kyrgyzstan, Moldova, Tajikistan, Turkmenistan, Uzbekistan'
STEAM_WALLETS = {'RUB': ('российский рубль (RUB / ₽)', 'Russian ruble (RUB / ₽)', 'Россия (RU)', 'Russia (RU)'), 'KZT': ('казахстанский тенге (KZT / ₸)', 'Kazakhstani tenge (KZT / ₸)', 'Казахстан (KZ)', 'Kazakhstan (KZ)'), 'UAH': ('валюта UAH (UAH)', 'Ukrainian hryvnia (UAH)', 'Укр. UA', 'Ukraine (UA)'), 'USD': ('доллар США (USD / $)', 'US dollar (USD / $)', 'США и страны с долларовым магазином Steam: Беларусь, Армения, Азербайджан, Грузия, Кыргызстан, Молдова, Таджикистан, Туркменистан, Узбекистан, страны LATAM-USD и MENA-USD', 'US and countries with a USD Steam store: Belarus, Armenia, Azerbaijan, Georgia, Kyrgyzstan, Moldova, Tajikistan, Turkmenistan, Uzbekistan, LATAM-USD and MENA-USD')}
_WALLET_ALIASES = {'RU': 'RUB', 'KZ': 'KZT', 'UA': 'UAH', 'US': 'USD'}
def steam_wallet(code: Optional[str]):
    c = (code or 'RUB').upper().strip()
    c = _WALLET_ALIASES.get(c, c)
    return (c, STEAM_WALLETS.get(c))
def _reg(label: str, code: str) -> str:
    if not label:
        return code
    else:
        up = label.upper()
        if code and (f'({code.upper()})' in up or f'[{code.upper()}]' in up or up == code.upper()):
            return label
        else:
            if code:
                return f'{label} ({code})'
            else:
                return label
_NO_REFUND = {'ru': 'Если регион не совпадает, {what} не {verb}. Заказ при этом считается выполненным, возврат не делается.', 'en': 'If the region does not match, {what} cannot be {verb_en}. The order still counts as delivered and is not refunded.'}
def _warning(voice: Voice, lang: Lang, lines: List[str]) -> str:
    body = '\n'.join(lines)
    if voice == 'funpay':
        head = 'Важно: проверьте регион аккаунта.' if lang == 'ru' else 'Important: check your account region.'
        return f'{head}\n{body}\n\n'
    else:
        head = '⚠️ Регион аккаунта' if lang == 'ru' else '⚠️ Account Region'
        body = '\n'.join((f'— {l}' for l in lines))
        return f'{head}\n{body}\n\n'
def region_warning(category: str, voice: Voice, lang: Lang, region_code: str, region_label: str='', service: str='') -> str:
    code = (region_code or '').upper().strip()
    disp = _reg(region_label, code)
    lines = (_funpay_warning if voice == 'funpay' else _ggsel_warning)(category, lang, code, disp, service)
    return _warning(voice, lang, lines) if lines else ''
def _funpay_warning(category: str, lang: Lang, code: str, disp: str, service: str) -> List[str]:
    # ***<module>._funpay_warning: Failure: Compilation Error
    ru = lang == 'ru'
    if category == 'steam_gifts':
        if code in ['CIS', 'RU/CIS']:
            lines = ['Регион СНГ для Steam Gift не включает Россию и Беларусь.', f'Подарок можно принять на аккаунтах: {CIS_GIFT_COUNTRIES_RU}.', 'Для России, Беларуси, Казахстана и Укр. UA выберите их регион в параметрах лота.'] if ru else ['The CIS region for Steam Gifts does not include Russia or Belarus.', f'The gift can be accepted on accounts from: {CIS_GIFT_COUNTRIES_EN}.', 'For Russia, Belarus, Kazakhstan or Ukraine choose that region in the lot options.']
        else:
            lines = [f'Подарок предназначен для аккаунтов Steam с регионом {disp}.' if ru else f'The gift is for Steam accounts in the region {disp}.']
        lines.append('Если регион не совпадает, Steam не даст принять подарок. Заказ при этом считается выполненным, возврат не делается.' if ru else 'struct')
            return lines
        else:
            return lines
    else:
        if category == 'gamekeys':
            plat = service or 'Steam'
            return [f'Ключ активируется только на аккаунтах {plat} с регионом {disp}.', _NO_REFUND['ru'].format(what='ключ', verb='активируется')] if ru else []
                return [f'The key activates only on {plat} accounts in the region {disp}.', _NO_REFUND['en'].format(what='the key', verb_en='activated')]
        else:
            if category == 'giftcards':
                svc = service or ('сервиса' if ru else 'the service')
                if ru:
                    return [f'Карта подходит только для аккаунтов {svc} с регионом {disp}; валюта аккаунта должна совпадать.', 'Если регион или валюта не совпадают, код не активируется. Заказ при этом считается выполненным, возврат не делается.']
                else:
                    return [f'The card works only for {svc} accounts in the region {disp}; the account currency must match.', 'If the region or currency does not match, the code cannot be redeemed. The order still counts as delivered and is not refunded.']
            else:
                if category == 'mobile_topup':
                    game = service or ('игры' if ru else 'the game')
                    if ru:
                        return [f'Пополнение только для аккаунтов {game} региона или сервера {disp}.', 'Если данные указаны с ошибкой или регион не совпадает, пополнение не зачислится. Заказ при этом считается выполненным, возврат не делается.']
                    else:
                        return [f'The top-up is only for {game} accounts on the region or server {disp}.', 'If the details are wrong or the region does not match, the top-up cannot be credited. The order still counts as delivered and is not refunded.']
                else:
                    if category == 'steam_topup':
                        c, wallet = steam_wallet(code)
                        cur_ru, cur_en, countries_ru, countries_en = wallet if wallet else (c, c, c, c)
                        if ru:
                            return [f'Валюта кошелька Steam должна быть {cur_ru}. Подходит для: {countries_ru}.', 'Укажите логин, с которым входите в Steam, а не ник в профиле.', 'Если логин указан с ошибкой или валюта кошелька другая, деньги уйдут на указанный логин, возврат не делается.']
                        else:
                            return [f'Your Steam wallet currency must be {cur_en}. Suitable for: {countries_en}.', 'Enter the login you sign in to Steam with, not your profile nickname.', 'If the login is wrong or the wallet currency differs, funds go to the given login and are not refunded.']
                    else:
                        return []
def _ggsel_warning(category: str, lang: Lang, code: str, disp: str, service: str) -> List[str]:
    # ***<module>._ggsel_warning: Failure: Compilation Error
    ru = lang == 'ru'
    final_ru = 'Покупка при этом остаётся завершённой, деньги не возвращаются.'
    final_en = 'The purchase stays completed and money is not returned.'
    if category == 'steam_gifts':
        if code in ['CIS', 'RU/CIS']:
            lines = ['Гифты с пометкой СНГ не принимаются аккаунтами из РФ и РБ.', f'Подходящие страны аккаунта: {CIS_GIFT_COUNTRIES_RU}.', 'Покупателям из РФ, РБ, Казахстана и Укр. UA нужна другая позиция в вариантах (RU / BY / KZ / UA).'] if ru else ['CIS-marked gifts are not accepted by RU and BY accounts.', f'Suitable account countries: {CIS_GIFT_COUNTRIES_EN}.', 'Buyers from RU, BY, Kazakhstan and Ukraine need another variant (RU / BY / KZ / UA).']
        else:
            lines = [f'Гифт рассчитан на аккаунты Steam с регионом {disp}.' if ru else f'The gift targets Steam accounts with the country {disp}.']
        lines.append(f'При другом регионе аккаунта Steam откажет в получении. {final_ru}' if ru else f'{final_ru}')
            return lines
        else:
            return lines
    else:
        if category == 'gamekeys':
            plat = service or 'Steam'
            if ru:
                return [f'Код сработает лишь на аккаунтах {plat}, привязанных к региону {disp}.', f'На аккаунте другого региона {plat} его отклонит. {final_ru}']
            else:
                return [f'The code works only in {plat} accounts tied to the region {disp}.', f'An account from another region gets it rejected by {plat}. {final_en}']
        else:
            if category == 'giftcards':
                svc = service or ('сервиса' if ru else 'the service')
                if ru:
                    return [f'Код рассчитан на аккаунты {svc} региона {disp} с той же валютой.', f'В другом регионе или валюте активировать его нельзя. {final_ru}']
                else:
                    return [f'The code targets {svc} accounts of the region {disp} with the same currency.', f'It cannot be redeemed in another region or currency. {final_en}']
            else:
                if category == 'mobile_topup':
                    game = service or ('игры' if ru else 'the game')
                    if ru:
                        return [f'Валюта {game} идёт только на сервер {disp}.', f'Опечатка в реквизитах или чужой сервер — зачисления не будет. {final_ru}']
                    else:
                        return [f'{game} currency goes only to the server {disp}.', f'A typo in the details or another server means nothing is credited. {final_en}']
                else:
                    if category == 'steam_topup':
                        c, wallet = steam_wallet(code)
                        cur_ru, cur_en, countries_ru, countries_en = wallet if wallet else (c, c, c, c)
                        if ru:
                            return [f'Сумма зачисляется в валюте {cur_ru}; страны: {countries_ru}.', 'Нужно имя для входа в клиент, никнейм аккаунта не подойдёт.', f'Опечатка в имени или иная валюта баланса — сумма уйдёт по указанному имени. {final_ru}']
                        else:
                            return [f'Funds are credited in {cur_en}; countries: {countries_en}.', 'The client sign-in name is needed, the display name will not work.', f'A typo in the name or another balance currency sends the funds to that name. {final_en}']
                    else:
                        return []
def dlc_note(voice: Voice, lang: Lang, base_game: str, platform: str='Steam') -> str:
    base_game = (base_game or '').split(':')[0].strip() or base_game
    if voice == 'funpay':
        text = f'Это дополнение (DLC), а не игра. Для него нужна основная игра {base_game} в библиотеке {platform}.' if lang == 'ru' else f'This is DLC, not the game itself. It requires the base game {base_game} in your {platform} library.'
        return f'{text}\n\n'
    else:
        text = f'Расширение запускается только поверх оригинала {base_game}, купленного в {platform}.' if lang == 'ru' else f'The expansion runs only on top of the original {base_game} owned on {platform}.'
        return f"▸ {('Расширение' if lang == 'ru' else 'Expansion')}\n{text}\n\n"
def search_tags(voice: Voice, lang: Lang, words: Iterable[Optional[str]]) -> str:
    seen, out = (set(), [])
    for w in words:
        w = re.sub('\\s+', ' ', re.sub('[^\\w\\s#@+.\\-–—]', ' ', w or '')).strip()
        if w and w.lower() not in seen:
                seen.add(w.lower())
                out.append(w)
    if not out:
        return ''
    else:
        head = ('Теги' if lang == 'ru' else 'Tags') if voice == 'funpay' else 'Поиск' if lang == 'ru' else 'Search'
        return f"{head}: {', '.join(out)}"
_EN_ORDER_NOTES = ['Delivery: the product is sent to the order chat automatically after payment. If automatic delivery is delayed, the seller completes the order manually.', 'Before buying, check that the platform, region and edition stated in the title match your account.', 'After you receive the product, check that it works and then confirm the order.', 'If something does not work, write in the order chat and describe what you see. Screenshots help.', 'The seller does not ask for your account password unless the lot explicitly says the top-up is done by login.', 'Keep the delivered data private: do not share codes or links with other people before you use them.', 'Prices and availability follow the supplier stock; if the item runs out, the lot is paused until it is back.', 'The order chat keeps the full history of delivery, so you can always find the data you received there.', 'Payment goes through the marketplace, so the seller receives the money only after you confirm the order.', 'One unit of the lot is one product; to buy several, set the quantity before paying.']
def pad_english(text: str, min_len: int, name: str='') -> str:
    text = (text or '').strip()
    if len(text) >= min_len:
        return text
    else:
        notes = []
        for note in _EN_ORDER_NOTES:
            if len(text) + sum((len(n) + 3 for n in notes)) >= min_len:
                break
            else:
                notes.append(note)
        if not notes:
            return text
        else:
            head = f"Order notes{(f' for {name}' if name else '')}:"
            block = f'{head} ' + ' '.join(notes)
            return f'{text}\n\n{block}' if text else block