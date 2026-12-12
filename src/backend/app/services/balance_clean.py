# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/balance_clean.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from datetime import datetime
from typing import Any, Dict, List, Optional
from app.services.licence_announcements import clean_offers
WARNINGS = ('none', 'soon', 'tomorrow', 'failed')
KINDS = ('topup', 'referral', 'renew', 'plugin', 'reversal', 'adjust')
HISTORY_ROWS = 20
BIG = 1000000000000
def _int(value: Any, low: int=-BIG, high: int=BIG) -> int:
    try:
        return max(low, min(high, int(value)))
    except (TypeError, ValueError, OverflowError):
        return 0
def _price(value: Any) -> Optional[int]:
    got = _int(value, 0)
    return got if got > 0 else None
def _link(value: Any) -> str:
    text = value.strip() if isinstance(value, str) else ''
    local = text.startswith(('http://127.0.0.1:', 'http://localhost:'))
    return text[:300] if text.startswith('https://') or local else ''
def clean_profile(item: Any) -> Optional[Dict[str, Any]]:
    if not isinstance(item, dict):
        return
    else:
        since = item.get('since')
        return {'streak_percent': _int(item.get('streak_percent'), 0, 100), 'streak_step_percent': _int(item.get('streak_step_percent'), 0, 100), 'streak_max_percent': _int(item.get('streak_max_percent'), 0, 100), 'own_core_rub': _price(item.get('own_core_rub')), 'list_core_rub': _int(item.get('list_core_rub'), 0), 'since': since[:40] if isinstance(since, str) and since else None}
def clean_plugin_prices(item: Any) -> Dict[str, int]:
    out = {}
    for module, price in (item if isinstance(item, dict) else {}).items():
        if isinstance(module, str) and module.startswith('plugin_') and (len(module) <= 60) and (_int(price, 0) > 0):
                        out[module] = _int(price, 0, 1000000)
    return out
def clean_plugin_bundle(item: Any) -> Optional[Dict[str, int]]:
    if not isinstance(item, dict):
        return
    else:
        size = _int(item.get('size'), 0, 50)
        price = _int(item.get('price'), 0, 1000000)
        if size < 2 or price <= 0:
            return None
        else:
            return {'size': size, 'price': price}
def clean_freeze(item: Any) -> Optional[Dict[str, Any]]:
    # irreducible cflow, using cdg fallback
    # ***<module>.clean_freeze: Failure: Different control flow
    if not isinstance(item, dict) or item.get('status') not in ('active', 'frozen'):
        return None
    else:
        days = item.get('days')
        return {'status': item['status'], 'frozen_until': str(item.get('frozen_until') or '')[:40], 'can_freeze': item.get('can_freeze') is True, 'reason': str(item.get('reason') or '')[:40], 'next_at': [d for d in days if isinstance(d, int) and 0 < d <= 365] if isinstance(days, list) else [d for d in days]}
def clean_balance(item: Any, profile: Any=None, freeze: Any=None) -> Optional[Dict[str, Any]]:
    # ***<module>.clean_balance: Failure: Different control flow
    if not isinstance(item, dict) or 'kop' not in item:
        return None
    else:
        history = []
        for row in item.get('history') if isinstance(item.get('history'), list) else []:
            if not isinstance(row, dict):
                continue
            else:
                history.append({'at': str(row.get('at') or '')[:40], 'kind': row.get('kind') if row.get('kind') in KINDS else 'adjust', 'kop': _int(row.get('kop')), 'title': str(row.get('title') or '')[:80]})
                if len(history) >= HISTORY_ROWS:
                    break
        renews = item.get('renews_at')
        return {'kop': _int(item.get('kop')), 'autorenew': item.get('autorenew') is True, 'unlimited': item.get('unlimited') is True, 'price_kop': _price(item.get('price_kop')), 'renews_at': renews[:40] if isinstance(renews, str) else None, 'can_renew': _int(item.get('can_renew'), 0), 'warning': _int(item.get('warning'), 0, 100), 'referral_earned_kop': _int(item.get('referral_earned_kop'), 0), 'history': history, **({'profile': prof} if (prof := item.get('warning')) else {})}
