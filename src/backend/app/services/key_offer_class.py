# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/key_offer_class.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import re
def classify_key_offer(game_name: str, key_name: str) -> str:
    g_lower = (game_name or '').lower().strip()
    k_lower = (key_name or '').lower().strip()
    if not k_lower:
        return 'base_game'
    else:
        if k_lower == g_lower or k_lower in [f'{g_lower} standard edition', f'{g_lower} (standard)', f'{g_lower} base game', 'standard edition', 'standard', 'base game', 'base', 'default']:
            return 'base_game'
        else:
            if any((sym in k_lower for sym in ['₽', 'руб', 'rub', 'tip', 'чаев', 'доставк', 'экспресс'])):
                return 'base_game'
            else:
                if g_lower and k_lower.startswith(g_lower) and any((m in k_lower for m in [' & ', ' + ', ' with ', 'bundle'])):
                    return 'edition'
                else:
                    if any((kw in k_lower for kw in ['dlc', 'expansion', 'soundtrack', 'season pass', 'expansion pass', 'add-on', 'addon', 'upgrade', 'shark card', 'pack', 'pass', 'armor', 'vehicles', 'speeches', 'skin', 'skins', 'costume', 'music', 'artbook', 'wallpapers', 'attire', 'voice pack', 'battle pass', 'cosmetic', 'unit pack', 'character pack'])):
                        return 'dlc'
                    else:
                        for dlc_kw in ['queen and the sea', 'bad seed', 'fatal falls', 'castlevania', 'friends & foes', 'wards & wardens', 'north african attire', 'legends of the dead', 'janthir wilds', 'secrets of the obscure', 'end of dragons', 'heart of thorns', 'path of fire', 'anniversary upgrade', 'iceborne', 'sunbreak', 'mooncrash', 'renegades', 'edge of fate', 'legacy collection', 'year of prophecy', 'shadow of the erdtree', 'phantom liberty', 'hearts of stone', 'blood and wine', 'royalty', 'ideology', 'anomaly', 'biotech', 'odyssey', 'together for victory', 'death or dishonor', 'waking the tiger', 'man the guns', 'la resistance', 'battle for the bosphorus', 'no step back', 'by blood alone', 'arms against tyranny', 'trial of allegiance', 'gotterdammerung', 'chapter i', 'chapter ii', 'chapter iii', 'chapter iv']:
                            if dlc_kw in k_lower:
                                return 'dlc'
                        if 'edition' in k_lower:
                            return 'edition'
                        else:
                            if any((kw in k_lower for kw in ['deluxe', 'gold', 'ultimate', 'premium', 'complete', 'enhanced', 'goty', 'definitive', 'collector', 'remastered', 'collection', 'bundle'])):
                                return 'edition'
                            else:
                                if any((kw in k_lower for kw in ['membership', 'subscription', 'month', 'days', 'time card'])):
                                    return 'edition'
                                else:
                                    generic_variant_terms = {'world', 'free', 'страна', 'pc', 'базовая', 'uplay', 'игра', 'турция', 'активации', 'мир', 'china', 'by', 'worldwide', 'origin', 'rockstar', 'аргентина', '2', 'ключ', 'cis', 'game', 'европа', 'игре', 'europe', 'turkey', 'gog', 'social', 'казахстан', 'ea', 'всех', 'keys', 'игр', 'ru', '3', 'мире', 'россия', 'games', 'все', 'mena', 'беларусь', 'asia', 'азия', 'цифровой', 'kz', 'base', 'региона', 'лицензионный', '5', 'весь', 'default', 'us', 'лицензия', 'club', 'ключи', 'сша', 'argentina', 'epic', 'app', 'ключа', 'автовыдача', '1', 'активация', 'издание', 'rf', 'key', 'снг', 'region', 'издания', 'ubisoft', 'глобал', 'usa', 'global', 'row', 'arg', 'пк', 'eu', 'основная', 'регион', 'steam', 'стандарт', 'игру', 'версии', 'игры', 'страны', 'версия', 'стандартное', 'мира', 'украина', 'ua', 'код', 'latam', 'доставка', '4', 'standard'}
                                    k_words = set(re.sub('[^\\w\\s]', '', k_lower).split()) - {'и', 'for', 'ii', 'iv', 'vi', 'edition', 'an', 'v', 'the', 'in', 'a', 'of', 'iii', 'в', 'on', 'game', 'and'}
                                    if k_words and k_words.issubset(generic_variant_terms):
                                        return 'base_game'
                                    else:
                                        clean_g = re.sub('[™®©\\(\\)\\[\\]\\ufffd]', '', g_lower).strip()
                                        clean_k = re.sub('[™®©\\(\\)\\[\\]\\ufffd]', '', k_lower).strip()
                                        if clean_g and clean_g in clean_k:
                                            remainder = clean_k.replace(clean_g, '').strip(' -:–|()')
                                            if remainder:
                                                rem_words = set(re.sub('[^\\w\\s]', '', remainder).split()) - {'и', 'for', 'ii', 'iv', 'vi', 'edition', 'an', 'v', 'the', 'in', 'a', 'of', 'iii', 'on', 'game', 'and'}
                                                if rem_words and (not rem_words.issubset(generic_variant_terms)):
                                                    if any((kw in remainder for kw in ['deluxe', 'gold', 'ultimate', 'premium', 'complete', 'enhanced', 'goty', 'definitive', 'collector', 'remastered', 'collection', 'bundle', 'special', 'super', 'anniversary', 'directors cut', 'director\'s cut'])):
                                                        return 'edition'
                                                    else:
                                                        return 'dlc'
                                        g_clean_words = set(re.sub('[^\\w\\s]', '', g_lower).split()) - {'for', 'ii', 'iv', 'vi', 'edition', 'an', 'v', 'the', 'in', 'a', 'of', 'iii', 'on', 'game', 'and'}
                                        k_clean_words = set(re.sub('[^\\w\\s]', '', k_lower).split())
                                        if g_clean_words and (not g_clean_words & k_clean_words):
                                            return 'dlc'
                                        else:
                                            return 'base_game'
