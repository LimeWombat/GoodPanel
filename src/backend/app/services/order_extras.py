# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/order_extras.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import html
import re
from typing import Any, Iterable, List, Optional, Tuple
from app.core.i18n import tr
_EXPRESS_NAME = ('экспресс', 'express')
_TIP_NAME = ('чаев', 'tip')
_EXPRESS_VALUE_RE = re.compile('^включить\\s*\\(\\s*\\+\\s*\\d+')
_TIP_VALUE_RE = re.compile('^\\+\\s*(\\d+(?:[.,]\\d+)?)\\s*(?:₽|rub|руб\\.?)?$', re.IGNORECASE)
_NUMBER_RE = re.compile('\\d+(?:[.,]\\d+)?')
def _pairs(options: Iterable[Any]) -> Iterable[Tuple[str, str]]:
    for opt in options or []:
        if isinstance(opt, dict):
            name = str(opt.get('name') or opt.get('title') or opt.get('title_ru') or '')
            value = str(opt.get('user_data') or opt.get('value') or opt.get('variant') or opt.get('variant_title') or '')
            yield (name.strip().lower(), value.strip().lower())
        else:
            if isinstance(opt, str):
                yield ('', opt.strip().lower())
def extract_paid_extras(options: Iterable[Any]) -> Tuple[bool, float]:
    express, tip = (False, 0.0)
    for name, value in _pairs(options):
        if not value and (not name):
                continue
        if any((w in name for w in _EXPRESS_NAME)) or _EXPRESS_VALUE_RE.match(value):
            express = True
            continue
        else:
            tip_match = _TIP_VALUE_RE.match(value)
            if any((w in name for w in _TIP_NAME)):
                m = _NUMBER_RE.search(value)
                if m:
                    tip += float(m.group(0).replace(',', '.'))
            else:
                if tip_match:
                    tip += float(tip_match.group(1).replace(',', '.'))
    return (express, tip)
def choice_values(subcategory: Optional[str]) -> List[str]:
    out = []
    for part in (subcategory or '').split(' | '):
        value = part.strip()
        low = value.lower()
        if not value or _EXPRESS_VALUE_RE.match(low) or _TIP_VALUE_RE.match(low):
            continue
        else:
            out.append(value)
    return out
def _rub(amount: float) -> str:
    return f'{amount:,.0f}'.replace(',', ' ') + ' ₽'
def order_detail_lines(order: Any, quantity: Optional[int]=None) -> List[str]:
    market = str(getattr(order, 'marketplace', '') or '').lower()
    lines = []
    if market == 'ggsel':
        lines.append(tr('⚡ <b>Экспресс-доставка:</b> ') + (tr('✅ оплачена') if getattr(order, 'express_paid', False) else tr('нет')))
        tip = float(getattr(order, 'tip_rub', 0.0) or 0.0)
        lines.append(tr('💝 <b>Чаевые:</b> ') + (f'+{_rub(tip)}' if tip > 0 else tr('нет')))
        choices = choice_values(getattr(order, 'subcategory', None))
        if choices:
            lines.append(tr('🎛 <b>Выбрано:</b> ') + html.escape(' · '.join(choices)[:300]))
    else:
        if market == 'funpay':
            sub = (getattr(order, 'subcategory', None) or '').strip()
            if sub:
                lines.append(tr('📂 <b>Раздел:</b> ') + html.escape(sub[:200]))
            if quantity and quantity > 1:
                    lines.append(tr('🔢 <b>Количество:</b> {quantity}', quantity=quantity))
            ext = str(getattr(order, 'external_order_id', '') or '').lstrip('#')
            if ext and (not ext.startswith(('fp-', 'gg-'))):
                    lines.append(tr('🔗 <a href=\"https://funpay.com/orders/{value}/\">Открыть заказ на FunPay</a>', value=html.escape(ext, quote=True)))
    profit = getattr(order, 'profit_rub', None)
    if profit is not None:
        net = float(getattr(order, 'net_rub', 0.0) or 0.0)
        cost = float(getattr(order, 'cost_rub', 0.0) or 0.0)
        fee = float(getattr(order, 'fee_share', 0.0) or 0.0)
        tip = float(getattr(order, 'tip_rub', 0.0) or 0.0)
        sign = '✅' if profit >= 0 else '❗'
        lines.append(tr('🧮 <b>Комиссия площадки:</b> {fee:.1%} → вам {_rub}, закупка {_rub2}', fee=fee, _rub=_rub(net), _rub2=_rub(cost)))
        tail = tr(' (+ чаевые {_rub})', _rub=_rub(tip)) if tip > 0 else ''
        lines.append(tr('{sign} <b>Чистыми:</b> {value}{_rub}{tail}', sign=sign, value='+' if profit >= 0 else '−', _rub=_rub(abs(profit)), tail=tail))
    return lines
async def estimate_profit_lines(db: Any, order: Any) -> List[str]:
    from sqlalchemy import select
    from app.models.cloned_lot import ClonedLot
    from app.services.marketplace_fee import order_fee_share
    lot_id = str(getattr(order, 'external_product_id', '') or '').strip()
    paid = float(getattr(order, 'total_price', 0.0) or 0.0)
    if str(getattr(order, 'marketplace', '')).lower() != 'ggsel' or not lot_id or paid <= 0:
        return []
    else:
        cl = (await db.execute(select(ClonedLot).where(ClonedLot.target_lot_id == lot_id).order_by(ClonedLot.id.desc()))).scalars().first()
        cost = float(getattr(cl, 'wholesale_cost_rub', 0.0) or 0.0) if cl else 0.0
        if cost <= 0:
            return []
        else:
            fee = await order_fee_share(db, order)
            net = paid * (1.0 - fee)
            profit = net - cost
            sign = '✅' if profit >= 0 else '❗'
            return [tr('🧮 <b>После комиссии {fee:.1%}:</b> {_rub}', fee=fee, _rub=_rub(net)), tr('{sign} <b>Ожидаемо чистыми:</b> ≈ {value}{_rub} <i>(закупка ≈ {_rub2}, точно — после закупки)</i>', sign=sign, value='+' if profit >= 0 else '−', _rub=_rub(abs(profit)), _rub2=_rub(cost))]