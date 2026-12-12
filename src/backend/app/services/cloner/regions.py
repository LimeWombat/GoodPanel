# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/cloner/regions.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import re
from typing import Optional
def clean_game_search_query(raw_query: str) -> str:
    if not raw_query:
        return ''
    else:
        cleaned = re.sub('\\[.*?\\]', ' ', raw_query)
        cleaned = re.sub('\\(.*?\\)', ' ', cleaned)
        for phrase in ['| Steam Ключ', '| Steam Key', 'Steam Ключ', 'Steam Key', 'Steam Gift', 'Steam Гифт', 'Россия + Все Страны', 'Все Страны', 'Standard Edition', 'Deluxe Edition', 'Global', 'CIS', 'RU/CIS']:
            cleaned = re.sub(re.escape(phrase), ' ', cleaned, flags=re.IGNORECASE)
        cleaned = re.sub('\\s+', ' ', cleaned).strip()
        return cleaned or raw_query
STEAM_GIFT_CIS_COUNTRIES = ['AM', 'AZ', 'GE', 'KG', 'MD', 'TJ', 'TM', 'UZ']
STEAM_GIFT_CIS_COUNTRIES_NAMES_RU = 'Армения, Азербайджан, Грузия, Кыргызстан, Республика Молдова, Таджикистан, Туркменистан, Узбекистан'
STEAM_GIFT_CIS_LABEL = 'СНГ (без РФ и РБ)'
STEAM_GIFT_CIS_LABEL_FULL = 'СНГ (без РФ и РБ: Армения, Азербайджан, Грузия, Кыргызстан, Молдова, Таджикистан, Туркменистан, Узбекистан)'
REGION_LABELS = {'RU': 'Россия (RU)', 'CIS': 'СНГ (CIS)', 'KZ': 'Казахстан (KZ)', 'KZT': 'Казахстан (KZT)', 'UA': 'Укр. UA', 'UAH': 'Укр. UA (UAH)', 'TR': 'Турция (TR)', 'TRY': 'Турция (TRY)', 'GLOBAL': 'Весь мир (Global)', 'ROW': 'Rest of World (ROW) — обычно Европа, США, Канада, Австралия', 'US': 'США (US)', 'USD': 'США (USD)', 'EU': 'Европа (EU)', 'EUR': 'Европа (EUR)', 'EURO': 'Европа (EU)', 'EU1': 'Европа Tier 1 (EU)', 'EU2': 'Европа Tier 2 (EU)', 'EUROPE': 'Европа (Europe)', 'BY': 'Беларусь (BY)', 'AM': 'Армения (AM)', 'AZ': 'Азербайджан (AZ)', 'GE': 'Грузия (GE)', 'KG': 'Кыргызстан (KG)', 'MD': 'Молдова (MD)', 'TJ': 'Таджикистан (TJ)', 'TM': 'Туркменистан (TM)', 'UZ': 'Узбекистан (UZ)', 'AR': 'Аргентина (AR)', 'BR': 'Бразилия (BR)', 'IN': 'Индия (IN)', 'LATAM': 'Латинская Америка (LATAM)', 'MENA': 'Ближний Восток (MENA)', 'SASIA': 'Южная Азия (SASIA)', 'SEA': 'Юго-Восточная Азия (SEA)', 'ASIA': 'Азия (Asia)', 'AMERICAS': 'Америка (Americas)', 'NA': 'Северная Америка (NA)', 'CN': 'Китай (CN)', 'ID': 'Индонезия (ID)', 'PH': 'Филиппины (PH)', 'VN': 'Вьетнам (VN)', 'MY': 'Малайзия (MY)', 'TH': 'Таиланд (TH)', 'SG': 'Сингапур (SG)', 'SGMY': 'Сингапур / Малайзия (SG/MY)', 'SG_MY': 'Сингапур / Малайзия (SG/MY)', 'KH': 'Камбоджа (KH)', 'KR': 'Южная Корея (KR)', 'JP': 'Япония (JP)', 'HK': 'Гонконг (HK)', 'TW': 'Тайвань (TW)', 'ZA': 'ЮАР (ZA)', 'AU': 'Австралия (AU)', 'NZ': 'Новая Зеландия (NZ)', 'CA': 'Канада (CA)', 'MX': 'Мексика (MX)', 'CL': 'Чили (CL)', 'CO': 'Колумбия (CO)', 'PE': 'Перу (PE)', 'UY': 'Уругвай (UY)', 'CR': 'Коста-Рика (CR)', 'KW': 'Кувейт (KW)', 'QA': 'Катар (QA)', 'SA': 'Саудовская Аравия (SA)', 'AE': 'ОАЭ (AE)', 'IL': 'Израиль (IL)', 'NO': 'Норвегия (NO)', 'CH': 'Швейцария (CH)', 'PL': 'Польша (PL)', 'PLN': 'Польша (PLN)', 'GB': 'Великобритания (UK)', 'UK': 'Великобритания (UK)', 'DE': 'Германия (DE)', 'FR': 'Франция (FR)', 'IT': 'Италия (IT)', 'ES': 'Испания (ES)', 'NL': 'Нидерланды (NL)', 'AT': 'Австрия (AT)', 'BE': 'Бельгия (BE)', 'SE': 'Швеция (SE)', 'DK': 'Дания (DK)', 'FI': 'Финляндия (FI)', 'PT': 'Португалия (PT)', 'CZ': 'Чехия (CZ)', 'RO': 'Румыния (RO)', 'HU': 'Венгрия (HU)', 'GR': 'Греция (GR)', 'IE': 'Ирландия (IE)', 'SK': 'Словакия (SK)', 'BG': 'Болгария (BG)', 'HR': 'Хорватия (HR)', 'EE': 'Эстония (EE)', 'LV': 'Латвия (LV)', 'LT': 'Литва (LT)', 'CY': 'Кипр (CY)', 'LU': 'Люксембург (LU)', 'EG': 'Египет (EG)', 'NG': 'Нигерия (NG)', 'PK': 'Пакистан (PK)', 'BD': 'Бангладеш (BD)', 'ARS': 'Аргентина (ARS)', 'BRL': 'Бразилия (BRL)', 'CLP': 'Чили (CLP)', 'COP': 'Колумбия (COP)', 'AUD': 'Австралия (AUD)', 'CAD': 'Канада (CAD)', 'GBP': 'Великобритания (GBP)', 'IDR': 'Индонезия (IDR)', 'INR': 'Индия (INR)', 'MYR': 'Малайзия (MYR)', 'PHP': 'Филиппины (PHP)', 'SGD': 'Сингапур (SGD)', 'THB': 'Таиланд (THB)', 'VND': 'Вьетнам (VND)', 'KRW': 'Южная Корея (KRW)', 'JPY': 'Япония (JPY)', 'MXN': 'Мексика (MXN)', 'SAR': 'Саудовская Аравия (SAR)', 'AED': 'ОАЭ (AED)', 'ILS': 'Израиль (ILS)', 'QAR': 'Катар (QAR)', 'KWD': 'Кувейт (KWD)', 'ZAR': 'ЮАР (ZAR)'}
KNOWN_REGIONS = set(REGION_LABELS.keys())
def get_region_label(code: Optional[str]) -> str:
    c = str(code or '').strip().upper()
    return REGION_LABELS.get(c, f'Регион {c}' if c else 'Весь мир (Global)')
