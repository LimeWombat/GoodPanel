# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/card_set.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from typing import Any, Dict, List, Optional
from app.core.i18n import tr
from app.models.order import OrderStatus
STATE = 'card_set'
TODO, SENDING, DONE, PENDING, UNCERTAIN = ('todo', 'sending', 'done', 'pending', 'uncertain')
def cards_of(src: Any) -> List[Dict[str, str]]:
    raw = src.get('card_ids') if isinstance(src, dict) else src
    if not isinstance(raw, list) or not raw:
        raise ValueError(tr('card_ids должен быть непустым списком'))
    else:
        cards = []
        for item in raw:
            card_id = str(item.get('card_id') if isinstance(item, dict) else item or '').strip()
            if card_id in ['', 'None', 'null']:
                raise ValueError(tr('в наборе есть карта без card_id'))
            else:
                label = str(item.get('label') or '').strip() if isinstance(item, dict) else ''
                cards.append({'card_id': card_id, 'label': label})
        return cards
def ids_of(params: Dict[str, Any]) -> List[str]:
    try:
        return [c['card_id'] for c in cards_of(params)] if params.get('card_ids') else []
    except ValueError:
        return []
def unsold(offers: List[Any], ids: List[str]) -> str:
    for card_id in ids:
        offer = next((o for o in offers if isinstance(o, dict) and str(o.get('card_id') or o.get('id')) == card_id), None)
        if not offer or float(offer.get('price_usd') or offer.get('price') or 0) <= 0 or float(offer.get('stock', 1) or 0) <= 0:
            return tr('карты {card_id} из набора нет у Nova (нет в каталоге, цены или остатка)', card_id=card_id)
    return ''
def guard_choice(variant: Dict[str, Any], fallback: Any) -> Dict[str, Any]:
    total = {'card_total': variant['card_total']} if variant.get('card_total') else {}
    return {'card_ids': variant['card_ids'], **total} if variant.get('card_ids') else {'card_id': variant.get('card_id') or fallback, **total}
def quote_params(meta: Dict[str, Any], keys: Any) -> Dict[str, Any]:
    if meta.get('item_type') != 'giftcard' or (not meta.get('card_ids') and (not meta.get('card_total'))):
        return {k: meta.get(k) for k in keys}
    else:
        skip = 'card_id' if meta.get('card_ids') and (not meta.get('card_id')) else None
        extra = {k: meta[k] for k in ['card_ids', 'card_total'] if meta.get(k)}
        return {**{k: meta.get(k) for k in keys if k != skip}, **extra}
def category_of(variant: Optional[Dict[str, Any]], fallback: Any) -> Any:
    return (variant or {}).get('category_id') or fallback
def payload_params(cid: str, variant: Optional[Dict[str, Any]], qty: int, order: Any) -> Optional[Dict[str, Any]]:
    if not variant or 'card_ids' not in variant:
        return None
    else:
        try:
            cards = cards_of(variant)
        except ValueError as e:
            err = tr('Набор карт в варианте лота задан неверно ({reason}) для заказа #{external_order_id}. Автовыдача заблокирована. Требуется ручная выдача.', reason=e, external_order_id=getattr(order, 'external_order_id', ''))
            if order is not None:
                order.requires_manual = True
                order.status = OrderStatus.REQUIRES_MANUAL.value
                order.error_message = err
            raise ValueError(err) from e
        cid = category_of(variant, cid)
        total = {'card_total': variant['card_total']} if variant.get('card_total') else {}
        if len(cards) == 1 and (not total):
            return {'category_id': cid, 'card_id': cards[0]['card_id'], 'quantity': qty, **total}
        else:
            return {'category_id': cid, 'card_ids': cards, 'quantity': qty, **total}
def is_open(ledger: Optional[Dict[str, Any]]) -> bool:
    return bool(ledger and ledger.get('state') == STATE and isinstance(ledger.get('cards'), list))
def not_a_set(ledger: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    return None if is_open(ledger) else ledger
def new_ledger(item_type: str, params: Dict[str, Any], cards: List[Dict[str, str]]) -> Dict[str, Any]:
    total = len(cards)
    return {'state': STATE, 'partial': True, 'category_type': 'giftcards', 'item_type': item_type, 'params': params, 'cards': [{'idx': i, 'card_id': c['card_id'], 'label': c['label'] or tr('Карта {i}/{n}', i=i + 1, n=total), 'state': TODO, 'sent': False, 'codes': [], 'supplier_order_id': None, 'cost_rub': 0.0} for i, c in enumerate(cards)], 'delivered': [], 'supplier_order_id': None}
def refresh(ledger: Dict[str, Any]) -> None:
    done = [c for c in ledger['cards'] if c['state'] == DONE]
    ledger['delivered'] = [[c['label'], code] for c in done for code in c['codes']]
    ledger['supplier_order_id'] = ','.join((str(c['supplier_order_id']) for c in done if c.get('supplier_order_id'))) or None
def refused(res: Any) -> bool:
    code = res.get('status_code') if isinstance(res, dict) else None
    return isinstance(code, int) and 400 <= code < 500 and (code != 408)
def replaceable(card: Dict[str, Any]) -> bool:
    return card['state'] == TODO and (card.get('sent') is False or bool(card.get('refused')))
def remaining(ledger: Dict[str, Any]) -> List[Dict[str, Any]]:
    return [c for c in ledger['cards'] if c['state'] != DONE]
def paid_rub(ledger: Dict[str, Any]) -> float:
    return round(sum((float(c.get('cost_rub') or 0.0) for c in ledger['cards'] if c['state'] == DONE)), 2)
def payload_text(ledger: Dict[str, Any]) -> str:
    lines = [tr('Набор из {n} карт: введите каждый код отдельно', n=len(ledger['cards']))]
    lines += [f'• {label}: {code}' for label, code in ledger['delivered']]
    return '\n'.join(lines)
def summary_for_owner(ledger: Dict[str, Any]) -> str:
    done = [f'• {label}: {code}' for label, code in ledger.get('delivered') or []]
    missing = [c['label'] for c in remaining(ledger)]
    text = tr('Куплено {k} из {n} карт набора.', k=len(ledger['cards']) - len(missing), n=len(ledger['cards']))
    if done:
        text += tr('\nКоды купленных карт:\n{codes}', codes='\n'.join(done))
    if missing:
        text += tr('\nНе куплено: {missing}', missing=', '.join(missing))
    return text