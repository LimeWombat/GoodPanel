# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/card_pick.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import logging
import re
from itertools import combinations_with_replacement
from typing import Any, Dict, List, Optional, Tuple
logger = logging.getLogger(__name__)
MAX_CARDS = 3
EXTRA_CARD_USD = 1.0
REFILL = 'card_refill'
_FACE = re.compile('^\\s*(\\d+(?:\\.\\d+)?)\\s*[_ ]?\\s*([a-zA-Z]{3})\\s*$')
def face_of(offer: Dict[str, Any]) -> Optional[Tuple[float, str]]:
    for raw in [offer.get('card_id'), offer.get('name')]:
        m = _FACE.match(str(raw or ''))
        if m:
            return (float(m.group(1)), m.group(2).upper())
def _num(v: Any) -> float:
    try:
        return float(v or 0)
    except (TypeError, ValueError):
        return 0.0
def declared(params: Dict[str, Any]) -> List[str]:
    # ***<module>.declared: Failure: Different control flow
    raw = params.get('card_ids')
    if isinstance(raw, list) and raw:
        return [str(c.get('card_id') if isinstance(c, dict) else c) for c in raw]
    else:
        if params.get('card_id'):
            return [str(params['card_id'])]
def _on_sale(offers: List[Any]) -> Dict[str, Dict[str, Any]]:
    out = {}
    for o in offers:
        if isinstance(o, dict) and _num(o.get('price_usd') or o.get('price')) > 0 and (_num(o.get('stock', 1)) > 0):
                    out[str(o.get('card_id') or o.get('id'))] = o
    return out
def _enough(ids: List[str], sale: Dict[str, Dict[str, Any]], qty: int) -> bool:
    return all((c in sale and _num(sale[c].get('stock', 1)) >= ids.count(c) * qty for c in ids))
def pick(offers: List[Any], total: Dict[str, Any], qty: int=1, max_cards: int=MAX_CARDS) -> Optional[List[str]]:
    try:
        value, cur = (float(total['value']), str(total['currency']).upper())
    except (KeyError, TypeError, ValueError):
        return None
    sale = _on_sale(offers)
    faces = {cid: f[0] for cid, o in sale.items() if (f := face_of(o)) and f[1] == cur and (f[0] > 0)}
    best = None
    for n in range(1, max_cards + 1):
        for combo in combinations_with_replacement(sorted(faces, key=lambda c: -faces[c]), n):
            ids = list(combo)
            if abs(sum((faces[c] for c in ids)) - value) > 1e-06 or not _enough(ids, sale, qty):
                continue
            else:
                usd = sum((_num(sale[c].get('price_usd') or sale[c].get('price')) for c in ids))
                key = (round(usd + EXTRA_CARD_USD * (n - 1), 6), n, ids)
                if best is None or key[:2] < best[:2]:
                    best = key
    return best[2] if best else None
def _faces(ids: List[str], offers: List[Any]) -> Optional[Tuple[float, str]]:
    by_id = {str(o.get('card_id') or o.get('id')): o for o in offers if isinstance(o, dict)}
    faces = [face_of(by_id.get(c) or {'card_id': c}) or face_of({'card_id': c}) for c in ids]
    got = [f for f in faces if f is not None]
    if not ids or len(got) != len(ids) or len({f[1] for f in got}) != 1:
        return None
    else:
        return (sum((f[0] for f in got)), got[0][1])
def mismatch(params: Dict[str, Any], offers: List[Any]) -> bool:
    total = params.get('card_total')
    if not isinstance(total, dict):
        return False
    else:
        sums = _faces(declared(params), offers)
        if sums is None:
            return False
        else:
            try:
                return abs(sums[0] - float(total['value'])) > 1e-06 or sums[1] != str(total['currency']).upper()
            except (KeyError, TypeError, ValueError):
                return True
def _qty(params: Dict[str, Any]) -> int:
    return max(1, int(_num(params.get('quantity')) or 1))
def resolve(params: Dict[str, Any], offers: List[Any]) -> Optional[List[str]]:
    if mismatch(params, offers):
        return
    else:
        qty = _qty(params)
        own = declared(params)
        if own and _enough(own, _on_sale(offers), qty):
            return own
        else:
            total = params.get('card_total')
            return pick(offers, total, qty) if isinstance(total, dict) else None