REGION_LABELS_EN = {'RU': 'Russia (RU)', 'CIS': 'CIS (CIS Countries)', 'KZ': 'Kazakhstan (KZ)', 'KZT': 'Kazakhstan (KZT)', 'UA': 'Ukraine (UA)', 'UAH': 'Ukraine (UAH)', 'TR': 'Turkey (TR)', 'TRY': 'Turkey (TRY)', 'GLOBAL': 'Global / Region-Free', 'ROW': 'Rest of World (ROW) — usually Europe, USA, Canada, Australia', 'US': 'United States (US)', 'USD': 'United States (USD)', 'EU': 'Europe (EU)', 'EUR': 'Europe (EUR)', 'EURO': 'Europe (EU)', 'EU1': 'Europe Tier 1 (EU)', 'EU2': 'Europe Tier 2 (EU)', 'EUROPE': 'Europe (Europe)', 'BY': 'Belarus (BY)', 'AM': 'Armenia (AM)', 'AZ': 'Azerbaijan (AZ)', 'GE': 'Georgia (GE)', 'KG': 'Kyrgyzstan (KG)', 'MD': 'Moldova (MD)', 'TJ': 'Tajikistan (TJ)', 'TM': 'Turkmenistan (TM)', 'UZ': 'Uzbekistan (UZ)', 'AR': 'Argentina (AR)', 'BR': 'Brazil (BR)', 'IN': 'India (IN)', 'LATAM': 'Latin America (LATAM)', 'MENA': 'Middle East (MENA)', 'SASIA': 'South Asia (SASIA)', 'SEA': 'Southeast Asia (SEA)', 'ASIA': 'Asia (Asia)', 'AMERICAS': 'Americas (Americas)', 'NA': 'North America (NA)', 'CN': 'China (CN)', 'ID': 'Indonesia (ID)', 'PH': 'Philippines (PH)', 'VN': 'Vietnam (VN)', 'MY': 'Malaysia (MY)', 'TH': 'Thailand (TH)', 'SG': 'Singapore (SG)', 'SGMY': 'Singapore / Malaysia (SG/MY)', 'SG_MY': 'Singapore / Malaysia (SG/MY)', 'KH': 'Cambodia (KH)', 'KR': 'South Korea (KR)', 'JP': 'Japan (JP)', 'HK': 'Hong Kong (HK)', 'TW': 'Taiwan (TW)', 'ZA': 'South Africa (ZA)', 'AU': 'Australia (AU)', 'NZ': 'New Zealand (NZ)', 'CA': 'Canada (CA)', 'MX': 'Mexico (MX)', 'CL': 'Chile (CL)', 'CO': 'Colombia (CO)', 'PE': 'Peru (PE)', 'UY': 'Uruguay (UY)', 'CR': 'Costa Rica (CR)', 'KW': 'Kuwait (KW)', 'QA': 'Qatar (QA)', 'SA': 'Saudi Arabia (SA)', 'AE': 'UAE (AE)', 'IL': 'Israel (IL)', 'NO': 'Norway (NO)', 'CH': 'Switzerland (CH)', 'PL': 'Poland (PL)', 'PLN': 'Poland (PLN)', 'GB': 'United Kingdom (UK)', 'UK': 'United Kingdom (UK)', 'DE': 'Germany (DE)', 'FR': 'France (FR)', 'IT': 'Italy (IT)', 'ES': 'Spain (ES)', 'NL': 'Netherlands (NL)', 'AT': 'Austria (AT)', 'BE': 'Belgium (BE)', 'SE': 'Sweden (SE)', 'DK': 'Denmark (DK)', 'FI': 'Finland (FI)', 'PT': 'Portugal (PT)', 'CZ': 'Czechia (CZ)', 'RO': 'Romania (RO)', 'HU': 'Hungary (HU)', 'GR': 'Greece (GR)', 'IE': 'Ireland (IE)', 'SK': 'Slovakia (SK)', 'BG': 'Bulgaria (BG)', 'HR': 'Croatia (HR)', 'EE': 'Estonia (EE)', 'LV': 'Latvia (LV)', 'LT': 'Lithuania (LT)', 'CY': 'Cyprus (CY)', 'LU': 'Luxembourg (LU)', 'EG': 'Egypt (EG)', 'NG': 'Nigeria (NG)', 'PK': 'Pakistan (PK)', 'BD': 'Bangladesh (BD)', 'ARS': 'Argentina (ARS)', 'BRL': 'Brazil (BRL)', 'CLP': 'Chile (CLP)', 'COP': 'Colombia (COP)', 'AUD': 'Australia (AUD)', 'CAD': 'Canada (CAD)', 'GBP': 'United Kingdom (GBP)', 'IDR': 'Indonesia (IDR)', 'INR': 'India (INR)', 'MYR': 'Malaysia (MYR)', 'PHP': 'Philippines (PHP)', 'SGD': 'Singapore (SGD)', 'THB': 'Thailand (THB)', 'VND': 'Vietnam (VND)', 'KRW': 'South Korea (KRW)', 'JPY': 'Japan (JPY)', 'MXN': 'Mexico (MXN)', 'SAR': 'Saudi Arabia (SAR)', 'AED': 'UAE (AED)', 'ILS': 'Israel (ILS)', 'QAR': 'Qatar (QAR)', 'KWD': 'Kuwait (KWD)', 'ZAR': 'South Africa (ZAR)'}
COUNTRY_NAME_TO_REGION = {'РОССИЯ': 'RU', 'РФ': 'RU', 'RUSSIA': 'RU', 'СНГ': 'CIS', 'CIS': 'CIS', 'КАЗАХСТАН': 'KZ', 'KAZAKHSTAN': 'KZ', 'УКРАИНА': 'UA', 'УКР. UA': 'UA', 'УКР UA': 'UA', 'УКР': 'UA', 'UKRAINE': 'UA', 'ТУРЦИЯ': 'TR', 'TURKEY': 'TR', 'США': 'US', 'USA': 'US', 'ЕВРОПА': 'EU', 'EUROPE': 'EU', 'ГЕРМАНИЯ': 'DE', 'GERMANY': 'DE', 'ФРАНЦИЯ': 'FR', 'FRANCE': 'FR', 'ИТАЛИЯ': 'IT', 'ITALY': 'IT', 'ИСПАНИЯ': 'ES', 'SPAIN': 'ES', 'НИДЕРЛАНДЫ': 'NL', 'NETHERLANDS': 'NL', 'АВСТРИЯ': 'AT', 'AUSTRIA': 'AT', 'БЕЛЬГИЯ': 'BE', 'BELGIUM': 'BE', 'ПОЛЬША': 'PL', 'POLAND': 'PL', 'БРАЗИЛИЯ': 'BR', 'BRAZIL': 'BR', 'АРГЕНТИНА': 'AR', 'ARGENTINA': 'AR', 'КАНАДА': 'CA', 'CANADA': 'CA', 'АВСТРАЛИЯ': 'AU', 'AUSTRALIA': 'AU', 'МАЛАЙЗИЯ': 'MY', 'MALAYSIA': 'MY', 'ИНДОНЕЗИЯ': 'ID', 'INDONESIA': 'ID', 'ФИЛИППИНЫ': 'PH', 'PHILIPPINES': 'PH', 'ТАИЛАНД': 'TH', 'THAILAND': 'TH', 'СИНГАПУР': 'SG', 'SINGAPORE': 'SG', 'ВЬЕТНАМ': 'VN', 'VIETNAM': 'VN', 'ИНДИЯ': 'IN', 'INDIA': 'IN', 'КИТАЙ': 'CN', 'CHINA': 'CN', 'ЯПОНИЯ': 'JP', 'JAPAN': 'JP', 'КОРЕЯ': 'KR', 'ЮЖНАЯ КОРЕЯ': 'KR', 'KOREA': 'KR', 'SOUTH KOREA': 'KR', 'ГОНКОНГ': 'HK', 'HONG KONG': 'HK', 'ТАЙВАНЬ': 'TW', 'TAIWAN': 'TW', 'МЕКСИКА': 'MX', 'MEXICO': 'MX', 'ВЕЛИКОБРИТАНИЯ': 'GB', 'АНГЛИЯ': 'GB', 'UK': 'GB', 'ОАЭ': 'AE', 'UAE': 'AE', 'САУДОВСКАЯ АРАВИЯ': 'SA', 'SAUDI ARABIA': 'SA', 'БЕЛАРУСЬ': 'BY', 'БЕЛОРУССИЯ': 'BY', 'BELARUS': 'BY', 'АРМЕНИЯ': 'AM', 'ARMENIA': 'AM', 'АЗЕРБАЙДЖАН': 'AZ', 'AZERBAIJAN': 'AZ', 'ГРУЗИЯ': 'GE', 'GEORGIA': 'GE', 'КЫРГЫЗСТАН': 'KG', 'КИРГИЗИЯ': 'KG', 'KYRGYZSTAN': 'KG', 'МОЛДОВА': 'MD', 'МОЛДАВИЯ': 'MD', 'MOLDOVA': 'MD', 'ТАДЖИКИСТАН': 'TJ', 'TAJIKISTAN': 'TJ', 'ТУРКМЕНИСТАН': 'TM', 'ТУРКМЕНИЯ': 'TM', 'TURKMENISTAN': 'TM', 'УЗБЕКИСТАН': 'UZ', 'UZBEKISTAN': 'UZ', 'ЛАТИНСКАЯ АМЕРИКА': 'LATAM', 'БЛИЖНИЙ ВОСТОК': 'MENA', 'ВЕСЬ МИР': 'GLOBAL', 'GLOBAL': 'GLOBAL', 'КАМБОДЖА': 'KH', 'CAMBODIA': 'KH', 'СЕВЕРНАЯ АМЕРИКА': 'NA', 'NORTH AMERICA': 'NA', 'АМЕРИКА': 'AMERICAS', 'AMERICAS': 'AMERICAS', 'АЗИЯ': 'ASIA', 'ASIA': 'ASIA', 'ЮВА': 'SEA', 'SOUTHEAST ASIA': 'SEA', 'БАНГЛАДЕШ': 'BD', 'BANGLADESH': 'BD', 'VNG': 'VN', 'ГРИВНА': 'UAH', 'ГРИВНЫ': 'UAH', 'UAH': 'UAH', 'ДОЛЛАР': 'USD', 'ДОЛЛАРЫ': 'USD', 'ДОЛЛАРОВ': 'USD', 'ТЕНГЕ': 'KZT', 'РУБЛЬ': 'RU', 'РУБЛИ': 'RU', 'РУБЛЕЙ': 'RU'}
REGION_STOPWORDS = {'VOUCHER', 'ICE', 'ONLINE', 'TV', 'TOP', 'PS5', 'DISCOUNT', 'SALE', 'MAN', 'DLC', 'OUT', 'PC', 'PASS', 'LOGIN', 'XBOX', 'CARDS', 'SUS', 'ROBUX', 'AUTO', 'ACE', 'NEW', 'GIFT', 'PS4', 'PACK', 'PLAY', 'WAR', 'COINS', 'HOT', 'PVP', 'CARD', 'POINTS', 'KEY', 'CODE', 'PLUS', 'STEAM'}
FAKE_MOBILE_REGIONS = {'ICE', 'SUS', 'PVP', 'TV', 'MAN', 'ACE', 'WAR', 'OUT'}
def resolve_mobile_category_region(cid: str, name: str, item_region: Optional[str]=None) -> str:
    for m in re.finditer('\\((.+?)\\)|\\[(.+?)\\]', name or ''):
        inner = (m.group(1) or m.group(2)).strip().upper()
        if inner in COUNTRY_NAME_TO_REGION:
            return COUNTRY_NAME_TO_REGION[inner]
        else:
            if inner in KNOWN_REGIONS and inner not in FAKE_MOBILE_REGIONS and (inner not in REGION_STOPWORDS):
                return inner
            else:
                det = detect_region_from_text(inner)
                if det and det not in FAKE_MOBILE_REGIONS:
                        return det
    if item_region:
        ir_clean = item_region.strip()
        m_paren = re.search('\\(([A-Za-z]{2,6})\\)', ir_clean)
        if m_paren:
            c = m_paren.group(1).upper()
            if c in KNOWN_REGIONS and c not in FAKE_MOBILE_REGIONS and (c not in REGION_STOPWORDS):
                return c
        ir_up = re.sub('[^\\w\\s\\(\\)/\\-]', '', ir_clean).strip().upper()
        if ir_up in COUNTRY_NAME_TO_REGION:
            return COUNTRY_NAME_TO_REGION[ir_up]
        else:
            if ir_up in KNOWN_REGIONS and ir_up not in FAKE_MOBILE_REGIONS and (ir_up not in REGION_STOPWORDS):
                return ir_up
    cid_low = (cid or '').lower()
    suffix_map = {'_id': 'ID', '_kh': 'KH', '_my': 'MY', '_ph': 'PH', '_sg': 'SG', '_th': 'TH', '_vn': 'VN', '_ru': 'RU', '_global': 'GLOBAL', '_us': 'US', '_br': 'BR', '_brazil': 'BR', '_tr': 'TR', '_turkey': 'TR', '_na': 'NA', '_eu': 'EU', '_sea': 'SEA', '_latam': 'LATAM', '_mena': 'MENA', '_cis': 'CIS', '_kz': 'KZ', '_in': 'IN', '_sa': 'SA', '_tw_hk_mo': 'TW/HK/MO', '_europe': 'EU', '_indonesia': 'ID', '_malaysia': 'MY', '_philippines': 'PH', '_singapore': 'SG', '_thailand': 'TH', '_united_states': 'US', '_americas': 'AMERICAS', '_asia': 'ASIA'}
    for suff, r in suffix_map.items():
        if cid_low.endswith(suff):
            return r
    return 'GLOBAL'
