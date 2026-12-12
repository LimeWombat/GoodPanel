# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/listing_templates/templates_title.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from typing import Literal, Optional
Voice = Literal['funpay', 'ggsel']
Lang = Literal['ru', 'en']
def format_region_tag(code: Optional[str], lang: Lang, category: str='', cis_excludes_ru_by: bool=False) -> str:
    # ***<module>.format_region_tag: Failure: Different control flow
    import re as _re
    from app.services.cloner.regions import get_region_dual_tag, get_region_label_en
    c = str(code or '').strip().upper()
    if c == 'ROW':
        return '[ROW / БЕЗ РФ И СНГ]' if lang == 'ru' else '[ROW / EXCL. RU & CIS]'
    else:
        if c and c in ['GLOBAL', 'WW', 'WORLDWIDE']:
            if cis_excludes_ru_by:
                return '[GLOBAL / ВЕСЬ МИР БЕЗ РФ/РБ]' if lang == 'ru' else '[GLOBAL / EXCL. RU/BY]'
            else:
                return '[GLOBAL / ВЕСЬ МИР]' if lang == 'ru' else '[GLOBAL / WORLDWIDE]'
        else:
            gift = category in ['steam_gifts', 'steam_gift', 'gift']
            if c in ['CIS', 'RU/CIS', 'СНГ']:
                if gift or cis_excludes_ru_by:
                    return '[CIS / СНГ БЕЗ РФ/РБ]' if lang == 'ru' else '[CIS / EXCL. RU/BY]'
                else:
                    return '[CIS / СНГ]' if lang == 'ru' else '[CIS / CIS COUNTRIES]'
            else:
                if lang == 'ru':
                    tag = get_region_dual_tag(c, category)
                else:
                    label = _re.sub('\\s*\\(.*?\\)\\s*', ' ', get_region_label_en(c) or '').strip() or c
                    tag = f'[{c} / {label.upper()}]' if label.upper() != c else f'[{c}]'
                if cis_excludes_ru_by and c not in ('RU', 'BY') and tag.endswith(']'):
                            tag = tag[:(-1)] + (' БЕЗ РФ/РБ]' if lang == 'ru' else ' EXCL. RU/BY]')
                return tag
def _fit(text: str, max_len: int, keep_suffix: str='') -> str:
    t = ' '.join((text or '').split())
    if len(t) <= max_len:
        return t
    else:
        suffix = f' {keep_suffix.strip()}' if keep_suffix and t.endswith(keep_suffix.strip()) else ''
        head = t[:len(t) - len(suffix)] if suffix else t
        room = max(10, max_len - len(suffix))
        cut = head[:room].rstrip(' |,:-')
        space = cut.rfind(' ')
        if space > room - 15:
            cut = cut[:space].rstrip(' |,:-')
        return f'{cut}{suffix}'
def _opt(value: Optional[str], name: str, fmt: str) -> str:
    if not value or str(value).lower() in (name or '').lower():
        return ''
    else:
        return fmt.format(value)
