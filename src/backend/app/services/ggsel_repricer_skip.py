# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/ggsel_repricer_skip.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from typing import Any, Dict, Optional
from app.core.config import settings
from app.core.i18n import tr
def category_id(offer: Dict[str, Any]) -> Any:
    return (offer.get('category') or {}).get('id')
def manual_lot_ids() -> set[int]:
    raw = str(getattr(settings, 'REPRICER_MANUAL_LOT_IDS', '') or '')
    return {int(x) for x in raw.replace(';', ',').split(',') if x.strip().isdigit()}
def manual_skip(lot_id: int) -> Optional[str]:
    return tr('цена задана вручную — пересчёт выключен') if lot_id in manual_lot_ids() else None
def hand_price_reasons(offer: Dict[str, Any], min_prices: Any) -> list[str]:
    from app.services.ggsel_category_min import floor_for
    floor, price = (floor_for(min_prices, offer), float(offer.get('price') or 0.0))
    if floor and price < floor:
        return [tr('цена {price:.2f} ₽ ниже минимума категории GGSel {floor:.2f} ₽', price=price, floor=floor)]
    else:
        return []