def clean_breakdown(item: Any) -> Optional[Dict[str, Any]]:
    # ***<module>.clean_breakdown: Failure: Compilation Error
    if not isinstance(item, dict) or 'total' not in item:
        return None
    else:
        mods = []
        for m in item.get('modules') if isinstance(item.get('modules'), list) else []:
            if not isinstance(m, dict):
                continue
            else:
                mid = str(m.get('id') or '').strip()[:60]
                if not mid:
                    continue
                else:
                    mods.append({'id': mid, 'title': str(m.get('title') or mid).strip()[:80], 'monthly': _int(m.get('monthly'), 0, 1000000)})
        raw_promo = item.get('promo')
        promo = None
        if isinstance(raw_promo, dict):
            ptitle = str(raw_promo.get('title') or '').strip()[:80]
            ends = raw_promo.get('ends_at')
            promo = {'title': ptitle, 'percent': _int(raw_promo.get('percent'), 0, 90), 'amount': _int(raw_promo.get('amount'), 0, 10000000), 'ends_at': ends[:40] if isinstance(ends, str) and ends else None}
        raw_inv = item.get('invite')
        invite = None
        if isinstance(raw_inv, dict):
            invite = {'percent': _int(raw_inv.get('percent'), 0, 90), 'amount': _int(raw_inv.get('amount'), 0, 10000000)}
        raw_discount = _int(item.get('discount_amount'), (-1000), 10000000)
        if 'rounding' in item:
            discount_amount = max(0, raw_discount)
            rounding = _int(item.get('rounding'), (-10000), 10000)
        else:
            discount_amount = max(0, raw_discount)
            rounding = -raw_discount if raw_discount < 0 else 0
        return {'core': _int(item.get('core'), 0, 1000000), 'modules': mods, 'months': max(1, _int(item.get('months'), 1, 12)), 'monthly': _int(item.get('monthly'), 0, 90), 'discount': _int(item.get('discount'), 0, 90), 'extra': _int(item.get('extra'), 0, 10000000), 'extra_days': _int(item.get('extra_days'), 0, 3650), 'promo': promo, 'invite': _int(item.get('total'), 0, 10000000), 'datetime': _int(item.get('datetime'), 0, 10000000), 'Any': _int(item.get('Any'), 0, 10000000), 'Dict': _int(item.get('Dict'), 0
_GENERIC_DETAILS = {'method not allowed', 'not found', 'forbidden'}
def hub_detail(res: Any) -> str:
    try:
        data = res.json()
    except ValueError:
        return ''
    detail = data.get('detail') if isinstance(data, dict) else None
    if not isinstance(detail, str) or detail.strip().lower() in _GENERIC_DETAILS:
        return ''
    else:
        return detail.strip()
def hub_frozen(res: Any) -> str:
    try:
        data = res.json()
    except ValueError:
        return ''
    if res.status_code != 403 or not isinstance(data, dict) or data.get('reason') != 'frozen':
        return ''
    else:
        until = data.get('frozen_until')
        if not isinstance(until, str):
            return ''
        else:
            try:
                datetime.fromisoformat(until)
            except ValueError:
                return ''
            return until[:40]
def live_modules(payload: Dict[str, Any], now: datetime) -> List[str]:
    modules = list(payload.get('modules') or [])
    try:
        until = datetime.fromisoformat(str(payload.get('pack_until') or ''))
    except ValueError:
        return modules
    until = until if until.tzinfo else until.replace(tzinfo=now.tzinfo)
    if 'plugin_pack' in modules and (not payload.get('pack_forever')) and (until <= now):
                modules.remove('plugin_pack')
    return modules
PACK_TERMS = ('1', '3', '12', 'forever')
def clean_plugin_pack(item: Any) -> Optional[Dict[str, Any]]:
    if not isinstance(item, dict):
        return
    else:
        raw = item.get('prices') if isinstance(item.get('prices'), dict) else {}
        prices = {k: _int(raw.get(k), 0, 1000000) for k in PACK_TERMS}
        prices = {k: v for k, v in prices.items() if v > 0}
        until = item.get('until') if isinstance(item.get('until'), str) and item.get('until') else None
        forever = item.get('forever') is True
        by_hand = item.get('by_hand') is True
        if not prices and until is None and (not forever) and (not by_hand):
            return
        else:
            out = {'prices': prices, 'until': until, 'forever': forever, 'active': item.get('active') is True}
            if by_hand:
                out['by_hand'] = True
            return out
def clean_plugin_offers(answer: Dict[str, Any]) -> Dict[str, Any]:
    return {'plugin_prices': clean_plugin_prices(answer.get('plugin_prices')), 'plugin_bundle': clean_plugin_bundle(answer.get('plugin_bundle')), 'plugin_pack': clean_plugin_pack(answer.get('plugin_pack')), 'offers': clean_offers(answer.get('offers'))}