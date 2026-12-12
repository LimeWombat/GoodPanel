# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/listing_templates/templates.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import re
from typing import Optional, Sequence
from .inserts import steam_wallet
from .templates_funpay import _funpay_body
from .templates_title import Lang, Voice, format_region_tag
from .templates_title import title
CATEGORIES = ('gamekeys', 'steam_gifts', 'giftcards', 'mobile_topup', 'subscriptions', 'tg_stars', 'tg_premium', 'steam_topup')
TOPUP_METHODS = {'login': (('по логину и паролю', 'by login and password'), ('через вход в аккаунт', 'via account sign-in')), 'riot_id': (('по Riot ID', 'by Riot ID'), ('Riot ID', 'Riot ID')), 'support_id': (('по Support ID', 'by Support ID'), ('Support ID', 'Support ID')), 'player_server_id': (('по ID и серверу', 'by ID and server'), ('ID + сервер', 'ID + server')), 'uid': (('по UID', 'by UID'), ('UID', 'UID'))}
def topup_method(input_method: Optional[str], voice: Voice, lang: Lang) -> str:
    fp, gg = TOPUP_METHODS.get(input_method or 'uid', TOPUP_METHODS['uid'])
    words = fp if voice == 'funpay' else gg
    return words[0 if lang == 'ru' else 1]
_GGSEL_ACTIVATION = {'Steam': ('Запустите клиент Steam и войдите в профиль.\nОткройте «Игры» → «Активировать продукт в Steam...» (или «+ Добавить игру» в левом нижнем углу).\nВставьте код, игра появится в библиотеке.', "Launch the Steam client and sign in.\nClick '+ Add a Game' at the bottom left, then 'Activate a Product on Steam'.\nPaste the code; the game shows up in your library."), 'Rockstar': ('Откройте Rockstar Games Launcher или socialclub.rockstargames.com.\nЧерез иконку профиля выберите «Погасить код».\nВставьте код и подтвердите.', 'Open Rockstar Games Launcher or socialclub.rockstargames.com.\nUse the profile icon and pick Redeem Code.\nPaste the code and confirm.'), 'Xbox': ('Зайдите на redeem.microsoft.com под своей учётной записью Microsoft.\nВставьте 25-символьный код.\nПодтвердите, продукт привяжется к учётной записи.', 'Go to redeem.microsoft.com with your Microsoft account.\nPaste the 25-character code.\nConfirm; the product is linked to your account.'), 'PlayStation': ('На консоли или на store.playstation.com откройте меню профиля.\nНайдите пункт «Погашение кодов».\nВставьте 12-значный код ваучера.', 'On the console or store.playstation.com open the profile menu.\nFind Redeem Codes.\nPaste the 12-digit voucher code.'), 'EA App': ('Запустите EA app и войдите в профиль.\nВ разделе «Библиотека» выберите «Активировать код».\nВставьте код и дождитесь загрузки.', 'Start the EA app and sign in.\nIn Library pick Redeem Code.\nPaste the code and wait for the download.'), 'GOG': ('Зайдите на gog.com/redeem или откройте GOG GALAXY.\nВставьте код.\nИгра без DRM появится в профиле.', 'Go to gog.com/redeem or open GOG GALAXY.\nPaste the code.\nThe DRM-free game appears in your profile.')}
def ggsel_activation(platform: str, lang: Lang) -> str:
    steps = _GGSEL_ACTIVATION.get(platform) or _GGSEL_ACTIVATION['Steam']
    return steps[0 if lang == 'ru' else 1]
def giftcard_redeem_hint(note: Optional[str]) -> tuple:
    import re as _re
    text = note or ''
    m = _re.search('\\bfor\\s+([A-Za-z0-9-]+\\.(?:com|net|org|gg))\\b', text)
    return (m.group(1) if m else None, 'receive a link' in text.lower())
def _giftcard_steps_ru(name: str, site: Optional[str], link: bool) -> str:
    if link:
        return f'1. Откройте ссылку активации со страницы заказа.\n2. Войдите в свой аккаунт {name}.\n3. Подтвердите активацию — подписка подключится к аккаунту.'
    else:
        if site:
            return f'1. Скопируйте цифровой код на странице заказа.\n2. Откройте сайт {site} и выберите {name}.\n3. Укажите ваш игровой ID и вставьте код в разделе активации.\n4. Подтвердите — валюта поступит на игровой аккаунт.'
        else:
            return f'1. Скопируйте цифровой код на странице заказа.\n2. Войдите в свой аккаунт {name}.\n3. Откройте раздел «Активировать код» (Redeem Code).\n4. Вставьте полученный цифровой код и подтвердите активацию.'
