# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/fortnite_cards.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import logging
import re
from functools import lru_cache
from typing import Any, Dict, List, Optional, Tuple
logger = logging.getLogger(__name__)
PRICE_RATIO_MIN = 0.9
PRICE_RATIO_MAX = 1.3
MIN_FACE_USD = 40.0
FACE_USD_RATE: Dict[str, float] = {'USD': 1.0, 'EUR': 1.1408, 'GBP': 1.3368, 'CHF': 1.2309, 'NOK': 0.10421, 'SEK': 0.10298, 'SAR': 0.26667, 'AED': 0.27229}
EXTRA_REGIONS = frozenset({'IE', 'SA', 'SE', 'NO', 'FR', 'CH'})
GGSEL_PARENT_CATEGORY = 48129
GGSEL_SUBCATEGORY: Dict[str, int] = {'US': 100420633, 'DE': 100420631, 'FR': 100420631, 'IE': 100420631, 'EU': 100420631, 'UK': 100420631, 'CH': 100420631, 'NO': 100420631, 'SE': 100420631, 'SA': 100420635, 'AE': 100420635}
_PACK_VBUCKS = (1000, 2800, 5000, 13500)
_PACKS_USD = (8.99, 22.99, 36.99, 89.99)
_PACKS_LOCAL: Dict[str, Tuple[float, ...]] = {'USD': _PACKS_USD, 'EUR': _PACKS_USD, 'GBP': (6.99, 17.49, 27.99, 69.99)}
_CARD_ID = re.compile('^(\\d+(?:\\.\\d+)?)_([a-z]{3})$')
_NAME = re.compile('^\\s*(\\d+(?:[.,]\\d+)?)\\s*([A-Za-z]{3})\\s*$')
def is_fortnite_card(category_id: Any) -> bool:
    cid = str(category_id or '').lower()
    return cid.startswith('fortnite_') and (not cid.startswith('fortnite_packs'))
def region_of(category_id: Any) -> str:
    return str(category_id or '').rsplit('_', 1)[(-1)].upper()
def region_allowed(category_id: Any, region_code: str) -> bool:
    return is_fortnite_card(category_id) and (region_code or '').upper() in EXTRA_REGIONS
def ggsel_subcategory(region_code: str) -> Optional[int]:
    return GGSEL_SUBCATEGORY.get((region_code or '').upper())
def region_category_of(item: Dict[str, Any]) -> Dict[str, Any]:
    if is_fortnite_card(item.get('category_id')) and item.get('ggsel_category_id'):
        return {'ggsel_category_id': item['ggsel_category_id']}
    else:
        return {}
def parse_face(offer: Dict[str, Any]) -> Optional[Tuple[float, str]]:
    m = _CARD_ID.match(str(offer.get('card_id') or '').strip().lower())
    if m:
        return (float(m.group(1)), m.group(2).upper())
    else:
        m2 = _NAME.match(str(offer.get('name') or ''))
        if m2:
            return (float(m2.group(1).replace(',', '.')), m2.group(2).upper())
        else:
            return None
def face_usd(face: float, currency: str) -> Optional[float]:
    rate = FACE_USD_RATE.get(currency)
    return face * rate if rate else None
def offer_problem(offer: Dict[str, Any]) -> Optional[str]:
    parsed = parse_face(offer)
    if not parsed:
        return 'face value not recognised'
    else:
        face, cur = parsed
        ref = face_usd(face, cur)
        if ref is None:
            return f'currency {cur} unknown'
        else:
            try:
                price = float(offer.get('price_usd') or offer.get('price') or 0.0)
            except (TypeError, ValueError):
                return 'price is not a number'
            if price <= 0:
                return 'no price'
            else:
                ratio = price / ref
                if not PRICE_RATIO_MIN <= ratio <= PRICE_RATIO_MAX:
                    return f'Nova price {price:g} USD for {face:g} {cur} is x{ratio:.2f} of its face value (allowed {PRICE_RATIO_MIN}-{PRICE_RATIO_MAX})'
                else:
                    if ref < MIN_FACE_USD:
                        return f'card is worth {ref:.0f} USD, under the {MIN_FACE_USD:.0f} USD minimum'
