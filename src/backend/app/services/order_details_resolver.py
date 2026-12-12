# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/order_details_resolver.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import re
from dataclasses import dataclass
from typing import Any, List, Optional
from app.core.i18n import tr
from app.services.cloner.category_classifier import is_telegram_premium_product, is_telegram_product, is_telegram_stars_product
@dataclass
class OrderPurchaseDetails:
    clean_game_name: str
    region_country: str
    variant_edition: str
    formatted_block: str
    @property
    def clean_title(self) -> str:
        return self.clean_game_name
    @property
    def region(self) -> str:
        return self.region_country
    @property
    def variant(self) -> str:
        return self.variant_edition
def clean_product_title(raw_title: Optional[str]) -> str:
    if not raw_title or not str(raw_title).strip():
        return tr('Товар')
    else:
        title = str(raw_title).strip()
        if is_telegram_stars_product(title):
            return 'Telegram Stars'
        else:
            if is_telegram_premium_product(title):
                return 'Telegram Premium'
            else:
                if is_telegram_product(title):
                    return 'Telegram'
                else:
                    t_low = title.lower()
                    if 'steam' in t_low and any((w in t_low for w in ['пополнение', 'wallet', 'кошелек', 'баланс'])):
                        return tr('Пополнение баланса Steam')
                    else:
                        cleaned = re.sub('【[^】]*】', ' ', title)
                        cleaned = re.sub('\\[[^\\]]*\\]', ' ', cleaned)
                        cleaned = re.sub('\\((CIS|GLOBAL|RU|TR|KZ|UA|ARG|AR|US|USA|EU|WW|РОССИЯ|СНГ|ВЕСЬ МИР)[^\\)]*\\)', ' ', cleaned, flags=re.IGNORECASE)
                        noise_patterns = ['\\|\\s*gift\\s*card\\s*/\\s*подарочная\\s*карта', 'gift\\s*card\\s*/\\s*подарочная\\s*карта', 'gift\\s*card', 'подарочная\\s*карта', '⚡\\s*авто-выдача\\s*24/7', '⚡\\s*автовыдача', '🔥\\s*россия\\s*/\\s*снг', '⚡\\s*моментально', '🔥\\s*быстрая\\s*выдача', '⚡\\s*быстро', 'авто-выдача\\s*24/7', 'автовыдача\\s*24/7', 'автовыдача', 'моментальная\\s*выдача', 'быстрая\\s*выдача', 'автодоставка', '24/7', 'steam\\s+key', 'steam\\s+gift', 'steam\\s+подарок', 'ключ\\s+steam', 'гифт\\s+steam', 'лицензионный\\s+ключ', 'steam\\s+ключ', 'донат\\s+по\\s+[^|]+']
                        for np in noise_patterns:
                            cleaned = re.sub(np, ' ', cleaned, flags=re.IGNORECASE)
                        cleaned = re.sub('[⚡🔥⭐★✨💎🎮🚀🔑📦🎁]', ' ', cleaned)
                        cleaned = re.sub('\\[\\s*\\]', ' ', cleaned)
                        cleaned = re.sub('\\(\\s*\\)', ' ', cleaned)
                        cleaned = re.sub('\\s+', ' ', cleaned).strip()
                        cleaned = cleaned.strip(' -:|/·•')
                        return cleaned or title
def extract_region_from_text(text: Optional[str]) -> Optional[str]:
    if not text:
        return
    else:
        t = str(text).strip()
        from app.services.cloner.regions import detect_region_from_text, region_label_for_ui
        reg_code = detect_region_from_text(t)
        if reg_code:
            t_low = t.lower()
            if reg_code == 'CIS':
                if 'россия' in t_low or 'ru' in t_low:
                    return tr('Россия / СНГ (CIS)')
                else:
                    return tr('СНГ (CIS)')
            else:
                return region_label_for_ui(reg_code)