def describe(category: str, voice: Voice, lang: Lang, **ctx) -> str:
    body = (_funpay_body if voice == 'funpay' else _ggsel_body)(category, lang, ctx)
    if body is not None and voice != 'funpay' and (category in ('gamekeys', 'steam_gifts')):
                line = what_you_get_line(category, lang, ctx.get('name') or '', key_id=ctx.get('edition'), platform=ctx.get('platform') or 'Steam', dlc=bool(ctx.get('dlc')))
                body = with_what_you_get(body, line)
    return body if body is not None else ctx.get('name') or ''
MAX_LISTED_COUNTRIES = 12
def _short_country_list(items: Sequence, lang: Lang) -> str:
    if not items or len(items) > MAX_LISTED_COUNTRIES:
        return ''
    else:
        from app.services.region_restriction_service import RegionRestrictionService
        return ', '.join((RegionRestrictionService.format_country(c, lang=lang) for c in items))
WHAT_YOU_GET_PREFIX = {'ru': '📦 Вы получите:', 'en': '📦 You receive:'}
_EDITION_MARKERS = re.compile('(?i)edition|editon|издани|pack|license|bundle|collection|dlc|upgrade|deluxe|gold|ultimate|goty|game of the year|anniversary|premium|complete|definitive|season pass|\\bpass\\b')
def _humanize_key_id(key_id: str) -> str:
    return ' '.join((w.upper() if len(w) <= 2 else w.capitalize() for w in key_id.replace('_', ' ').split()))
def what_you_get_line(category: str, lang: Lang, name: str, key_id: Optional[str]=None, platform: str='Steam', choice: Optional[Sequence[str]]=None, dlc: bool=False) -> str:
    ru = lang == 'ru'
    prefix = WHAT_YOU_GET_PREFIX[lang]
    if category == 'steam_gifts':
        kind = 'подарок Steam' if ru else 'Steam gift'
    else:
        if dlc:
            kind = f'ключ {platform} на дополнение (DLC)' if ru else f'{platform} DLC key'
        else:
            kind = f'ключ {platform}' if ru else f'{platform} key'
    if choice:
        opts = ' / '.join(choice)
        if ru:
            return f'{prefix} {kind} — {name}, вариант, выбранный в параметрах: {opts}.'
        else:
            return f'{prefix} {kind} — {name}, the option you pick: {opts}.'
    else:
        if dlc and category == 'steam_gifts':
            if ru:
                return f'{prefix} {kind} — дополнение (DLC) {name}. Самой игры в подарке нет: для дополнения нужна основная игра в вашей библиотеке Steam.'
            else:
                return f'{prefix} {kind} — {name} (DLC). The base game is not included: you need it in your Steam library.'
        else:
            if dlc:
                return f'{prefix} {kind} — {name}.'
            else:
                kid = (key_id or '').strip().lower()
                base_kid = kid in ['', 'base', 'standard', 'standard_edition'] or category == 'steam_gifts'
                if category == 'gamekeys' and (not base_kid) and (not dlc):
                    edition = _humanize_key_id(kid)
                    if ru:
                        return f'{prefix} {kind} — {name} {edition}.'
                    else:
                        return f'{prefix} {kind} — {name} {edition}.'
                else:
                    if _EDITION_MARKERS.search(name):
                        if ru:
                            return f'{prefix} {kind} — {name}, ровно в этой комплектации.'
                        else:
                            return f'{prefix} {kind} — {name}, exactly this package.'
                    else:
                        if ru:
                            return f'{prefix} {kind} — {name}, стандартное (базовое) издание, без дополнений.'
                        else:
                            return f'{prefix} {kind} — {name}, Standard (base) edition, no extras.'
def with_what_you_get(description: str, line: str) -> str:
    body = description or ''
    for prefix in WHAT_YOU_GET_PREFIX.values():
        if body.startswith(prefix):
            body = body.split('\n\n', 1)[1] if '\n\n' in body else ''
            break
    return f'{line}\n\n{body}' if body else line