@lru_cache(maxsize=512)
def vbucks_equivalent(face: float, currency: str) -> int:
    packs = _PACKS_LOCAL.get(currency)
    if packs is None:
        rate = FACE_USD_RATE.get(currency)
        if not rate:
            return 0
        else:
            packs = tuple((round(p / rate, 2) for p in _PACKS_USD))
    cents = [round(p * 100) for p in packs]
    budget = int(face * 100 + 1e-06)
    best = 0
    for n3 in range(budget // cents[3] + 1):
        rest3 = budget - n3 * cents[3]
        for n2 in range(rest3 // cents[2] + 1):
            rest2 = rest3 - n2 * cents[2]
            for n1 in range(rest2 // cents[1] + 1):
                rest1 = rest2 - n1 * cents[1]
                vb = n3 * _PACK_VBUCKS[3] + n2 * _PACK_VBUCKS[2] + n1 * _PACK_VBUCKS[1] + rest1 // cents[0] * _PACK_VBUCKS[0]
                best = max(best, vb)
    return best
def variant_title(offer: Dict[str, Any]) -> str:
    parsed = parse_face(offer)
    if not parsed:
        return str(offer.get('name') or '')
    else:
        face, cur = parsed
        vb = vbucks_equivalent(face, cur)
        face_s = f'{int(face)}' if float(face).is_integer() else f'{face:g}'
        if vb:
            return f'{face_s} {cur} (≈{vb} V-Bucks)'
        else:
            return f'{face_s} {cur}'
def sellable_offers(category_id: Any, offers: List[Dict[str, Any]]) -> Tuple[List[Dict[str, Any]], List[Tuple[str, str]]]:
    if not is_fortnite_card(category_id):
        return (list(offers), [])
    else:
        kept = []
        rejected = []
        for off in offers:
            why = offer_problem(off)
            if why:
                rejected.append((str(off.get('card_id') or off.get('name') or '?'), why))
            else:
                kept.append({**off, 'name': variant_title(off), 'nova_name': off.get('name')})
        if rejected:
            logger.info('Fortnite %s: %d offers not sold, first: %s', category_id, len(rejected), rejected[:3])
        return (kept, rejected)
DEFAULT_GGSEL_CATEGORY = 100308105
def offers_for_options(category_id: Any, answer: Dict[str, Any]) -> List[Dict[str, Any]]:
    if answer.get('disabled'):
        return []
    else:
        return sellable_offers(category_id, answer.get('offers', answer.get('cards', [])))[0]
def plan_card(category_id: Any, offers: Optional[List[Dict[str, Any]]], region_code: str, marketplace: str) -> Tuple[List[Dict[str, Any]], List[Tuple[str, str]], int]:
    offers = offers or []
    if not is_fortnite_card(category_id):
        return (offers, [], DEFAULT_GGSEL_CATEGORY)
    else:
        kept, rejected = sellable_offers(category_id, offers)
        sub = ggsel_subcategory(region_code)
        if marketplace == 'ggsel' and sub is None:
            return ([], rejected, DEFAULT_GGSEL_CATEGORY)
        else:
            return (kept, rejected, sub or DEFAULT_GGSEL_CATEGORY)
async def titled_answer(nova: Any, category_id: str) -> Dict[str, Any]:
    answer = await nova.get_giftcard_offers(category_id)
    if not is_fortnite_card(category_id) or not isinstance(answer, dict):
        return answer
    else:
        return {**answer, 'offers': offers_for_options(category_id, answer)}
async def titled_offers(nova: Any, category_id: str) -> List[Dict[str, Any]]:
    answer = await titled_answer(nova, category_id)
    return list(answer.get('offers', answer.get('cards', [])))