def region_label_for_ui(code: Optional[str]) -> str:
    from app.core.i18n import effective_lang
    if effective_lang() == 'en':
        return get_region_label_en(code)
    else:
        return get_region_label(code)
def get_region_label_en(code: Optional[str]) -> str:
    c = str(code or '').strip().upper()
    return REGION_LABELS_EN.get(c, f'Region {c}' if c else 'Global / Region-Free')
def get_region_dual_tag(code: Optional[str], category_type: Optional[str]=None) -> str:
    c = str(code or '').strip().upper()
    if c == 'ROW':
        return '[ROW / БЕЗ РФ И СНГ]'
    else:
        if not c or c in ['GLOBAL', 'WW', 'WORLDWIDE']:
            return '[GLOBAL / ВЕСЬ МИР]'
        else:
            cat = (category_type or '').lower()
            is_gift = cat in ('steam_gifts', 'steam_gift', 'gift', 'gifts') or ('gift' in cat and 'card' not in cat)
            if c in ['CIS', 'RU/CIS', 'СНГ']:
                if is_gift:
                    return '[CIS / СНГ БЕЗ РФ/РБ]'
                else:
                    return '[CIS / СНГ]'
            else:
                if c == 'UA':
                    return '[UA / УКР. UA]'
                else:
                    if c == 'UAH':
                        return '[UAH / УКР. UA]'
                    else:
                        lbl = REGION_LABELS.get(c, '')
                        if not lbl:
                            detected = detect_region_from_text(c)
                            if detected:
                                c = detected
                                lbl = REGION_LABELS.get(c, '')
                        m = re.match('^(.*?)\\s*\\((.*?)\\)$', lbl)
                        if m:
                            country_name = m.group(1).upper().strip()
                            reg_code = m.group(2).upper().strip()
                            return f'[{reg_code} / {country_name}]'
                        else:
                            return f'[{c}]'
