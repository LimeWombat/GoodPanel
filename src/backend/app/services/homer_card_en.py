# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/homer_card_en.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import re
from typing import Tuple
CYRILLIC_RE = re.compile('[А-Яа-яЁё]')
class CyrillicLeftError(ValueError):
    pass
CATEGORY_EN = {'ИГРОВОЙ ДОНАТ': 'GAME TOP-UP', 'ПОДАРОЧНАЯ КАРТА': 'GIFT CARD', 'ПОДАРОК STEAM': 'STEAM GIFT', 'КЛЮЧ STEAM': 'STEAM KEY', 'КЛЮЧ ROCKSTAR': 'ROCKSTAR KEY', 'КЛЮЧ EA APP': 'EA APP KEY', 'КЛЮЧ XBOX': 'XBOX KEY', 'КЛЮЧ UBISOFT': 'UBISOFT KEY', 'КЛЮЧ GOG': 'GOG KEY', 'TELEGRAM ПРЕМИУМ': 'TELEGRAM PREMIUM', 'TELEGRAM STARS': 'TELEGRAM STARS', 'ПОПОЛНЕНИЕ STEAM': 'STEAM WALLET TOP-UP', 'ЦИФРОВОЙ ТОВАР': 'DIGITAL ITEM'}
REGION_EN = {'РОССИЯ (RU)': 'RUSSIA (RU)', 'КАЗАХСТАН (KZ)': 'KAZAKHSTAN (KZ)', 'УКР. UA': 'UKRAINE (UA)', 'СНГ (CIS)': 'CIS', 'БЕЛАРУСЬ (BY)': 'BELARUS (BY)', 'ТУРЦИЯ (TR)': 'TURKEY (TR)', 'GLOBAL': 'GLOBAL', 'США (US)': 'USA (US)', 'ЕВРОПА (EU)': 'EUROPE (EU)', 'ГЕРМАНИЯ (DE)': 'GERMANY (DE)', 'ВЕЛИКОБРИТАНИЯ (UK)': 'UNITED KINGDOM (UK)', 'ВЕЛИКОБРИТАНИЯ (GB)': 'UNITED KINGDOM (GB)', 'ПОЛЬША (PL)': 'POLAND (PL)', 'АРГЕНТИНА (AR)': 'ARGENTINA (AR)', 'БРАЗИЛИЯ (BR)': 'BRAZIL (BR)', 'КИТАЙ (CN)': 'CHINA (CN)', 'ЯПОНИЯ (JP)': 'JAPAN (JP)', 'КОРЕЯ (KR)': 'KOREA (KR)', 'LATAM': 'LATAM', 'MENA': 'MENA', 'ЮЖНАЯ АЗИЯ': 'SOUTH ASIA', 'АЗИЯ': 'ASIA', 'ИНДИЯ (IN)': 'INDIA (IN)', 'ИНДОНЕЗИЯ (ID)': 'INDONESIA (ID)', 'МАЛАЙЗИЯ (MY)': 'MALAYSIA (MY)', 'ФИЛИППИНЫ (PH)': 'PHILIPPINES (PH)', 'ТАИЛАНД (TH)': 'THAILAND (TH)', 'ВЬЕТНАМ (VN)': 'VIETNAM (VN)', 'СИНГАПУР (SG)': 'SINGAPORE (SG)', 'АВСТРАЛИЯ (AU)': 'AUSTRALIA (AU)', 'КАНАДА (CA)': 'CANADA (CA)', 'ШВЕЙЦАРИЯ (CH)': 'SWITZERLAND (CH)', 'НОРВЕГИЯ (NO)': 'NORWAY (NO)', 'ШВЕЦИЯ (SE)': 'SWEDEN (SE)', 'ИРЛАНДИЯ (IE)': 'IRELAND (IE)', 'ФРАНЦИЯ (FR)': 'FRANCE (FR)', 'НОВАЯ ЗЕЛАНДИЯ (NZ)': 'NEW ZEALAND (NZ)', 'МЕКСИКА (MX)': 'MEXICO (MX)', 'ЧИЛИ (CL)': 'CHILE (CL)', 'КОЛУМБИЯ (CO)': 'COLOMBIA (CO)', 'ПЕРУ (PE)': 'PERU (PE)', 'УРУГВАЙ (UY)': 'URUGUAY (UY)', 'КОСТА-РИКА (CR)': 'COSTA RICA (CR)', 'КУВЕЙТ (KW)': 'KUWAIT (KW)', 'КАТАР (QA)': 'QATAR (QA)', 'САУДОВСКАЯ АРАВИЯ (SA)': 'SAUDI ARABIA (SA)', 'ОАЭ (AE)': 'UAE (AE)', 'ОАЭ': 'UAE', 'ЮАР (ZA)': 'SOUTH AFRICA (ZA)', 'ИЗРАИЛЬ (IL)': 'ISRAEL (IL)', 'ПАКИСТАН (PK)': 'PAKISTAN (PK)', 'ЮГО-ВОСТОЧНАЯ АЗИЯ (SEA)': 'SOUTHEAST ASIA (SEA)', 'КАМБОДЖА (KH)': 'CAMBODIA (KH)', 'СЕВЕРНАЯ АМЕРИКА (NA)': 'NORTH AMERICA (NA)', 'АМЕРИКА': 'AMERICAS', 'ТАЙВАНЬ (TW)': 'TAIWAN (TW)', 'ГОНКОНГ (HK)': 'HONG KONG (HK)', 'БАНГЛАДЕШ (BD)': 'BANGLADESH (BD)'}
TITLE_EN = {'ОТ 100 ЗВЁЗД': 'FROM 100 STARS', 'ЗВЁЗДЫ': 'STARS', '12 МЕСЯЦЕВ': '12 MONTHS', '6 МЕСЯЦЕВ': '6 MONTHS', '3 МЕСЯЦА': '3 MONTHS', 'БАЛАНС KZT (ТЕНГЕ)': 'BALANCE KZT (TENGE)', 'БАЛАНС UAH (ГРИВНА)': 'BALANCE UAH (HRYVNIA)', 'БАЛАНС USD (ДОЛЛАР)': 'BALANCE USD (DOLLAR)', 'БАЛАНС RUB (РОССИЯ)': 'BALANCE RUB (RUSSIA)'}
def contains_cyrillic(text: str) -> bool:
    return bool(CYRILLIC_RE.search(text or ''))
def en_product_title(product_title: str) -> str:
    title = ' '.join((product_title or '').split())
    out = TITLE_EN.get(title, title)
    if contains_cyrillic(out):
        raise CyrillicLeftError(f'no English title for {title!r}')
    else:
        return out
def en_category_title(category_title: str) -> str:
    parts = [p.strip() for p in (category_title or '').split('•')]
    out = []
    for i, part in enumerate(parts):
        table = CATEGORY_EN if i == 0 else REGION_EN
        word = table.get(part, part)
        if contains_cyrillic(word):
            raise CyrillicLeftError(f'no English form for {part!r}')
        else:
            out.append(word)
    return ' • '.join(out)
def en_card_texts(category_title: str, product_title: str) -> Tuple[str, str]:
    return (en_category_title(category_title), en_product_title(product_title))