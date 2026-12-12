# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/steam_topup_amount.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import re
from typing import Iterable, Optional, Tuple
from app.core.i18n import tr
_CURRENCY_TOKENS = {'RUB': '(?:\\bRUB\\b|₽|\\bруб)', 'KZT': '(?:\\bKZT\\b|₸|\\bтенге\\b|\\bтг\\b)', 'UAH': '(?:\\bUAH\\b|₴|\\bгрив|\\bгрн\\b)', 'USD': '(?:\\bUSD\\b|\\$|\\bдоллар)'}
_NUMBER = '(\\d[\\d\\s]*(?:[.,]\\d+)?)'
def _to_float(raw: str) -> Optional[float]:
    try:
        return float(raw.replace(' ', '').replace(' ', '').replace(',', '.'))
    except ValueError:
        return None
def detect_topup_currency(text: str) -> Optional[str]:
    found = {cur for cur, pat in _CURRENCY_TOKENS.items() if re.search(pat, text or '', re.IGNORECASE)}
    return found.pop() if len(found) == 1 else None
def _amount_from_text(text: str, currency: str, qty: float) -> Optional[float]:
    token = _CURRENCY_TOKENS[currency]
    per_unit = re.search(f'(?:цена\\s+)?за\\s+{_NUMBER}\\s*{token}', text, re.IGNORECASE)
    if per_unit:
        unit = _to_float(per_unit.group(1))
        return unit * qty if unit else None
    else:
        for m in re.finditer(f'{_NUMBER}\\s*{token}', text, re.IGNORECASE):
            if re.search('\\bот\\s*$', text[:m.start()], re.IGNORECASE):
                continue
            else:
                value = _to_float(m.group(1))
                if value:
                    return value * qty
        return
def resolve_steam_topup_amount(texts: Iterable[Optional[str]], cnt_goods: float=1.0, unit_goods: str='') -> Tuple[Optional[float], Optional[str], Optional[str]]:
    sources = [t for t in texts if t and t.strip()]
    currencies = {c for c in (detect_topup_currency(t) for t in sources) if c}
    unit_currency = detect_topup_currency(unit_goods) if unit_goods else None
    if unit_currency:
        currencies.add(unit_currency)
    if len(currencies) != 1:
        why = tr('не указана') if not currencies else tr('указано несколько ({items})', items=', '.join(sorted(currencies)))
        return (None, None, tr('Валюта пополнения Steam {why} — сумму определить нельзя', why=why))
    else:
        currency = currencies.pop()
        qty = float(cnt_goods or 0)
        if qty <= 0:
            return (None, None, tr('Некорректное количество в заказе ({cnt_goods})', cnt_goods=cnt_goods))
        else:
            candidates = {a for a in (_amount_from_text(t, currency, qty) for t in sources) if a}
            if unit_currency:
                unit_size = _to_float(m.group(1)) if (m := re.search(_NUMBER, unit_goods)) else 1.0
                if unit_size:
                    candidates.add(unit_size * qty)
            if not candidates:
                if any((re.search('\\[[A-Z]{3}\\b|цена за|по логину', t, re.IGNORECASE) for t in sources)):
                    candidates.add(1.0 * qty)
                else:
                    return (None, None, tr('В названии лота нет номинала пополнения Steam — сумму определить нельзя'))
            if len(candidates) > 1:
                vals = ', '.join((f'{v:g}' for v in sorted(candidates)))
                return (None, None, tr('Источники расходятся в сумме пополнения Steam ({vals} {currency})', vals=vals, currency=currency))
            else:
                amount = round(candidates.pop(), 2)
                return (amount, currency, None)