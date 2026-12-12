# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/funpay_listing/orders.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import re
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Sequence, Tuple
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.i18n import tr
from app.models.cloned_lot import ClonedLot
from app.services.funpay_listing.builder import _norm_label
from app.services.funpay_listing.spec import FUNPAY_META_TYPE, INPUT_NONE, INPUT_PLAYER_ID, INPUT_STEAM_FRIEND_LINK, INPUT_STEAM_LOGIN, INPUT_TG_USERNAME, read_funpay_meta
class OrderNeedsManual(Exception):
    pass
@dataclass
class BuyerInputMissing:
    what: str
INPUT_NAMES = {INPUT_STEAM_FRIEND_LINK: 'ссылка для добавления в друзья Steam', INPUT_STEAM_LOGIN: 'логин Steam', INPUT_TG_USERNAME: '@username Telegram', INPUT_PLAYER_ID: 'игровой ID'}
async def find_funpay_lot(db: AsyncSession, account_id: Optional[int], details: Dict[str, Any]) -> Tuple[Optional[ClonedLot], Optional[Dict[str, Any]]]:
    stmt = select(ClonedLot).where(ClonedLot.custom_options.like(f'%{FUNPAY_META_TYPE}%'), ClonedLot.status != 'deleted')
    if account_id is not None:
        stmt = stmt.where(ClonedLot.target_account_id == account_id)
    lots = list((await db.execute(stmt)).scalars().all())
    matches = match_lots(lots, details)
    if len(matches) > 1:
        raise OrderNeedsManual(tr('заказ подходит к {count} нашим лотам FunPay: {value}', count=len(matches), value=[m[0].id for m in matches]))
    else:
        return matches[0] if matches else (None, None)
def match_lots(lots: Sequence[Any], details: Dict[str, Any]) -> List[Tuple[Any, Dict[str, Any]]]:
    node = str(details.get('node_id') or '')
    summary = (details.get('summary') or '').strip()
    param_values = {_norm_label(v) for v in (details.get('params') or {}).values()}
    out = []
    for lot in lots:
        meta = read_funpay_meta(getattr(lot, 'custom_options', None))
        if not meta:
            continue
        else:
            if node and str(meta.get('node_id')) != node:
                    continue
            lot_title = (getattr(lot, 'source_lot_title', '') or '').strip()
            labels = meta.get('match_labels') or []
            if summary:
                if lot_title != summary:
                    continue
            else:
                if not labels or not all((lbl in param_values for lbl in labels)):
                    continue
            out.append((lot, meta))
    return out
_STEAM_LINK = re.compile('https?://(?:s\\.team/p/[\\w-]+(?:/[\\w-]+)?|steamcommunity\\.com/(?:user|p)/[\\w/-]+)', re.I)
_TG_EXPLICIT = re.compile('(?:@|t\\.me/|telegram\\.me/)([A-Za-z][A-Za-z0-9_]{3,31})\\b')
_TG_BARE = re.compile('^@?([A-Za-z][A-Za-z0-9_]{3,31})$')
_STEAM_LOGIN = re.compile('^[A-Za-z0-9_]{3,64}$')
def extract_input(kind: str, messages: Sequence[str]) -> Optional[Any]:
    for text in reversed([m.strip() for m in messages if m and m.strip()]):
        if kind == INPUT_STEAM_FRIEND_LINK:
            m = _STEAM_LINK.search(text)
            if not m:
                continue
            else:
                return m.group(0)
        else:
            if kind == INPUT_TG_USERNAME:
                m = _TG_EXPLICIT.search(text) or _TG_BARE.match(text)
                if not m:
                    continue
                else:
                    return m.group(1)
            else:
                if kind == INPUT_STEAM_LOGIN:
                    cand = re.sub('^(логин|login)\\s*[:\\-]?\\s*', '', text, flags=re.I).strip()
                    if _STEAM_LOGIN.match(cand):
                        return cand
                else:
                    if kind == INPUT_PLAYER_ID:
                        from app.services.topup_buyer_fields import TopupBuyerFields
                        parsed = TopupBuyerFields.parse_buyer_id_from_message(text)
                        if parsed:
                            return parsed