def get_country_currency_tag(code: Optional[str]) -> str:
    c = str(code or '').strip().upper()
    if not c or c in ('GLOBAL', 'ROW'):
        return 'GLOBAL'
    else:
        if c in ['UA', 'UAH']:
            return 'Укр. UA / UAH'
        else:
            lbl = REGION_LABELS.get(c, c)
            m = re.match('^(.*?)\\s*\\((.*?)\\)$', lbl)
            if m:
                country_name = m.group(1).upper().strip()
                reg_code = m.group(2).upper().strip()
                if country_name == reg_code:
                    return reg_code
                else:
                    return f'{reg_code} / {country_name}'
            else:
                return c
def detect_region_from_text(text: Optional[str], default: Optional[str]=None) -> Optional[str]:
    if not text:
        return default
    else:
        t = str(text).strip()
        for m in list(re.finditer('\\[([^\\[\\]]+)\\]', t)) + list(re.finditer('\\(([^\\(\\)]+)\\)', t)):
            raw_inner = m.group(1).upper().strip()
            tokens = [tok.strip() for tok in re.split('[\\s/,\\-]+', raw_inner) if tok.strip()]
            for tok in tokens:
                if tok in KNOWN_REGIONS and tok not in REGION_STOPWORDS:
                    return tok
                else:
                    if tok in COUNTRY_NAME_TO_REGION:
                        return COUNTRY_NAME_TO_REGION[tok]
            if raw_inner in COUNTRY_NAME_TO_REGION:
                return COUNTRY_NAME_TO_REGION[raw_inner]
        m_note = re.search('(?:Region|Регион):\\s*([А-Яа-яA-Za-z0-9_ /-]{2,20})', t, re.IGNORECASE)
        if m_note:
            inner_note = m_note.group(1).upper().strip()
            for tok in re.split('[\\s/,\\-]+', inner_note):
                if tok in KNOWN_REGIONS and tok not in REGION_STOPWORDS:
                    return tok
                else:
                    if tok in COUNTRY_NAME_TO_REGION:
                        return COUNTRY_NAME_TO_REGION[tok]
        for kr in KNOWN_REGIONS:
            if kr in REGION_STOPWORDS:
                continue
            else:
                if t.lower().endswith(f'_{kr.lower()}') or t.lower().endswith(f'-{kr.lower()}'):
                    return kr
        t_up = t.upper()
        for c_name, code in COUNTRY_NAME_TO_REGION.items():
            if len(c_name) >= 4 and re.search('\\b' + re.escape(c_name) + '\\b', t_up):
                    return code
        return default
