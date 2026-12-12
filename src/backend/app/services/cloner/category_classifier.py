# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/cloner/category_classifier.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import re
from typing import Optional
def is_telegram_stars_product(title: Optional[str], item_type: Optional[str]=None) -> bool:
    t = (title or '').lower().strip()
    it = (item_type or '').lower().strip()
    if it in ['telegram_stars', 'tg_stars', 'tg-stars'] or (it in ['telegram', 'tg'] and 'premium' not in t and ('премиум' not in t)):
        return True
    else:
        game_markers = ['steam', 'key', 'ключ', 'gift', 'гифт', 'playstation', 'ps4', 'ps5', 'xbox', 'nintendo', 'gog', 'epic', 'ubisoft', 'ea app', 'origin', 'rockstar', 'диск', 'активаци', 'edition', 'издание']
        if any((m in t for m in game_markers)):
            return False
        else:
            has_tg = bool(re.search('\\b(telegram|телеграм|тг|fragment)\\b', t)) or 'telegram' in it or 'tg' in it
            has_stars = bool(re.search('\\b(stars?|звезд\\w*|звёзд\\w*)\\b', t)) or '⭐' in t or 'star' in it or ('звезд' in it)
            if has_tg and has_stars and (not ('premium' in t or 'премиум' in t)):
                return True
            else:
                return False
def is_telegram_premium_product(title: Optional[str], item_type: Optional[str]=None) -> bool:
    t = (title or '').lower().strip()
    it = (item_type or '').lower().strip()
    if it in ['telegram_premium', 'tg_premium', 'tg-premium', 'tg-prem']:
        return True
    else:
        game_markers = ['steam', 'key', 'ключ', 'gift', 'гифт', 'playstation', 'ps4', 'ps5', 'xbox', 'nintendo', 'gog', 'epic', 'ubisoft', 'ea app', 'origin', 'rockstar', 'edition', 'издание']
        if any((m in t for m in game_markers)):
            return False
        else:
            has_tg = bool(re.search('\\b(telegram|телеграм|тг|fragment)\\b', t)) or 'telegram' in it or 'tg' in it
            has_prem = bool(re.search('\\b(premium|премиум)\\b', t))
            return has_tg and has_prem
def is_telegram_product(title: Optional[str], item_type: Optional[str]=None) -> bool:
    it = (item_type or '').lower().strip()
    if it in ['telegram', 'tg', 'telegram_stars', 'tg_stars', 'tg-stars', 'telegram_premium', 'tg_premium', 'tg-prem']:
        return True
    else:
        return is_telegram_stars_product(title, item_type) or is_telegram_premium_product(title, item_type)