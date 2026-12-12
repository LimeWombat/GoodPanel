# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/plati_listing/texts.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import hashlib
import re
from typing import Any, Dict, Iterable, List, Sequence
from app.services.funpay_listing.texts import REGION_FULL_EN, REGION_FULL_RU, REGION_ORDER, ascii_en
NAME_MAX = 80
_FORBIDDEN = re.compile('[_#*!+%™®©]')
KEY_REGION_TITLE = {'CIS': 'РФ и СНГ', 'GLOBAL': 'ВЕСЬ МИР', 'RU': 'РФ'}
KEY_REGION_TITLE_EN = {'CIS': 'RU and CIS', 'GLOBAL': 'Global', 'RU': 'RU'}
KEY_REGION_RU = {'CIS': 'Россия и страны СНГ', 'GLOBAL': 'весь мир, включая Россию', 'RU': 'Россия'}
KEY_REGION_EN = {'CIS': 'Russia and CIS', 'GLOBAL': 'worldwide incl. Russia', 'RU': 'Russia'}
REGION_SHORT = {'RU': 'RU', 'KZ': 'KZ', 'UA': 'UA', 'BY': 'BY', 'TR': 'TR', 'AR': 'AR', 'CIS': 'СНГ'}
REGION_SHORT_EN = {**REGION_SHORT, **{'CIS': 'CIS'}}
def pick(seed: str, slot: str, options: Sequence[Any]) -> Any:
    digest = hashlib.md5(f'{seed}|{slot}'.encode('utf-8')).hexdigest()
    return options[int(digest[:8], 16) % len(options)]
def clean_name(text: str) -> str:
    t = re.sub('\\s*:\\s*', ' - ', text or '')
    t = _FORBIDDEN.sub(' ', t)
    return re.sub('\\s+', ' ', t).strip(' -')
def fit_name(emoji: str, game: str, parts: Sequence[str], optional: str='', max_len: int=NAME_MAX) -> str:
    game = clean_name(game)
    tail = ' | '.join((p for p in parts if p))
    head = f'{emoji} ' if emoji else ''
    short_game = re.sub('(?i)\\s+edition\\b', '', game).strip()
    for name, extra in [(game, f' | {optional}' if optional else ''), (game, ''), (short_game, '')]:
        full = f'{head}{name} | {tail}{extra}'
        if len(full) <= max_len:
            return full
    game = short_game
    room = max_len - len(head) - len(tail) - 4
    cut = game[:max(room, 1)].rstrip(' -')
    return f'{head}{cut}… | {tail}'
def what_you_get(kind_ru: str, kind_en: str, name: str, base: bool) -> tuple:
    extra_ru = ', стандартное (базовое) издание, без дополнений' if base else ', ровно в этой комплектации'
    extra_en = ', standard (base) edition without add-ons' if base else ', exactly this edition'
    return (f'📦 Вы получите: {kind_ru} — {name}{extra_ru}.', f'📦 You receive: {kind_en} - {name}{extra_en}.')
def with_about(desc: str, lines: Sequence[str]) -> str:
    if not lines:
        return desc
    else:
        head, sep, rest = desc.partition('\n\n')
        block = '\n'.join(lines)
        if sep:
            return '\n\n'.join((x for x in (head, block, rest) if x))
        else:
            return f'{desc}\n\n{block}'
def unique_names(specs: Iterable[Any], taken: Iterable[str]=()) -> List[str]:
    # ***<module>.unique_names: Failure: Different control flow
    used_ru = {n.casefold() for n in taken if n}
    used_en = set(used_ru)
    renamed = []
    for spec in specs:
        for attr, used in [('name_ru', used_ru), ('name_en', used_en)]:
            name = getattr(spec, attr)
            fresh, n = (name, 2)
            while fresh.casefold() in used:
                tail = f' | {n}'
                body = name if len(name) + len(tail) <= NAME_MAX else name[:NAME_MAX - len(tail) - 1].rstrip(' |-') + '…'
                fresh, n = (body + tail, n + 1)
                if fresh.casefold() in used:
                    continue
            if fresh != name:
                setattr(spec, attr, fresh)
                renamed.append(spec.key)
            used.add(fresh.casefold())
    return sorted(set(renamed))