def sanitize_title(text: str) -> str:
    t = (text or '').replace('【', ' | ').replace('】', ' | ').replace('►', ' | ')
    t = re.sub('\\s*\\|\\s*', ' | ', t)
    t = re.sub('(\\s*\\|\\s*)+', ' | ', t)
    t = re.sub('^\\s*\\|\\s*', '', t)
    t = re.sub('\\s*\\|\\s*$', '', t)
    return re.sub('\\s+', ' ', t).strip()
def fit_title_length(text: str, max_len: int=100, preserve_suffix: Optional[str]=None) -> str:
    t = sanitize_title(text)
    if preserve_suffix:
        preserve_suffix = sanitize_title(preserve_suffix)
    if len(t) <= max_len:
        return t
    else:
        if preserve_suffix:
            suff = f' {preserve_suffix.strip()}'
            avail = max(10, max_len - len(suff))
            trimmed = t[:avail].strip()
            last_space = trimmed.rfind(' ')
            if last_space > avail - 15 and last_space > 0:
                    trimmed = trimmed[:last_space].strip()
            return f'{trimmed}{suff}'
        else:
            trimmed = t[:max_len].strip()
            last_space = trimmed.rfind(' ')
            if last_space > max_len - 15 and last_space > 0:
                    trimmed = trimmed[:last_space].strip()
            return trimmed