def as_params(params: Dict[str, Any], ids: List[str], offers: List[Any]) -> Dict[str, Any]:
    from app.services import card_set
    out = {k: v for k, v in params.items() if k not in ['card_total', 'card_id', 'card_ids', REFILL]}
    names = {c['card_id']: c['label'] for c in card_set.cards_of(params)} if params.get('card_ids') else {}
    names.update({str(o.get('card_id') or o.get('id')): str(o.get('name') or '') for o in offers if isinstance(o, dict)})
    return {**out, 'card_ids': [{'card_id': c, 'label': names.get(c) or c} for c in ids]}
async def settle(nova: Any, params: Dict[str, Any], ledger: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    from app.services import card_set
    if not params.get('card_total'):
        return params
    else:
        if card_set.is_open(ledger):
            assert ledger is not None
            return await _settle_open(nova, params, ledger)
        else:
            ids = declared(params)
            offers = await _offers(nova, params)
            if offers is not None:
                if mismatch(params, offers):
                    logger.error(f"[CardSet] declared set {ids} does not give card_total {params.get('card_total')}")
                    return params
                else:
                    ids = resolve(params, offers) or ids
            if not ids:
                return {k: v for k, v in params.items() if k != 'card_total'}
            else:
                return as_params(params, ids, offers or [])
async def _offers(nova: Any, params: Dict[str, Any]) -> Optional[List[Any]]:
    # ***<module>._offers: Failure: Different control flow
    cid = str(params.get('category_id') or params.get('nova_item_id') or '').replace('gc-', '')
    res = await nova.get_giftcard_offers(cid, force_refresh=True)
    if isinstance(res, dict) and res.get('ok') is False:
        return None
    else:
        return list(res.get('offers') or res.get('cards') or [])
async def _settle_open(nova: Any, params: Dict[str, Any], ledger: Dict[str, Any]) -> Dict[str, Any]:
    from app.services import card_set
    cards = ledger['cards']
    ids = [c['card_id'] for c in cards]
    named = [{'card_id': c['card_id'], 'name': c['label']} for c in cards]
    done = [c['card_id'] for c in cards if c['state'] == card_set.DONE]
    rest = [c['card_id'] for c in cards if c['state'] != card_set.DONE]
    todo_only = all((c['state'] == card_set.DONE or card_set.replaceable(c) for c in cards))
    if rest and todo_only and (len(done) < MAX_CARDS):
        offers = await _offers(nova, params)
        if offers is not None and (not _enough(rest, _on_sale(offers), _qty(params))):
            new = _refill(params.get('card_total'), done, offers, _qty(params))
            if new:
                logger.info(f'[CardSet] cards left {rest} are short, {done} paid: buying {new} instead')
                return {**as_params(params, done + new, offers + named), REFILL: True}
    return as_params(params, ids, named)
def _refill(total: Any, done: List[str], offers: List[Any], qty: int) -> Optional[List[str]]:
    # irreducible cflow, using cdg fallback
    # ***<module>._refill: Failure: Compilation Error
    if not isinstance(total, dict):
        return
    else:
        paid = _faces(done, offers) if done else (0.0, str(total.get('currency') or '').upper())
    if paid is None or paid[1] != str(total['currency']).upper():
        return
            missing = float(total['value']) - paid[0]
                if missing <= 1e-06:
                    return
                else:
                    return pick(offers, {'value': missing, 'currency': total['currency']}, qty, MAX_CARDS - len(done))
                except (KeyError, TypeError, ValueError):
                        return None
                        pass
def set_gone(params: Dict[str, Any], res: Dict[str, Any]) -> str:
    from app.core.i18n import tr
    from app.services import card_set
    offers = res.get('offers') or res.get('cards') or []
    total = params.get('card_total')
    if isinstance(total, dict):
        if resolve(params, offers):
            return ''
        else:
            return tr('у Nova нет набора карт на {value} {currency} (не больше {n} карт)', value=total.get('value'), currency=str(total.get('currency') or '').upper(), n=MAX_CARDS)
    else:
        return card_set.unsold(offers, card_set.ids_of(params))