_GIFT_KIND_RU = ('Steam гифт', 'Гифт Steam', 'Подарок Steam')
_GIFT_INTRO = (('🎁 {name} приходит подарком от нашего бота в Steam и остаётся в вашей библиотеке.', '{name} is sent as a gift from our Steam bot and stays in your library.'), ('🎁 Это подарочная копия {name}: бот отправит её вам в Steam, после принятия игра навсегда ваша.', 'This is a gift copy of {name}: our bot sends it to you on Steam, once accepted it is yours for good.'), ('🎁 {name} — официальный подарок Steam. Отправляет наш бот, игра добавляется в библиотеку вашего аккаунта.', '{name} is an official Steam gift. Our bot sends it and the game is added to your account library.'))
_GIFT_REGION_HEAD = ('🌍 Для каких аккаунтов (выберите свой регион в параметрах заказа):', '🌍 Регион аккаунта — выберите его в параметрах заказа:', '🌍 Подходит для аккаунтов из регионов (нужный отметьте при оплате):')
_GIFT_REGION_WARN = ('Если регион выбран неверно, Steam не даст принять подарок, а заказ будет считаться выполненным.', 'С неверным регионом Steam не позволит принять подарок, а заказ всё равно будет считаться выполненным.')
_GIFT_STEPS_HEAD = ('📝 Что сделать до оплаты:', '📝 Перед оплатой:', '📝 Подготовьте до покупки:')
_GIFT_STEPS = (('1. В Steam откройте Друзья → Добавить друга.', '2. Скопируйте ссылку для быстрого приглашения (вида s.team/p/…).', '3. Вставьте её в поле заказа.'), ('1. Steam → Друзья → Добавить друга.', '2. Там есть ссылка для быстрого приглашения вида s.team/p/… — скопируйте её.', '3. Вставьте ссылку в поле заказа на этой странице.'))
_GIFT_AFTER = ('🤖 После оплаты бот пришлёт заявку в друзья, а затем подарок — примите оба.', '🤖 Сразу после оплаты придёт заявка в друзья от бота, следом — подарок. Примите и то, и другое.', '🤖 После оплаты: примите заявку в друзья от нашего бота, затем примите подарок.')
_PROGRESS = ('Ход выдачи виден на странице покупки, вопросы — в переписке по заказу.', 'Статус выдачи показан на странице покупки; если что-то непонятно — напишите в переписку по заказу.', 'За выдачей можно следить на странице покупки, а задать вопрос — в переписке по заказу.')
_GIFT_ADD_INFO = (('Пароль от аккаунта Steam не нужен. Принятый подарок вернуть нельзя.', 'No Steam password is needed. A gift cannot be returned once it is accepted.'), ('Мы не спрашиваем пароль от Steam. Подарок, который вы приняли, вернуть нельзя.', 'We never ask for your Steam password. An accepted gift cannot be returned.'))
def gift_texts(game: str, nova_name: str, regions: List[str], base: bool, seed: str='') -> Dict[str, str]:
    seed = seed or nova_name
    ordered = [r for r in REGION_ORDER if r in regions]
    short_ru = ' '.join((REGION_SHORT[r] for r in ordered))
    short_en = ' '.join((REGION_SHORT_EN[r] for r in ordered))
    en_game = ascii_en(nova_name) or nova_name
    name_ru = fit_name('🎁', nova_name, [pick(seed, 'kind', _GIFT_KIND_RU), 'АВТОВЫДАЧА'], short_ru)
    name_en = fit_name('🎁', en_game, ['Steam Gift', 'Auto delivery'], short_en)
    get_ru, get_en = what_you_get('подарок Steam', 'Steam gift', nova_name, base)
    intro_ru, intro_en = pick(seed, 'intro', _GIFT_INTRO)
    add_ru, add_en = pick(seed, 'add', _GIFT_ADD_INFO)
    regions_ru = '\n'.join((f'• {REGION_FULL_RU[r]}' for r in ordered))
    regions_en = '\n'.join((f'- {REGION_FULL_EN[r]}' for r in ordered))
    desc_ru = '\n'.join([get_ru, '', intro_ru.format(name=nova_name), '', pick(seed, 'region_head', _GIFT_REGION_HEAD), regions_ru, pick(seed, 'region_warn', _GIFT_REGION_WARN), 'Где посмотреть регион: Steam → Об аккаунте → Страна.', '', pick(seed, 'steps_head', _GIFT_STEPS_HEAD), *pick(seed, 'steps', _GIFT_STEPS), '', pick(seed, 'after', _GIFT_AFTER), pick(seed, 'progress', _PROGRESS)])
    desc_en = '\n'.join([get_en, '', intro_en.format(name=en_game), '', 'Account regions (choose yours in the order options):', regions_en, 'With a wrong region Steam does not let you accept the gift, and the order still counts as delivered.', '', 'Before paying: Steam - Friends - Add a Friend, copy the quick invite link (s.team/p/...) and paste it into the order field.', 'After paying: accept the friend request from our bot, then accept the gift.', 'Delivery progress is shown on the purchase page; questions go to the order chat.'])
    return {'name_ru': name_ru, 'name_en': name_en, 'desc_ru': desc_ru, 'desc_en': ascii_en(desc_en), 'add_info_ru': add_ru, 'add_info_en': add_en}