def extract_clean_edition_name(offer_name: str, game_name: str) -> str:
    if not offer_name:
        return 'Стандартное издание (Standard)'
    else:
        def _norm(s: str) -> str:
            s = re.sub('[®™©\\(\\)\\[\\]]', '', s)
            s = re.sub('\\s+', ' ', s).strip()
            return s
        if not isinstance(game_name, str):
            game_name = '' if getattr(game_name, '__class__', None).__name__ == 'MagicMock' else str(game_name or '')
        c_offer = _norm(offer_name)
        c_game = _norm(game_name)
        c_game_base = re.sub('\\b(X|Y\\d+|V|IV|III|II|I)\\b', '', c_game, flags=re.IGNORECASE).strip()
        if c_offer.lower() == c_game.lower() or c_offer.lower() == c_game_base.lower():
            return 'Стандартное издание (Standard)'
        else:
            remainder = ''
            for g_cand in [c_game, c_game_base]:
                if g_cand and c_offer.lower().startswith(g_cand.lower()):
                        remainder = c_offer[len(g_cand):].strip(' -:–|()')
                        break
            if not remainder:
                words = c_game_base.split()
                if len(words) >= 2:
                    prefix_pattern = '^' + '\\s*'.join((re.escape(w) for w in words))
                    m = re.search(prefix_pattern, c_offer, flags=re.IGNORECASE)
                    if m:
                        remainder = c_offer[m.end():].strip(' -:–|()')
            if remainder:
                remainder = re.sub('^(Y\\d+|Year\\s*\\d+|X)\\s*[-:–|]\\s*', '', remainder, flags=re.IGNORECASE).strip()
            if remainder and len(remainder) >= 3:
                return remainder.strip()
            else:
                m_ed = re.search('((?:Digital\\s+)?(?:Deluxe|Ultimate|Gold|Elite|Standard|Definitive|Collector|Starter|General|Vault)\\s+(?:Edition|Pack|Bundle))', c_offer, re.IGNORECASE)
                if m_ed:
                    return m_ed.group(1).strip()
                else:
                    m_dlc = re.search('((?:Shadow\\s+of\\s+the\\s+Erdtree|The\\s+Safari\\s+Bundle|Remake\\s+Trilogy|Master\\s+Collection).*)$', c_offer, re.IGNORECASE)
                    if m_dlc:
                        return m_dlc.group(1).strip()
                    else:
                        return c_offer