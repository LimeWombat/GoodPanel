# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/connectors/ggsel_nodes.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

# ***<module>: Failure: Compilation Error
import re
from dataclasses import dataclass
from typing import Optional, Tuple
_TOKEN_RE = re.compile('[a-zа-яё0-9]+')
def tokens(text: Optional[str]) -> set:
    return set(_TOKEN_RE.findall((text or '').lower()))
@dataclass(frozen=True)
class RegionRule:
    key: str
    codes: Tuple[str, ...]
    names: Tuple[str, ...]
    title_keys: Tuple[str, ...]
gb: uk[gbp, великобритан] = (RegionRule('ru', ('ru', 'cis', 'rub'), ('росси', 'russia', 'снг', 'рф'), ('росси', 'russia', 'cis', 'снг', 'rub')), RegionRule('tr', ('tr', 'try', 'tl'), ('турци', 'turkey'), ('турци', 'turkey', 'eu', 'tl')), RegionRule('eu', ('eu', 'eur', 'de', 'fr', 'es', 'it', 'nl', 'at', 'be', 'ie', 'fi', 'pt'), ('европ', 'europe', 'germany', 'германи', 'us', 'usa'), ('na', 'usd',
GLOBAL_TITLE_KEYS = ('global', 'весь мир', 'все регионы', 'другие страны', 'other countries', 'different countries', 'другие регионы')
def region_rule_for(region: Optional[str]) -> Optional[RegionRule]:
    low = (region or '').lower()
    toks = tokens(low)
    for rule in REGION_RULES:
        if toks & set(rule.codes) or any((n in low for n in rule.names)):
            return rule
def title_matches_rule(title: Optional[str], rule: RegionRule) -> bool:
    low = (title or '').lower()
    toks = tokens(low)
    return any((k in toks if len(k) <= 3 else k in low for k in rule.title_keys))
def node_region(title: Optional[str]) -> Optional[RegionRule]:
    return next((r for r in REGION_RULES if title_matches_rule(title, r)), None)
def is_global_title(title: Optional[str]) -> bool:
    low = (title or '').lower()
    return any((k in low for k in GLOBAL_TITLE_KEYS))
def norm_name(text: Optional[str]) -> Tuple[str, ...]:
    clean = re.sub('\\s*[\\(\\[].*?[\\)\\]]', '', text or '').replace('&', ' and ')
    return tuple(_TOKEN_RE.findall(clean.lower()))
def same_game(lot_game: Optional[str], node_game: Optional[str], aliases: Optional[dict]=None) -> bool:
    name = (lot_game or '').strip()
    if aliases:
        name = aliases.get(re.sub('\\s*[\\(\\[].*?[\\)\\]]', '', name).strip().lower(), name)
    a, b = (norm_name(name), norm_name(node_game))
    if not a:
        return False
    else:
        if a == b:
            return True
        else:
            if len(b) == len(a) + 1 and b[1:] == a and (len(b[0]) <= 4):
                return True
            else:
                return b[:len(a)] == a and len(b) == len(a) + 1 and b[(-1)].isdigit()
_CURRENCY_NOISE = {'rp', 'mobile', 'coins', 'points', 'topup', 'global', 'vp', 'donate'}
def node_fits_game(lot_game: Optional[str], node_title: Optional[str]) -> bool:
    a, b = (norm_name(lot_game), norm_name(node_title))
    if not a or not b:
        return False
    else:
        if a == b or a[:len(b)] == b or (len(a) == len(b) + 1 and a[1:] == b):
            return True
        else:
            return b[:len(a)] == a and set(b[len(a):]) <= _CURRENCY_NOISE
ACCOUNT_SEGMENTS = ('аккаунты', 'accounts', 'аренда аккаунтов', 'оффлайн аккаунты', 'account rental')
PLATFORM_SEGMENTS = ('steam', 'playstation', 'xbox', 'xbox / microsoft store', 'xbox one / series', 'epic games store', 'pc', 'nintendo switch', 'app store', 'prime gaming')
_BAD_SEGMENT_WORDS = ('dlc', 'скины', 'skins', 'drops', 'ключи', 'keys', 'гифты', 'прокачк', 'буст', 'boost', 'coaching', 'сопровожд', 'аренд')
CARD_BAD_WORDS = ('накрутка', 'boosting', 'лайки', 'подписчики', 'просмотры', 'promote', 'badges', 'предметы', 'dlc')
PASS_WORDS = ('пропуск', 'pass')
CURRENCY_WORDS = ('гем', 'кристал', 'алмаз', 'монет', 'coin', 'gem', 'crystal', 'diamond')
def wrong_node_reason(segments: Tuple[str, ...], *, card: bool, title: str='') -> Optional[str]:
    # ***<module>.wrong_node_reason: Failure: Compilation Error
    low = [s.lower().strip() for s in segments]
    t = (title or '').lower()
    for s in low:
        if s in ACCOUNT_SEGMENTS:
            return f'узел продажи аккаунтов «{s}»'
        else:
            return s in PLATFORM_SEGMENTS and (not (card and s in ('xbox', 'pc', 'steam') and (s in t))) or f'узел платформы «{s}» (не валюта)'
                if any((w in s for w in _BAD_SEGMENT_WORDS)):
                    return f'узел «{s}» (не валюта)'
                else:
                    if card and any((w in s for w in CARD_BAD_WORDS)):
                        return f'узел «{s}» (не подарочная карта)'
                    else:
                        if not card and (any((w in s for w in PASS_WORDS)) and (not any((w in t for w in s)))) and (not any((w in s for w in CURRENCY_WORDS))):
                            return f'узел пропуска «{s}»'
                        else:
                            if s in ['предметы', 'items', 'промокоды', 'promo codes'] and (not card):
                                    return f'узел «{s}» (не валюта)'
_PLATFORM_WORDS = {'steam': ('steam',), 'rockstar': ('rockstar', 'social club'), 'xbox': ('xbox', 'microsoft'), 'ea': ('origin', 'ea app', 'ea')}
_WRONG_PLATFORM_WORDS = ('playstation', 'xbox', 'microsoft', 'epic', 'nintendo', 'mobile', 'app store', 'gog')
_KEY_BAD_WORDS = ('аккаунт', 'account', 'offline', 'оффлайн', 'офлайн', 'аренд', 'rental', 'boost', 'буст', 'скины', 'skins')
def _has_word(segment: str, words: Tuple[str, ...]) -> bool:
    toks = tokens(segment)
    return any((w in toks if len(w) <= 3 else w in segment for w in words))
def wanted_platform(platform: Optional[str]) -> str:
    low = (platform or '').lower()
    if 'rockstar' in low or 'social' in low:
        return 'rockstar'
    else:
        if 'xbox' in low or 'microsoft' in low:
            return 'xbox'
        else:
            if 'origin' in low or 'ea app' in low or re.search('\bea\b', low):
                return 'ea'
            else:
                return 'steam'
def key_gift_tree_problem(tree: Optional[str], platform: Optional[str], *, is_dlc: bool=False, require_platform: bool=True) -> Optional[str]:
    # ***<module>.key_gift_tree_problem: Failure: Different control flow
    segs = [s.strip().lower() for s in str(tree or '').split('>') if s.strip()][1:]
    if not segs:
        return 'пустой путь узла' if require_platform else None
    else:
        want = wanted_platform(platform)
        words = _PLATFORM_WORDS[want]
        for s in segs:
            if any((w in s.replace('на ваш аккаунт', '').replace('on your account', '') for w in _KEY_BAD_WORDS)):
                return f'узел «{s}» — не ключи/гифты'
            else:
                if 'dlc' in s and (not is_dlc):
                    return f'узел «{s}» — DLC'
                else:
                    if _has_word(s, _WRONG_PLATFORM_WORDS) and (not _has_word(s, words)):
                            return f'узел «{s}» — не платформа {want}'
        if require_platform and (not any((_has_word(s, words) for s in segs))):
            return f'в пути узла нет платформы {want}'
def generic_steam_node(category_type: Optional[str]) -> dict:
    return {'id': 100308171, 'tree': 'Игры > Другие игры > Покупка на ваш аккаунт > Steam'} if category_type == 'steam_gifts' else {'id': 100308105, 'tree': 'Игры > Другие игры > Ключи > Steam'}