def order_quantity(details: Dict[str, Any], unit_price: Optional[float]=None) -> float:
    q = details.get('quantity')
    if q:
        return float(q)
    else:
        if unit_price and details.get('price'):
            return round(float(details['price']) / float(unit_price), 2)
        else:
            return 1.0
def build_payload(meta: Dict[str, Any], details: Dict[str, Any]) -> Tuple[Optional[str], Dict[str, Any], Optional[BuyerInputMissing]]:
    kind = meta.get('input') or INPUT_NONE
    value = None
    if kind != INPUT_NONE:
        value = extract_input(kind, details.get('messages') or [])
        if not value:
            return (None, {}, BuyerInputMissing(INPUT_NAMES.get(kind, kind)))
    item = meta.get('item_type')
    if item == 'steam_topup':
        unit = float(meta.get('unit_price') or 0)
        amount = order_quantity(details, unit)
        if amount != int(amount):
            raise OrderNeedsManual(tr('сумма пополнения не целая: {amount}', amount=amount))
        else:
            lo, hi = (meta.get('min_amount'), meta.get('max_amount'))
            if lo and amount < lo or (hi and amount > hi):
                raise OrderNeedsManual(tr('сумма {amount:g} {value} вне лимитов {lo}–{hi}', amount=amount, value=meta.get('currency'), lo=lo, hi=hi))
            else:
                return ('steam_topup', {'steam_login': value, 'amount': int(amount), 'currency': meta['currency']}, None)
    else:
        qty = order_quantity(details)
        if item == 'telegram_stars':
            if qty != int(qty):
                raise OrderNeedsManual(tr('количество не целое: {qty}', qty=qty))
            else:
                return ('telegram_stars', {'username': value, 'stars': int(meta['stars']) * int(qty)}, None)
        else:
            if qty != 1:
                raise OrderNeedsManual(tr('куплено {qty:g} шт., автовыдача рассчитана на 1 шт.', qty=qty))
            else:
                if item == 'telegram_premium':
                    return ('telegram_premium', {'username': value, 'months': int(meta['months'])}, None)
                else:
                    if item == 'key':
                        items = [{'key_id': meta['key_id'], 'name': details.get('summary') or 'Ключ Steam'}]
                        return ('key', {'game_id': meta['game_id'], 'key_id': meta['key_id'], 'key_items': items}, None)
                    else:
                        if item == 'giftcard':
                            cards = {k: meta[k] for k in ['card_id', 'card_ids', 'card_total'] if meta.get(k)}
                            if not cards.get('card_id') and (not cards.get('card_ids')):
                                raise OrderNeedsManual(tr('в лоте нет card_id/card_ids'))
                            else:
                                return ('giftcard', {'category_id': meta['category_id'], **cards, **{'quantity': 1}}, None)
                        else:
                            if item == 'steam_gift':
                                return ('steam_gift', {'invite_url': value, 'app_id': int(meta['app_id']), 'sub_id': int(meta['sub_id']), 'region': meta['region']}, None)
                            else:
                                if item == 'mobile':
                                    pid, zone = value
                                    needs_zone = any((re.search('server|zone|сервер|зон', t, re.I) for t in meta.get('input_titles') or []))
                                    if needs_zone and (not zone):
                                        return (None, {}, BuyerInputMissing('игровой ID и сервер'))
                                    else:
                                        raw = {'player_id': pid}
                                        if zone:
                                            raw['zone_id'] = zone
                                        from app.services.topup_buyer_fields import TopupBuyerFields
                                        fields = TopupBuyerFields.normalize_topup_fields(str(meta['category_id']), raw)
                                        extras = meta.get('extra_fields') or []
                                        if extras:
                                            from app.services.funpay_listing import buyer_fields
                                            values, missing = buyer_fields.parse_extras(extras, details.get('messages') or [])
                                            if missing:
                                                names = ', '.join((buyer_fields.label_ru(f).lower() for f in missing))
                                                return (None, {}, BuyerInputMissing(f'игровой ID и {names}'))
                                            else:
                                                fields.update(values)
                                        return ('mobile', {'category_id': meta['category_id'], 'offer_id': meta['offer_id'], 'fields': fields}, None)
                                else:
                                    raise OrderNeedsManual(tr('неизвестный тип товара в лоте: {item}', item=item))