CYRILLIC_TO_LATIN = {'а': 'a', 'б': 'b', 'в': 'v', 'г': 'g', 'д': 'd', 'е': 'e', 'ё': 'yo', 'ж': 'zh', 'з': 'z', 'и': 'i', 'й': 'y', 'к': 'k', 'л': 'l', 'м': 'm', 'н': 'n', 'о': 'o', 'п': 'p', 'р': 'r', 'с': 's', 'т': 't', 'у': 'u', 'ф': 'f', 'х': 'kh', 'ц': 'ts', 'ч': 'ch', 'ш': 'sh', 'щ': 'shch', 'ъ': '', 'ы': 'y', 'ь': '', 'э': 'e', 'ю': 'yu', 'я': 'ya', 'А': 'A', 'Б': 'B', 'В': 'V', 'Г': 'G', 'Д': 'D', 'Е': 'E', 'Ё': 'Yo', 'Ж': 'Zh', 'З': 'Z', 'И': 'I', 'Й': 'Y', 'К': 'K', 'Л': 'L', 'М': 'M', 'Н': 'N', 'О': 'O', 'П': 'P', 'Р': 'R', 'С': 'S', 'Т': 'T', 'У': 'U', 'Ф': 'F', 'Х': 'Kh', 'Ц': 'Ts', 'Ч': 'Ch', 'Ш': 'Sh', 'Щ': 'Shch', 'Ъ': '', 'Ы': 'Y', 'Ь': '', 'Э': 'E', 'Ю': 'Yu', 'Я': 'Ya'}
def sanitize_funpay_en_text(text: Optional[str]) -> str:
    if not text:
        return ''
    else:
        translit = ''.join((CYRILLIC_TO_LATIN.get(char, char) for char in str(text)))
        pure_latin = re.sub('[\\u0400-\\u04FF]', '', translit)
        pure_latin = re.sub('[ \\t]+', ' ', pure_latin)
        pure_latin = re.sub('\\n\\s*\\n\\s*\\n+', '\n\n', pure_latin)
        return pure_latin.strip()