def key_region_block(ggsel_description: str) -> List[str]:
    # ***<module>.key_region_block: Failure: Different bytecode
    lines = (ggsel_description or '').splitlines()
    for i, line in enumerate(lines):
        if not line.strip().startswith('⚠️ Регион'):
            continue
        else:
            block = []
            for nxt in lines[i + 1:]:
                if not nxt.strip():
                    return block
                else:
                    block.append(nxt.strip())
            return block
    return []
_KEY_KIND_RU = ('Steam ключ', 'Ключ Steam')
_KEY_INTRO = (('{emoji} Код активации {name} для Steam. Ключ появляется на странице покупки после оплаты (обычно за пару минут, если нет — обновите страницу).', 'Steam activation code for {name}. The key appears on the purchase page after payment (usually within a couple of minutes, refresh the page if not).'), ('{emoji} Ключ Steam для {name}. После оплаты он показывается на странице покупки — обычно через пару минут; если не видно, обновите страницу.', 'Steam key for {name}. After payment it is shown on the purchase page, usually in a couple of minutes; refresh the page if it is not there yet.'), ('{emoji} {name}: цифровой ключ для активации в Steam. Выдаётся автоматически на странице покупки, как правило в течение нескольких минут после оплаты.', '{name}: a digital key to activate on Steam. It is delivered automatically on the purchase page, as a rule within a few minutes after payment.'))
_KEY_REGION_HEAD = ('🌍 Где активируется:', '🌍 Регион активации:', '🌍 Для каких аккаунтов:')
_KEY_STEPS_HEAD = ('⚙️ Активация:', '⚙️ Как активировать:', '⚙️ Порядок активации:')
_KEY_STEPS = (('1. Скопируйте ключ со страницы покупки.', '2. В Steam: Игры → Активировать продукт в Steam.', '3. Вставьте ключ и подтвердите — игра появится в библиотеке.'), ('1. Откройте страницу покупки и скопируйте ключ.', '2. В клиенте Steam выберите Игры → Активировать продукт в Steam.', '3. Вставьте ключ — после подтверждения игра добавится в библиотеку.'))
_KEY_END = ('Ключ одноразовый. Если Steam выдаёт ошибку, пришлите её снимок в переписку по заказу.', 'Ключ активируется один раз. Если Steam покажет ошибку — пришлите снимок экрана в переписку по заказу.', 'Ключ можно активировать только один раз. При ошибке Steam приложите её снимок в переписке по заказу.')
_KEY_ADD_INFO = (('Выданный ключ вернуть нельзя: проверьте регион своего аккаунта до оплаты.', 'A delivered key cannot be returned: check your account region before paying.'), ('Ключ после выдачи не возвращается — заранее убедитесь, что регион аккаунта подходит.', 'A key cannot be returned after delivery, so make sure your account region fits beforehand.'))
def key_texts(game: str, edition: str, region: str, is_dlc: bool, base: bool, region_lines: Sequence[str]=(), seed: str='') -> Dict[str, str]:
    emoji = '🧩' if is_dlc else '🔑'
    full = f'{game} {edition}'.strip()
    seed = seed or f'{full}|{region}'
    kind = pick(seed, 'kind', _KEY_KIND_RU) + (' DLC' if is_dlc else '')
    name_ru = fit_name(emoji, full, [kind, 'АВТОВЫДАЧА', KEY_REGION_TITLE[region]])
    full_en = ascii_en(full) or full
    name_en = fit_name(emoji, full_en, ['Steam Key DLC' if is_dlc else 'Steam Key', 'Auto delivery', KEY_REGION_TITLE_EN[region]])
    get_ru, get_en = what_you_get('ключ Steam', 'Steam key', full, base)
    intro_ru, intro_en = pick(seed, 'intro', _KEY_INTRO)
    add_ru, add_en = pick(seed, 'add', _KEY_ADD_INFO)
    activation_ru = list(region_lines) or [f'Регион активации: {KEY_REGION_RU[region]}.', 'Перед покупкой убедитесь, что регион вашего аккаунта подходит.']
    dlc_ru = ['Это дополнение: основная игра должна быть на том же аккаунте Steam.', ''] if is_dlc else []
    dlc_en = ['This is an add-on: the base game must be on the same Steam account.', ''] if is_dlc else []
    desc_ru = '\n'.join([get_ru, '', intro_ru.format(emoji=emoji, name=full), '', pick(seed, 'region_head', _KEY_REGION_HEAD), *activation_ru, '', *dlc_ru, pick(seed, 'steps_head', _KEY_STEPS_HEAD), *pick(seed, 'steps', _KEY_STEPS), '', pick(seed, 'end', _KEY_END)])
    desc_en = '\n'.join([get_en, '', intro_en.format(name=full_en), '', f'Activation region: {KEY_REGION_EN[region]}. Make sure your account region fits before buying.', '', *dlc_en, 'Activation: Steam - Games - Activate a Product on Steam, paste the key and confirm.', 'The key is single-use. If Steam shows an error, send a screenshot to the order chat.'])
    return {'name_ru': name_ru, 'name_en': name_en, 'desc_ru': desc_ru, 'desc_en': ascii_en(desc_en), 'add_info_ru': add_ru, 'add_info_en': add_en}
