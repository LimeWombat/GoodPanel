# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/pricing_formula.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import math
from app.constants import MIN_GGSEL_SELLING_PRICE, net_income_rub, round_up_price
from app.services import business_rules
def _validate_inputs(cost_rub: float, fee: float) -> None:
    if not (math.isfinite(cost_rub) and cost_rub > 0 and math.isfinite(fee) and (0.0 <= fee < 1.0)):
        raise ValueError(f'cannot price cost={cost_rub!r} fee={fee!r}')
def _ceil_kopecks(value: float) -> float:
    return math.ceil(round(value * 100.0, 6)) / 100.0
def floor_price(cost_rub: float, fee: float, per_unit: bool=False) -> float:
    _validate_inputs(cost_rub, fee)
    raw = float(cost_rub) * business_rules.floor_ratio() / (1.0 - float(fee))
    if per_unit:
        return _ceil_kopecks(raw)
    else:
        return max(MIN_GGSEL_SELLING_PRICE, round_up_price(raw))
def net_ok(price_rub: float, cost_rub: float, fee: float) -> bool:
    return net_income_rub(price_rub, fee) >= float(cost_rub) * business_rules.floor_ratio()
def target_price(cost_rub: float, fee: float, per_unit: bool=False) -> float:
    _validate_inputs(cost_rub, fee)
    raw = float(cost_rub) * business_rules.target_ratio() / (1.0 - float(fee))
    price = _ceil_kopecks(raw) if per_unit else max(MIN_GGSEL_SELLING_PRICE, round_up_price(raw))
    floor = floor_price(cost_rub, fee, per_unit)
    if price < floor or not net_ok(price, cost_rub, fee):
        price = floor
        while not net_ok(price, cost_rub, fee):
            price = round(price + 0.01, 2) if per_unit else price + 1.0
    return price