# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/analytics_fx.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from app.constants import DEFAULT_USD_RUB_RATE
async def display_usd_rub() -> float:
    from app.services.fx_rate_service import get_usd_rub_quote
    fx = await get_usd_rub_quote()
    return float(fx['usd_rub']) or float(DEFAULT_USD_RUB_RATE)