_MOB_INTRO = (('🎮 Пополнение {name}: выберите пакет, укажите данные аккаунта — донат придёт прямо в игру.', '{name} top-up: pick a package, enter your account details and it arrives straight in the game.'), ('🎮 {name} — игровая валюта и наборы зачисляются на ваш аккаунт по данным, которые вы укажете при заказе.', '{name}: in-game currency and bundles are credited to your account by the details you enter in the order.'), ('🎮 Донат в {name} без входа в аккаунт: нужны только данные, которые вы укажете в параметрах заказа.', 'A {name} top-up without logging in: only the details you enter in the order options are needed.'))
_MOB_STEPS_HEAD = ('📝 Как заказать:', '📝 Перед оплатой:', '📝 Что сделать:')
_MOB_STEPS = (('1. Выберите нужный пакет в параметрах заказа.', '2. Укажите данные аккаунта: {fields}.', '3. Проверьте их ещё раз и оплатите.'), ('1. В параметрах заказа отметьте пакет.', '2. Заполните поля: {fields}.', '3. Убедитесь, что данные верны, и переходите к оплате.'))
_MOB_AFTER = ('🤖 После оплаты заказ уходит в обработку, начисление видно на странице покупки и в игре.', '🤖 Сразу после оплаты начинается зачисление; ход выполнения виден на странице покупки.', '🤖 Оплаченный заказ зачисляется автоматически: статус показан на странице покупки.')
_MOB_WARN = ('Игровая валюта зачисляется на тот аккаунт, который указан в заказе: ошибка в данных не исправляется.', 'Зачисление идёт на указанные вами данные. Если ошиблись в ID или сервере, вернуть донат не получится.')
_MOB_ADD_INFO = (('Пароль от игры не нужен. Зачисленный донат вернуть нельзя: проверьте ID и сервер до оплаты.', 'No game password is needed. A credited top-up cannot be returned: check your ID and server before paying.'), ('Мы не просим пароль от аккаунта. После зачисления возврат невозможен, поэтому сверьте данные перед оплатой.', 'We do not ask for your password. Refunds are impossible after crediting, so check the details before paying.'))
_LOGIN_ADD_INFO = (('Для этого доната нужен вход в аккаунт: логин и пароль вводятся только в параметрах заказа.', 'This top-up needs an account login: the login and password go only into the order options.'),)
def mobile_delivers(game: str) -> str:
    return f'игровую валюту или набор {clean_name(game)} на ваш аккаунт, пакет выбираете сами'
