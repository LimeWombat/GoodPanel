# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/lot_supply_view.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from __future__ import annotations
from datetime import datetime, timezone
from typing import TYPE_CHECKING, Any, Dict, Optional
from app.services import supplier_modules
if TYPE_CHECKING:
    from app.models.cloned_lot import ClonedLot
    from app.models.product import Product
LOW_SUPPLY_COUNT = 5
def _attach_supply(lot: Dict[str, Any], cloned: Optional[ClonedLot], product: Optional[Product], stock_by_product: Dict[int, int]) -> None:
    price = float(lot.get('price') or 0.0)
    currency = str(lot.get('currency') or 'RUB').upper()
    cost = float(cloned.wholesale_cost_rub or 0.0) if cloned is not None else 0.0
    lot['purchase_rub'] = round(cost, 2) if cost > 0 else None
    lot['margin_pct'] = round((price - cost) / price * 100, 1) if cost > 0 and price > 0 and (currency == 'RUB') else None
    supply = {'source': None, 'state': 'unknown', 'count': None, 'checked_at': None}
    if cloned is not None and cloned.nova_item_id:
        supply['source'] = 'nova'
        snap = None
        if supplier_modules.available():
            from app.services.nova_watchdog_service import NovaWatchdogService
            snap = NovaWatchdogService.last_stock.get(cloned.id)
        if snap is not None:
            count, checked = snap
            supply['checked_at'] = datetime.fromtimestamp(checked, tz=timezone.utc).isoformat()
            if count <= 0:
                supply['state'] = 'out'
                supply['count'] = 0
            else:
                if count >= 999:
                    supply['state'] = 'in'
                else:
                    supply['state'] = 'low' if count < LOW_SUPPLY_COUNT else 'in'
                    supply['count'] = count
        else:
            if cloned.status == 'paused_out_of_stock':
                supply['state'] = 'out'
    else:
        if product is not None and _is_plugin(product):
            supply['source'] = 'plugin'
            supply['product_id'] = product.id
            supply['product_name'] = product.name
        else:
            if product is not None:
                supply['source'] = 'stock'
                supply['product_id'] = product.id
                supply['product_name'] = product.name
                stock_count = int(stock_by_product.get(product.id, 0))
                supply['count'] = stock_count
                supply['state'] = 'out' if stock_count == 0 else 'low' if stock_count < LOW_SUPPLY_COUNT else 'in'
    lot['supply'] = supply
def _is_plugin(product: Any) -> bool:
    return str(getattr(product, 'delivery_source', '') or '').startswith('plugin:')
DELIVERY_AUTO = ('supplier', 'stock', 'marketplace', 'plugin')
def _delivery_mode(native_auto: bool, cloned: Optional[ClonedLot], product: Optional[Product], stock_by_product: Dict[int, int], supplier_on: bool) -> str:
    if cloned is not None:
        return 'supplier' if supplier_on else 'supplier_off'
    else:
        if product is not None and _is_plugin(product):
            return 'plugin'
        else:
            if product is not None:
                return 'stock' if int(stock_by_product.get(product.id, 0)) > 0 else 'stock_empty'
            else:
                return 'marketplace' if native_auto else 'manual'
def _attach_delivery(lot: Dict[str, Any], cloned: Optional[ClonedLot], product: Optional[Product], stock_by_product: Dict[int, int], supplier_on: bool) -> None:
    mode = _delivery_mode(lot.get('auto_delivery') is True, cloned, product, stock_by_product, supplier_on)
    lot['delivery'] = mode
    lot['auto_delivery'] = mode in DELIVERY_AUTO