def resolve_order_purchase_details(product_name: Optional[str]=None, subcategory: Optional[str]=None, options: Optional[List[Any]]=None, cloned_lot: Optional[Any]=None, category_type: Optional[str]=None, amount: Optional[float]=None, currency: Optional[str]='RUB', order: Optional[Any]=None, item_type: Optional[str]=None) -> OrderPurchaseDetails:
    # ***<module>.resolve_order_purchase_details: Failure: Compilation Error
    category_type = category_type or item_type
    if order:
        if not product_name:
            product_name = getattr(order, 'product_name', None)
        if not subcategory:
            subcategory = getattr(order, 'subcategory', None)
        if amount is None:
            amount = getattr(order, 'total_price', None)
        if not currency:
            currency = getattr(order, 'currency', 'RUB')
    game_name = None
    if cloned_lot and getattr(cloned_lot, 'game_name', None):
        game_name = clean_product_title(cloned_lot.game_name)
    else:
        if product_name:
            game_name = clean_product_title(product_name)
        else:
            game_name = tr('Товар')
    cat = (category_type or (cloned_lot.category_type if cloned_lot else None) or '').lower()
    region = None
    if options:
        for opt in options:
            if not isinstance(opt, dict):
                continue
            else:
                opt_name = str(opt.get('name') or '').lower()
                opt_val = str(opt.get('user_data') or opt.get('value') or '').strip()
                if any((w in opt_name for w in ['регион', 'страна', 'region', 'country'])):
                    found_reg = extract_region_from_text(opt_val) or opt_val
                    if found_reg:
                        region = found_reg
                        break
                extracted = extract_region_from_text(opt_val)
                if extracted and (not region):
                        region = extracted
    if not region and subcategory:
            region = extract_region_from_text(subcategory)
    if not region and cloned_lot and getattr(cloned_lot, 'region', None):
                region = extract_region_from_text(cloned_lot.region) or cloned_lot.region
    if not region and product_name:
            region = extract_region_from_text(product_name)
    if not region and is_telegram_product(f"{game_name} {product_name or ''}", cat):
            region = tr('Весь мир (Global)')
    if not region:
        region = tr('Весь мир (Global)')
    variant = None
    selected_variants = []
    if options:
        for opt in options:
            if not isinstance(opt, dict):
                continue
            else:
                opt_name = str(opt.get('name') or '').lower()
                opt_val = str(opt.get('user_data') or opt.get('value') or opt.get('variant') or opt.get('variant_title') or '').strip()
                if not opt_val:
                    continue
                else:
                    if any((w in opt_val.lower() or w in opt_name for w in ['проверил', 'подтверждаю', 'чаев', 'экспресс', 'инвайт', 'быстр'])):
                        continue
                    else:
                        if not any((w in opt_name for w in ['издание', 'edition', 'вариант', 'версия', 'version', 'dlc', 'дополнение', 'пак', 'номинал'])):
                            continue
                        else:
                            clean_val = re.sub('^(?:весь мир|россия|снг|global|cis|\\((?:global|cis)\\))\\s*', '', opt_val, flags=re.IGNORECASE).strip()
                            clean_val = re.sub('\\(\\+\\d+\\s*(?:₽|rub)\\)', '', clean_val, flags=re.IGNORECASE).strip()
                            clean_val = re.sub('\\[(CIS|GLOBAL|RU|TR|KZ|UA|ARG|US|EU)\\]', '', clean_val, flags=re.IGNORECASE).strip()
                            m_paren = re.search('\\(([^)]+)\\)$', clean_val)
                            var_item = None
                            if m_paren and len(m_paren.group(1)) > 1 and (not any((r in m_paren.group(1).lower() for r in ['global', 'cis', 'ru', 'dlc', 'длс', 'дополнение']))):
                                var_item = m_paren.group(1).strip()
                            else:
                                if clean_val:
                                    var_item = clean_val
                                else:
                                    var_item = opt_val
                            if var_item and var_item not in selected_variants:
                                    selected_variants.append(var_item)
    if selected_variants:
        variant = ' + '.join(selected_variants)
    if not variant and subcategory:
            sub_str = str(subcategory).strip()
            if any((w in sub_str.lower() for w in ['подтверждаю', 'проверил', 'правильность выбора', 'i confirm', 'чаев', 'экспресс'])):
                delim = '; ' if ';' in sub_str else ' | '
                sub_parts = [p.strip() for p in re.split('\\s*[|;]\\s*', sub_str) if p.strip()]
                valid_sub_parts = [p for p in sub_parts if any((w in p.lower() for w in ['подтверждаю', 'проверил', 'правильность выбора', 'i confirm', 'чаев', 'экспресс']))]
                sub_str = delim.join(valid_sub_parts) if valid_sub_parts else ''
            sub_low = sub_str.lower()
            if sub_low and sub_low not in ['ключи', 'гифты', 'steam', 'игры', 'keys', 'gifts']:
                    clean_sub = re.sub('^(?:весь мир|россия|снг|global|cis|\\((?:global|cis)\\))\\s*', '', sub_str, flags=re.IGNORECASE).strip()
                    m_sub_paren = re.search('\\(([^)]+)\\)$', clean_sub)
                    if m_sub_paren and len(m_sub_paren.group(1)) > 1 and (not any((r in m_sub_paren.group(1).lower() for r in ['global', 'cis', 'ru', 'подтвержд']))):
                        variant = m_sub_paren.group(1).strip()
                    else:
                        if clean_sub:
                            variant = clean_sub
                        else:
                            variant = sub_str
    raw_for_variant = f"{product_name or ''} {(cloned_lot.source_lot_title if cloned_lot else '')}".strip()
    raw_v_low = raw_for_variant.lower()
    if not variant:
        edition_patterns = [('\\b(deluxe\\s+edition)\\b', 'Deluxe Edition'), ('\\b(ultimate\\s+edition)\\b', 'Ultimate Edition'), ('\\b(premium\\s+edition)\\b', 'Premium Edition'), ('\\b(gold\\s+edition)\\b', 'Gold Edition'), ('\\b(collector\'?s\\s+edition)\\b', 'Collector\'s Edition'), ('\\b(game\\s+of\\s+the\\s+year\\s+edition|goty)\\b', 'Game of the Year Edition'), ('\\b(complete\\s+edition)\\b', 'Complete Edition'), ('\\b(definitive\\s+edition)\\b', 'Definitive Edition'), ('\\b(standard\\s+edition)\\b', 'Standard Edition'), ('\\b(season\\s+pass)\\b', 'Season Pass'), ('\\b(dlc|expansion)\\b', tr('DLC / Дополнение'))]
        for pat, ed_name in edition_patterns:
            if re.search(pat, raw_v_low):
                variant = ed_name
                break
    if variant or is_telegram_stars_product(raw_for_variant, cat):
            m_stars = re.search('(\\d+)\\s*(?:stars?|звезд\\w*|звёзд\\w*|⭐|шт)?', raw_v_low)
            if m_stars and int(m_stars.group(1)) > 0:
                variant = f'{m_stars.group(1)} ⭐'
            else:
                variant = 'Telegram Stars (⭐)'
        else:
            m_stars = re.search('(\\d+)\\s*(?:stars?|звезд\\w*|звёзд\\w*|⭐)', raw_v_low)
            if m_stars:
                variant = f'{m_stars.group(1)} ⭐'
        if not variant:
            m_months = re.search('(\\d+)\\s*(?:мес\\w*|months?)', raw_v_low)
            if m_months:
                variant = tr('{months} мес.', months=m_months.group(1))
        m_uc = re.search('(\\d+)\\s*(?:uc|гемы|гемов|vp|rp|кристалл\\w*)', raw_v_low)
        if m_uc:
            variant = m_uc.group(0).strip()
    if not variant:
        if is_telegram_stars_product(raw_for_variant, cat):
            variant = 'Telegram Stars (⭐)'
        else:
            if is_telegram_premium_product(raw_for_variant, cat):
                variant = 'Telegram Premium'
            else:
                if cat in ('steam_topup', 'topup') or 'пополнение' in raw_v_low:
                    curr_str = currency or 'RUB'
                    val_str = f'{int(amount)}' if amount and float(amount).is_integer() else f'{amount}' if amount else '100'
                    variant = f'{val_str} {curr_str}'
                else:
                    if cat in ['steam_gifts', 'steam_gift', 'gift']:
                        variant = 'Standard Edition (Steam Gift)'
                    else:
                        if cat in ['gamekeys', 'key', 'keys'] or 'key' in raw_v_low:
                            variant = tr('Standard Edition (Ключ активации)')
                        else:
                            variant = 'Standard Edition'
    if variant and any((w in variant.lower() for w in ['подтверждаю', 'проверил', 'правильность выбора', 'i confirm'])):
            delim = '; ' if ';' in variant else ' | '
            var_parts = [p.strip() for p in re.split('\\s*[|;]\\s*', variant) if p.strip()]
            cleaned_var_parts = [p for p in var_parts if any((w in p.lower() for w in ['подтверждаю', 'проверил', 'правильность выбора', 'i confirm']))]
            if cleaned_var_parts:
                variant = delim.join(cleaned_var_parts)
            else:
                variant = 'Standard Edition'
    formatted_block = tr('📋 Детали вашего заказа:\n• Товар: {game_name}\n• Регион / Страна: {region}\n• Выбранный вариант: {variant}', game_name=game_name, region=region, variant=variant)
    return OrderPurchaseDetails(clean_game_name=game_name, region_country=region, variant_edition=variant, formatted_block=formatted_block)