def mobile_texts(game: str, tag_ru: str, tag_en: str, field_titles_ru: Sequence[str], login: bool=False, region_label: str='', seed: str='') -> Dict[str, str]:
    seed = seed or game
    en_game = ascii_en(game) or game
    tag_ru = re.sub('\\s*\\+\\s*', ' и ', (tag_ru or '').strip(' |'))
    tag_en = re.sub('\\s*\\+\\s*', ' and ', (tag_en or '').strip(' |'))
    tag_ru = re.sub('(?i)логин\\s*:\\s*пароль', 'логину и паролю', tag_ru).replace(':', ' ')
    tag_en = re.sub('(?i)login\\s*:\\s*pass(word)?', 'login and password', tag_en).replace(':', ' ')
    name_ru = fit_name('🎮', game, ['Донат', tag_ru, 'АВТОВЫДАЧА'], region_label)
    name_en = fit_name('🎮', en_game, ['Top-up', tag_en, 'Auto delivery'])
    get_ru = f'📦 Вы получите: {mobile_delivers(game)}.'
    get_en = f'📦 You receive: in-game currency or a bundle for {clean_name(en_game)} on your account, you pick the package.'
    intro_ru, intro_en = pick(seed, 'intro', _MOB_INTRO)
    add_ru, add_en = pick(seed, 'add', _LOGIN_ADD_INFO if login else _MOB_ADD_INFO)
    fields = ', '.join(field_titles_ru) or 'ID игрока'
    steps = [s.format(fields=fields) for s in pick(seed, 'steps', _MOB_STEPS)]
    desc_ru = '\n'.join([get_ru, '', intro_ru.format(name=game), '', pick(seed, 'steps_head', _MOB_STEPS_HEAD), *steps, '', pick(seed, 'after', _MOB_AFTER), pick(seed, 'warn', _MOB_WARN), pick(seed, 'progress', _PROGRESS)])
    desc_en = '\n'.join([get_en, '', intro_en.format(name=en_game), '', 'How to order: choose a package in the order options, enter the account details the form asks for (ID, server) and check them before paying.', 'After paying the top-up is credited automatically; progress is shown on the purchase page.', 'The top-up goes to the account you enter: a mistake in the ID or server cannot be fixed afterwards.', 'Questions go to the order chat.'])
    return {'name_ru': name_ru, 'name_en': name_en, 'desc_ru': desc_ru, 'desc_en': ascii_en(desc_en), 'add_info_ru': add_ru, 'add_info_en': add_en}