def title(category: str, voice: Voice, lang: Lang, *, name: str='', edition: Optional[str]=None, region_tag: str='', platform: str='Steam', dlc: bool=False, method: Optional[str]=None, currency: Optional[str]=None, max_len: int=100) -> str:
    ru = lang == 'ru'
    fp = voice == 'funpay'
    reg = f' {region_tag.strip()}' if region_tag and region_tag.strip() else ''
    ed_round = _opt(edition, name, ' ({})')
    ed_plain = _opt(edition, name, ' {}')
    if category == 'gamekeys':
        if dlc:
            if edition and str(edition).strip():
                ed_str = str(edition).strip()
                if 'DLC' not in ed_str.upper():
                    ed_dlc = f': {ed_str} (DLC)'
                else:
                    ed_dlc = f': {ed_str}'
            else:
                ed_dlc = ': дополнение (DLC)' if fp and ru else ' DLC' if fp else ' (DLC)'
            if fp:
                t = f'{name}{ed_dlc} | Ключ {platform}' if ru else f'{name}{ed_dlc} | {platform} key'
            else:
                t = f'{name}{ed_dlc} | КЛЮЧ {platform} | АВТОВЫДАЧА' if ru else f'{name}{ed_dlc} | {platform.upper()} KEY | AUTO DELIVERY'
        else:
            if fp:
                t = f'{name}{ed_round} | Ключ {platform}, автовыдача' if ru else f'{name}{ed_round} | {platform} key, auto delivery'
            else:
                t = f'{name}{ed_round} | КЛЮЧ {platform} | АВТОВЫДАЧА' if ru else f'{name}{ed_round} | {platform.upper()} KEY | AUTO DELIVERY'
    else:
        if category == 'steam_gifts':
            if fp:
                t = f'{name}{ed_round} | Steam Gift, автовыдача' if ru else f'{name}{ed_round} | Steam Gift, auto delivery'
            else:
                t = f'{name}{ed_round} | STEAM GIFT | АВТОВЫДАЧА' if ru else f'{name}{ed_round} | STEAM GIFT | AUTO DELIVERY'
        else:
            if category == 'giftcards':
                if fp:
                    t = f'{name}{ed_plain} | Подарочная карта, код' if ru else f'{name}{ed_plain} | Gift card code'
                else:
                    t = f'{name}{ed_plain} | ПОДАРОЧНАЯ КАРТА | АВТОВЫДАЧА' if ru else f'{name}{ed_plain} | GIFT CARD | AUTO DELIVERY'
            else:
                if category == 'mobile_topup':
                    m_raw = (method or 'UID').strip().upper()
                    if not m_raw.startswith(('ПО ', 'BY ', 'ЧЕРЕЗ ', 'VIA ')):
                        m_ru = f'ПО {m_raw}'
                        m_en = f'BY {m_raw}'
                    else:
                        m_ru = m_raw
                        m_en = m_raw
                    m_fp = f' {method}' if method and fp else f' ({method})' if method else ''
                    pkg = _opt(edition, name, ': {}')
                    if fp:
                        t = f'{name}{pkg} | Донат{m_fp}' if ru else f'{name}{pkg} | Top-up{m_fp}'
                    else:
                        what = str(edition).strip().upper() if pkg else ''
                        t = f"{name} | {what or 'ДОНАТ'} {m_ru} | АВТОВЫДАЧА" if ru else f"{name} | {what or 'TOP-UP'} {m_en} | AUTO DELIVERY"
                else:
                    if category == 'subscriptions':
                        if fp:
                            t = f'{name}{ed_round} | Подписка' if ru else f'{name}{ed_round} | Subscription'
                        else:
                            t = f'{name}{ed_round} | ПОДПИСКА | АВТОВЫДАЧА' if ru else f'{name}{ed_round} | SUBSCRIPTION | AUTO DELIVERY'
                    else:
                        if category == 'tg_stars':
                            ed_str = str(edition or '').strip()
                            if not ed_str or ed_str.lower() in ['1', 'unit', 'цена за 1 звезду']:
                                t = 'TELEGRAM STARS | ЦЕНА ЗА 1 ЗВЕЗДУ | ПО @USERNAME | АВТОВЫДАЧА' if ru else 'TELEGRAM STARS | PRICE PER 1 STAR | BY @USERNAME | AUTO DELIVERY'
                            else:
                                if '50-2500' in ed_str or '50–2500' in ed_str or 'выбор' in ed_str.lower() or (ed_str.lower() in ('radio', 'пакеты')):
                                    t = 'TELEGRAM STARS 50–2500 ШТ. | ВЫБОР ПАКЕТА | ПО @USERNAME | АВТОВЫДАЧА' if ru else 'TELEGRAM STARS 50–2500 | CHOOSE PACKAGE | BY @USERNAME | AUTO DELIVERY'
                                else:
                                    n_ru = f' {edition} ШТ.' if 'ШТ' not in ed_str.upper() else f' {edition}'
                                    n_en = f' {edition}'
                                    t = f'TELEGRAM STARS{n_ru} | ПО @USERNAME | АВТОВЫДАЧА' if ru else f'TELEGRAM STARS{n_en} | BY @USERNAME | AUTO DELIVERY'
                        else:
                            if category == 'tg_premium':
                                ed_str = str(edition or '').strip()
                                if '3/6/12' in ed_str or 'выбор' in ed_str.lower() or ed_str.lower() in ('radio', 'all') or (not ed_str):
                                    t = 'TELEGRAM PREMIUM 3/6/12 МЕС. | ВЫБОР СРОКА | ПОДАРКОМ ПО @USERNAME | АВТОВЫДАЧА' if ru else 'TELEGRAM PREMIUM 3/6/12 MO. | CHOOSE PLAN | GIFT BY @USERNAME | AUTO DELIVERY'
                                else:
                                    m_num = ''.join(filter(str.isdigit, ed_str)) or ed_str
                                    t = f'TELEGRAM PREMIUM {m_num} МЕС. | ПОДАРКОМ ПО @USERNAME | АВТОВЫДАЧА' if ru else f'TELEGRAM PREMIUM {m_num} MO. | GIFT BY @USERNAME | AUTO DELIVERY'
                            else:
                                if category == 'steam_topup':
                                    c = (currency or '').upper()
                                    if c == 'USD':
                                        reg_label = 'USD / СНГ' if ru else 'USD / CIS'
                                    else:
                                        if c == 'RUB':
                                            reg_label = 'RUB / РОССИЯ' if ru else 'RUB / RUSSIA'
                                        else:
                                            if c == 'KZT':
                                                reg_label = 'KZT / КАЗАХСТАН' if ru else 'KZT / KAZAKHSTAN'
                                            else:
                                                if c == 'UAH':
                                                    reg_label = 'UAH / УКР. UA' if ru else 'UAH / UA'
                                                else:
                                                    reg_label = c
                                    if fp:
                                        t = f'Пополнение Steam [{reg_label}] | По логину' if ru else f'Steam top-up [{reg_label}] | By login'
                                    else:
                                        t = f'ПОПОЛНЕНИЕ STEAM | ПО ЛОГИНУ | АВТОВЫДАЧА [{reg_label}]' if ru else f'STEAM TOP-UP | BY LOGIN | AUTO DELIVERY [{reg_label}]'
                                else:
                                    t = name
    if not fp:
        cat_emojis = {'steam_gifts': '🎁', 'giftcards': '💳', 'mobile_topup': '💎', 'subscriptions': '💳', 'tg_stars': '⭐', 'tg_premium': '✈️', 'steam_topup': '💰'}
        em = '🧩' if category == 'gamekeys' and dlc else '🔑' if category == 'gamekeys' else cat_emojis.get(category, '')
        if em and (not t.startswith(em)):
                t = f'{em} {t}'
    if not fp and region_tag and region_tag.strip() and (category != 'steam_topup'):
                    rt = region_tag.strip()
                    reg = f' {rt}' if rt.startswith('[') or rt.startswith('|') else f' | {rt}'
    return _fit(f'{t}{reg}', max_len, keep_suffix=reg).upper()