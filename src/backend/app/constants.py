# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/constants.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from typing import Final
DEFAULT_USD_RUB_RATE: Final[float] = 95.0
AUTO_FULFILLMENT_TTL_SECONDS: Final[int] = 1800
WAITING_BUYER_INPUT_TTL_SECONDS: Final[int] = 86400
def fulfillment_ttl_seconds(status: object) -> int:
    value = getattr(status, 'value', status)
    if value == 'waiting_buyer_input':
        return WAITING_BUYER_INPUT_TTL_SECONDS
    else:
        return AUTO_FULFILLMENT_TTL_SECONDS
FALLBACK_MARKETPLACE_FEE_SHARE: Final[float] = 0.2
def net_income_rub(paid_rub: float, fee_share: float) -> float:
    return round(paid_rub * (1.0 - fee_share), 2)
def provider_failure_buyer_template() -> str:
    from app.core.i18n import owner_lang, tr, use_lang
    with use_lang(owner_lang()):
        return tr('🤖 [Автоответ]: Здравствуйте! В данный момент автоматическое зачисление временно недоступно из-за технической ошибки на стороне платежного шлюза игры (провайдера).\n\n{order_details_block}\n\nПродавец уже уведомлен и в ближайшее время попробует провести пополнение вручную. Если пополнение не пройдёт — вам будет оформлен полный возврат средств. Спасибо за понимание!')
def manual_delivery_buyer_template() -> str:
    from app.core.i18n import owner_lang, tr, use_lang
    with use_lang(owner_lang()):
        return tr('🤖 [Автоответ]: Здравствуйте! Оплата получена, но автоматическая выдача не сработала.\n\n{order_details_block}\n\nПродавец уже уведомлен и выдаст заказ вручную в этом чате. Время работы продавца: {working_hours}. Если выдать не получится — вам будет оформлен полный возврат. Спасибо за терпение!')
WATCHDOG_DEFAULT_INTERVAL_SECONDS: Final[int] = 300
ORDER_SYNC_DEFAULT_INTERVAL_SECONDS: Final[int] = 12
class FunPayNodes:
    STEAM_KEYS: Final[int] = 1008
    STEAM_GIFTS_AND_CARDS: Final[int] = 1043
    OTHER_GAMES: Final[int] = 211
    STEAM_ACCOUNTS: Final[int] = 1086
    TELEGRAM_STARS: Final[int] = 2418
    TELEGRAM_PREMIUM: Final[int] = 1391
    MOBILE_TOPUP: Final[int] = 891
    STEAM_KEYS_STR: Final[str] = '1008'
    STEAM_GIFTS_AND_CARDS_STR: Final[str] = '1043'
    OTHER_GAMES_STR: Final[str] = '211'
    STEAM_ACCOUNTS_STR: Final[str] = '1086'
    TELEGRAM_STARS_STR: Final[str] = '2418'
    TELEGRAM_PREMIUM_STR: Final[str] = '1391'
    MOBILE_TOPUP_STR: Final[str] = '891'
class PayloadLimits:
    FUNPAY_TITLE_MAX_LEN: Final[int] = 100
    FUNPAY_DESCRIPTION_MAX_LEN: Final[int] = 3000
    GGSEL_NAME_MAX_LEN: Final[int] = 120
    GGSEL_DESCRIPTION_MAX_LEN: Final[int] = 10000
import math
from typing import Dict, Optional, Set, Tuple
DEFAULT_GGSEL_MARKUP: Final[float] = 1.3
MIN_GGSEL_SELLING_PRICE: Final[float] = 1.0
STEAM_GIFT_WHITELIST_REGIONS: Final[Tuple[str, ...]] = ('RU', 'KZ', 'UA', 'TR', 'AR', 'CIS')
RETIRED_GIFT_REGIONS: Final[Tuple[str, ...]] = ('BY',)
ALLOWED_KEY_COUNTRIES: Final[Set[str]] = {'BY', 'AR', 'AZ', 'TJ', 'RU', 'TR', 'UZ', 'UA', 'TM', 'GE', 'KZ', 'KG', 'MD', 'AM'}
HOT_GIFTCARD_REGIONS: Final[Set[str]] = {'BY', 'UK', 'AR', 'US', 'RU', 'TR', 'GLOBAL', 'BR', 'DE', 'PL', 'UA', 'IN', 'KZ', 'AE', 'EU'}
STEAM_GIFT_REGION_LABELS_RU: Final[Dict[str, str]] = {'RU': 'Россия (RU)', 'KZ': 'Казахстан (KZ)', 'UA': 'Укр. UA (UA)', 'BY': 'Беларусь (BY)', 'TR': 'Турция (TR)', 'AR': 'Аргентина (AR)', 'CIS': 'СНГ — без России, Беларуси и Укр. UA (AM, AZ, GE, KG, MD, TJ, TM, UZ)', 'RU/CIS': 'СНГ — без России, Беларуси и Укр. UA (AM, AZ, GE, KG, MD, TJ, TM, UZ)'}
STEAM_GIFT_REGION_LABELS_EN: Final[Dict[str, str]] = {'RU': 'Russia (RU)', 'KZ': 'Kazakhstan (KZ)', 'UA': 'Ukraine (UA)', 'BY': 'Belarus (BY)', 'TR': 'Turkey (TR)', 'AR': 'Argentina (AR)', 'CIS': 'CIS (excl. Russia, Belarus, Ukraine)', 'RU/CIS': 'CIS (excl. Russia, Belarus, Ukraine)'}
def round_up_price(price: float) -> float:
    return max(MIN_GGSEL_SELLING_PRICE, float(math.ceil(round(price, 6))))
def calculate_ggsel_selling_price(wholesale_rub: float, markup: Optional[float]=None) -> float:
    if markup is None:
        from app.services.business_rules import start_markup
        markup = start_markup()
    raw_retail = float(wholesale_rub) * float(markup)
    return max(MIN_GGSEL_SELLING_PRICE, round_up_price(raw_retail))