_GIFT_REGION_CODES = ('RU', 'KZ', 'UA', 'TR', 'AR', 'CIS')
def _single_gift_region(ctx: dict) -> Optional[str]:
    if ctx.get('available_regions'):
        return
    else:
        found = re.findall('(?<![A-Z])([A-Z]{2,3})(?![A-Z])', str(ctx.get('region_label') or ''))
        codes = {c for c in found if c in _GIFT_REGION_CODES}
        return codes.pop() if len(codes) == 1 else None
def _ggsel_body(category: str, lang: Lang, ctx: dict) -> Optional[str]:
    # ***<module>._ggsel_body: Failure: Compilation Error
    ru = lang == 'ru'
    name = ctx.get('name') or ('Продукт' if ru else 'Item')
    region = ctx.get('region_label')
    if category == 'steam_gifts':
        if ru:
            all_canonical_regions = [('RU', 'Россия (RU)'), ('KZ', 'Казахстан (KZ)'), ('UA', 'Укр. UA (UA)'), ('TR', 'Турция (TR)'), ('AR', 'Аргентина (AR)'), ('CIS', 'СНГ — без России, Беларуси и Укр. UA (AM, AZ, GE, KG, MD, TJ, TM, UZ)')]
            av_regs = ctx.get('available_regions')
            if av_regs and isinstance(av_regs, list):
                present_codes = {str(r.get('code') or r.get('region') if isinstance(r, dict) else r).strip().upper() for r in av_regs}
                present_codes = {'CIS' if c in ['CIS', 'RU/CIS'] else c for c in present_codes}
                reg_labels = [label for code, label in all_canonical_regions if code in present_codes]
                if not reg_labels:
                    reg_labels = [label for _, label in all_canonical_regions]
            else:
                reg_labels = [label for _, label in all_canonical_regions]
            regions_str = ', '.join(reg_labels)
            only = _single_gift_region(ctx)
            if only:
                only_label = dict(all_canonical_regions)[only]
                warn = f'⚠️ Этот лот ТОЛЬКО для аккаунтов Steam региона {only_label}. Выбрать другой регион нельзя. Если ваш аккаунт другого региона, Steam не даст принять подарок — не оплачивайте, подберите лот своего региона.'
                avail_line = f'🌍 Доступно: только {only_label}.'
            else:
                warn = '⚠️ Перед оплатой выберите в параметрах регион своего аккаунта Steam. Если регион не совпадёт, Steam не даст принять подарок, а заказ будет считаться выполненным.'
                avail_line = f'🌍 Доступно: {regions_str}.'
            return f'🎁 {name} — подарок в Steam, выдаётся автоматически\n\n{warn}\n\n{avail_line}\n\n🚀 Как получить\n1. Вставьте ссылку для быстрого добавления в друзья Steam (Друзья → Добавить друга → ссылка вида s.team/p/…).\n2. Примите заявку в друзья от нашего бота.\n3. Примите подарок — игра появится в библиотеке.\n\n✅ Что вы получаете\n— {name} в библиотеке Steam навсегда\n— Выдача автоматически после оплаты\n— Пароль от аккаунта не нужен'
        else:
            all_canonical_regions_en = [('RU', 'Russia (RU)'), ('KZ', 'Kazakhstan (KZ)'), ('UA', 'Ukraine (UA)'), ('TR', 'Turkey (TR)'), ('AR', 'Argentina (AR)'), ('CIS', 'CIS — excl. Russia, Belarus, Ukraine (AM, AZ, GE, KG, MD, TJ, TM, UZ)')]
            av_regs = ctx.get('available_regions')
            if av_regs and isinstance(av_regs, list):
                present_codes = {str(r.get('code') or r.get('region') if isinstance(r, dict) else r).strip().upper() for r in av_regs}
                present_codes = {'CIS' if c in ['CIS', 'RU/CIS'] else c for c in present_codes}
                reg_labels_en = [label for code, label in all_canonical_regions_en if code in present_codes]
                if not reg_labels_en:
                    reg_labels_en = [label for _, label in all_canonical_regions_en]
            else:
                reg_labels_en = [label for _, label in all_canonical_regions_en]
            regions_str_en = ', '.join(reg_labels_en)
            only = _single_gift_region(ctx)
            if only:
                only_label_en = dict(all_canonical_regions_en)[only]
                warn_en = f'⚠️ This lot is ONLY for Steam accounts in the {only_label_en} region. Another region cannot be chosen. If your account is in a different region, Steam will not let you accept the gift — do not pay, pick a lot for your region.'
                avail_line_en = f'🌍 Available: {only_label_en} only.'
            else:
                warn_en = '⚠️ Before paying, select your Steam account region in parameters. If the region does not match, Steam will not allow accepting the gift, and the order will be considered completed.'
                avail_line_en = f'🌍 Available: {regions_str_en}.'
            return f'🎁 {name} — gift in Steam, auto-delivered\n\n{warn_en}\n\n{avail_line_en}\n\n🚀 How to receive\n1. Paste the quick add friend link from Steam (Friends → Add a Friend → link like s.team/p/…).\n2. Accept the friend request from our bot.\n3. Accept the gift — the game will appear in your library.\n\n✅ What you get\n— {name} in your Steam library forever\n— Auto delivery after payment\n— Account password is not needed'
    else:
        if category == 'gamekeys':
            plat = ctx.get('platform') or 'Steam'
            restr = ctx.get('restriction_summary')
            dlc = bool(ctx.get('dlc'))
            raw_restr = ctx.get('region_restrictions') or {}
            avail_list = raw_restr.get('available') or []
            unavail_list = raw_restr.get('unavailable') or []
            blocked = {str(c.get('code') if isinstance(c, dict) else c).strip().upper() for c in unavail_list}
            is_row = '(ROW)' in str(region or '')
            no_ru, no_by = ('RU' in blocked or is_row, 'BY' in blocked or is_row)
            if ru:
                canonical_country_order = [('RU', '- Россия (RU)'), ('KZ', '- Казахстан (KZ)'), ('UA', '- Укр. UA (UA)'), ('BY', '- Беларусь (BY)'), ('TR', '- Турция (TR)'), ('AR', '- Аргентина (AR)'), ('AM', '- Армения (AM)'), ('AZ', '- Азербайджан (AZ)'), ('GE', '- Грузия (GE)'), ('KG', '- Кыргызстан (KG)'), ('MD', '- Молдова (MD)'), ('TJ', '- Таджикистан (TJ)'), ('TM', '- Туркменистан (TM)'), ('UZ', '- Узбекистан (UZ)')]
                is_cis = ('снг' in str(region or '').lower() or 'cis' in str(region or '').lower() or (restr and 'снг' in restr.lower())) and (not is_row)
                if is_cis:
                    if no_ru:
                        act_heading = f"Активируется в странах СНГ, кроме России{(' и Беларуси' if no_by else '')}."
                    else:
                        act_heading = 'Активируется в России и странах СНГ.'
                    if avail_list:
                        a_codes = {str(c.get('code') if isinstance(c, dict) else c).strip().upper() for c in avail_list}
                        country_lines = [line for code, line in canonical_country_order if code in a_codes and code not in blocked]
                    else:
                        country_lines = []
                else:
                    act_heading = f'Регион активации: {region}.' if region else 'Активация доступна в указанных регионах.'
                    country_lines = []
                note_lines = [act_heading]
                if no_ru:
                    note_lines.append(f"⛔ На аккаунтах Steam с регионом Россия{(' или Беларусь' if no_by else '')} ключ не активируется.")
                if is_row:
                    note_lines.append('ROW — не весь мир: список стран задаёт издатель игры. Как правило, ключ не активируется также в странах СНГ (включая Казахстан и Укр. UA), а часто и в Турции, Латинской Америке (Аргентина, Бразилия), Азии и на Ближнем Востоке.')
                unavail_str = _short_country_list(unavail_list, lang='ru')
                if unavail_str:
                    note_lines.append(f'Не активируется в: {unavail_str}')
                else:
                    if not country_lines:
                        avail_str = _short_country_list(avail_list, lang='ru')
                        if avail_str:
                            note_lines.append(f'Активируется только в: {avail_str}')
                if country_lines:
                    note_lines.append('🌍 Страны активации:\n' + '\n'.join(country_lines))
                note_lines.append('Перед покупкой убедитесь, что регион вашего аккаунта совпадает с регионом ключа.')
                note_lines.append('При несовпадении региона активировать ключ не удастся. Покупка при этом остаётся завершённой, деньги не возвращаются.')
                countries_section = '\n'.join(note_lines)
                return f"{('🧩' if dlc else '🔑')} {name}: цифровой код {('дополнения (DLC)' if dlc else 'игры')} для {plat}. Выдаётся сразу после оплаты.\n\n⚠️ Регион аккаунта:\n{countries_section}\n\n🚀 Как получить:\n1. Скопируйте ключ активации на странице заказа.\n2. Запустите клиент {plat} и войдите в свой аккаунт.\n3. Откройте раздел активации ключей в {plat}.\n4. Вставьте ключ — игра появится в вашей библиотеке.\n\n✅ Преимущества:\n- Автоматическая выдача ключа сразу после оплаты\n- Навсегда в вашей библиотеке {plat}"
            else:
                canonical_country_order_en = [('RU', '- Russia (RU)'), ('KZ', '- Kazakhstan (KZ)'), ('UA', '- Ukraine (UA)'), ('BY', '- Belarus (BY)'), ('TR', '- Turkey (TR)'), ('AR', '- Argentina (AR)'), ('AM', '- Armenia (AM)'), ('AZ', '- Azerbaijan (AZ)'), ('GE', '- Georgia (GE)'), ('KG', '- Kyrgyzstan (KG)'), ('MD', '- Moldova (MD)'), ('TJ', '- Tajikistan (TJ)'), ('TM', '- Turkmenistan (TM)'), ('UZ', '- Uzbekistan (UZ)')]
                is_cis = ('снг' in str(region or '').lower() or 'cis' in str(region or '').lower() or (restr and 'cis' in restr.lower())) and (not is_row)
                if is_cis:
                    if no_ru:
                        act_heading_en = f"Activates in CIS countries except Russia{(' and Belarus' if no_by else '')}."
                    else:
                        act_heading_en = 'Activates in Russia and CIS countries.'
                    if avail_list:
                        a_codes = {str(c.get('code') if isinstance(c, dict) else c).strip().upper() for c in avail_list}
                        country_lines_en = [line for code, line in canonical_country_order_en if code in a_codes and code not in blocked]
                    else:
                        country_lines_en = []
                else:
                    act_heading_en = f'Activation region: {region}.' if region else 'Activation available in specified regions.'
                    country_lines_en = []
                note_lines_en = [act_heading_en]
                if no_ru:
                    note_lines_en.append(f"⛔ The key does not activate on Steam accounts from Russia{(' or Belarus' if no_by else '')}.")
                if is_row:
                    note_lines_en.append('ROW is not worldwide: the publisher sets the country list. As a rule the key also does not activate in CIS countries (incl. Kazakhstan and Ukraine), and often not in Turkey, Latin America (Argentina, Brazil), Asia or the Middle East.')
                unavail_str_en = _short_country_list(unavail_list, lang='en')
                if unavail_str_en:
                    note_lines_en.append(f'Does not activate in: {unavail_str_en}')
                else:
                    if not country_lines_en:
                        avail_str_en = _short_country_list(avail_list, lang='en')
                        if avail_str_en:
                            note_lines_en.append(f'Activates only in: {avail_str_en}')
                if country_lines_en:
                    note_lines_en.append('🌍 Activation countries:\n' + '\n'.join(country_lines_en))
                note_lines_en.append('Ensure your account region matches the key region before purchasing.')
                note_lines_en.append('If the region does not match, the key cannot be activated. Purchase stays completed and is not refunded.')
                countries_section_en = '\n'.join(note_lines_en)
                return f"{('🧩' if dlc else '🔑')} {name}: digital {('expansion (DLC)' if dlc else 'game')} key for {plat}. Delivered immediately after payment.\n\n⚠️ Account Region:\n{countries_section_en}\n\n🚀 How to receive:\n1. Copy the activation key on the order page.\n2. Launch {plat} and sign in to your account.\n3. Open the product activation section in {plat}.\n4. Enter the key — the game will appear in your library.\n\n✅ Benefits:\n- Automatic key delivery right after payment\n- Permanently in your {plat} library"
        else:
            if category == 'giftcards':
                if ru:
                    reg_phrase = f'Код подходит только для аккаунтов {name} региона {region}.' if region and str(region).lower() != 'none' else f'Код подходит для аккаунтов {name} любого региона (Global).'
                    return f'💳 {name}: цифровой код пополнения баланса.\n\n⚠️ Регион аккаунта:\n{reg_phrase}\nПеред покупкой убедитесь, что регион и валюта вашего аккаунта соответствуют карте.\nВ другом регионе или с другой валютой активировать код нельзя. Покупка остаётся завершённой, деньги не возвращаются.\n\n🚀 Как получить:\n' + _giftcard_steps_ru(name, ctx.get('redeem_site'), bool(ctx.get('redeem_link'))) + '\n\n✅ Преимущества:\n- Автоматическая выдача кода сразу после оплаты\n- Пополнение баланса без передачи пароля от аккаунта'
                else:
                    reg_phrase_en = f'Code works only for {name} accounts in region {region}.' if region and str(region).lower() != 'none' else f'Code works for {name} accounts in any region (Global).'
                    return f'💳 {name}: digital code to top up balance.\n\n⚠️ Account Region:\n{reg_phrase_en}\nEnsure your account region and currency match the gift card denomination.\nThe code cannot be redeemed in a different region or currency. Purchase is non-refundable.\n\n🚀 How to receive:\n1. Copy the digital code on the order page.\n2. Sign in to your {name} account.\n3. Open Redeem Code section.\n4. Paste the digital code and confirm.\n\n✅ Benefits:\n- Automatic code delivery right after payment\n- Balance credited without sharing your password'
            else:
                if category == 'mobile_topup':
                    field = ctx.get('input_label') or 'Player ID / UID'
                    if ru:
                        reg_phrase = f'Пополнение подходит только для сервера и региона {region}.' if region and str(region).lower() != 'none' else 'Пополнение подходит для любого региона (Global).'
                        return f'💎 {name}: зачисление игровой валюты на аккаунт.\n\n⚠️ Регион аккаунта:\n{reg_phrase}\nУкажите ваш {field} без ошибок.\nПри опечатке в реквизитах или несовпадении сервера валюта не зачислится. Деньги не возвращаются.\n\n🚀 Как получить:\n1. Выберите нужный пакет валюты.\n2. Укажите ваш {field} в поле заказа.\n3. Оплатите заказ.\n4. Валюта поступит на игровой баланс в течение нескольких минут.\n\n✅ Преимущества:\n' + ('- Зачисление через вход в ваш аккаунт: понадобятся логин (email) и пароль\n- После получения валюты рекомендуем сменить пароль' if ctx.get('input_method') == 'login' else f'- Безопасное зачисление по {field}\n- Без передачи пароля от аккаунта')
                    else:
                        reg_phrase_en = f'Top-up is only valid for server and region {region}.' if region and str(region).lower() != 'none' else 'Top-up works for any region (Global).'
                        return f'💎 {name}: in-game currency top-up.\n\n⚠️ Account Region:\n{reg_phrase_en}\nProvide your {field} accurately.\nTypo in details or wrong server leads to failed top-up. Non-refundable.\n\n🚀 How to receive:\n1. Select the desired currency package.\n2. Enter your {field} in the order field.\n3. Complete the payment.\n4. Currency arrives on your game balance within minutes.\n\n✅ Benefits:\n- Safe top-up via {field}\n- Without sharing account password'
                else:
                    if category == 'subscriptions':
                        return f'👑 {name}: подписка для вашего аккаунта.\n\n⚠️ Регион аккаунта:\nРегион вашего аккаунта должен подходить для выбранного тарифа.\nПри несовпадении региона активировать подписку нельзя. Деньги не возвращаются.\n\n🚀 Как получить:\n1. Оплатите заказ.\n2. Получите инструкцию на странице заказа.\n3. Примените подписку в своём аккаунте.\n\n✅ Преимущества:\n- Полный доступ ко всем возможностям сервиса\n- Поддержка на весь оплаченный период' if ru else f'{name}'
                            return f'👑 {name}: subscription for your account.\n\n⚠️ Account Region:\nEnsure your account region is eligible for the plan.\nSubscription cannot be activated with mismatched region. Non-refundable.\n\n🚀 How to receive:\n1. Complete the purchase.\n2. Follow the instructions on the order page.\n3. Apply the plan to your account.\n\n✅ Benefits:\n- Full access to all service features\n- Full coverage for the paid period'
                    else:
                        if category == 'tg_stars':
                            if ru:
                                return '⭐ Звёзды Telegram Stars через платформу Fragment.\n\n⚠️ Важно:\nУкажите публичный @username вашего аккаунта Telegram без ошибок.\nАккаунт должен иметь установленный публичный @username.\nПри ошибке в username звёзды уйдут другому пользователю, деньги не возвращаются.\n\n🚀 Как получить:\n1. Оплатите заказ.\n2. Впишите никнейм с @ в поле заказа.\n3. Баланс виден в разделе Настройки → Звёзды.\n\n✅ Преимущества:\n- Вход в аккаунт не требуется\n- Расплачивайтесь Stars в ботах, Mini Apps и за подарки\n- Прямое зачисление через Fragment'
                            else:
                                if False:
                                    pass
                                return '⭐ Telegram Stars via Fragment platform.\n\n⚠️ Important:\nProvide your public Telegram @username accurately.\nThe account must have a public @username set up.\nTypo in username sends Stars to another user. Non-refundable.\n\n🚀 How to receive:\n1. Complete the payment.\n2. Enter your nickname with @.\n3. Check balance in Settings → Stars.\n\n✅ Benefits:\n- Signing in is not required\n- Spend Stars in bots, Mini Apps and on gifts\n- Direct Fragment top-up'
                        else:
                            if category == 'tg_premium':
                                if ru:
                                    return '👑 Подписка Telegram Premium в виде подарка.\n\n⚠️ Важно:\nУкажите публичный @username вашего аккаунта Telegram.\nНа аккаунте не должно быть активной подписки того же типа.\nПри ошибке в username подарок уйдёт другому пользователю, деньги не возвращаются.\n\n🚀 Как получить:\n1. Оплатите заказ.\n2. Впишите никнейм с @ в поле заказа.\n3. Подписка в виде подарка поступит прямо на ваш аккаунт в Telegram.\n\n✅ Преимущества:\n- Вход в аккаунт не требуется\n- Файлы до 4 ГБ, перевод чатов, расшифровка голосовых сообщений\n- Подарок через Telegram'
                                else:
                                    if False:
                                        pass
                                    return '👑 Telegram Premium subscription gifted to your account.\n\n⚠️ Important:\nProvide your public Telegram @username accurately.\nThe account must not have an active subscription of the same type.\nTypo in username sends gift to another user. Non-refundable.\n\n🚀 How to receive:\n1. Complete the payment.\n2. Enter your nickname with @.\n3. The subscription gift will arrive directly to your Telegram account.\n\n✅ Benefits:\n- Signing in is not required\n- 4 GB file uploads, real-time chat translation, voice-to-text\n- Official Telegram gift'
                            else:
                                if category == 'steam_topup':
                                    code, wallet = steam_wallet(ctx.get('currency'))
                                    cur = wallet[0 if ru else 1] if wallet else code
                                    return f'⚡ Баланс Steam: прямое пополнение в валюте {cur}.\n\n⚠️ Регион аккаунта:\nВалюта кошелька Steam должна быть {cur}.\nУкажите логин, с которым входите в Steam клиент (не никнейм).\nПри ошибке в логине или несовпадении валюты деньги не возвращаются.\n\n🚀 Как получить:\n1. Оплатите заказ.\n2. Впишите логин для входа в Steam клиент.\n3. Сумма поступит на кошелёк Steam в течение нескольких минут.\n\n✅ Преимущества:\n- Прямое пополнение баланса кошелька Steam\n- Пароль от аккаунта не передаётся\n- Имя для входа указано на store.steampowered.com/account/' if ru else f'⚡ Steam balance: direct top-up in {cur}.\n\n⚠️ Account Region:\nSteam wallet currency must be {cur}.\nEnter your Steam client sign-in login (not the display name).\nWrong login or currency mismatch cannot be refunded.\n\n🚀 How to receive:\n1. Complete the payment.\n2. Enter your Steam sign-in name.\n3. Funds arrive in your Steam wallet within minutes.\n\n✅ Benefits:\n- Direct Steam wallet balance top-up\n- Password is never requested\n- Sign-in name is shown at store.steampowered.com/account/'
region_tag = format_region_tag