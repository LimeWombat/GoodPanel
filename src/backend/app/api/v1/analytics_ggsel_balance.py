# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/api/v1/analytics_ggsel_balance.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import logging
from typing import Any, Optional, Tuple
import httpx
logger = logging.getLogger(__name__)
CABINET = 'cabinet'
ESTIMATE = 'estimate'
def _num(value: Any) -> float:
    try:
        return float(value or 0.0)
    except (TypeError, ValueError):
        return 0.0
async def read_ggsel_balance(client: Any, seller_id: Optional[str]) -> Tuple[Optional[float], float, str]:
    # irreducible cflow, using cdg fallback
    # ***<module>.read_ggsel_balance: Failure: Compilation Error
    if getattr(client, 'cookies', ''):
        web = await client.fetch_web_balance()
            if web and web.get('amount_in_hold') is not None:
                return (_num(web.get('amount_in_hold')), _num(web.get('amount')), CABINET)
            else:
                return (None, _num((web or {}).get('amount')), ESTIMATE)
        office = await client.fetch_balance(seller_id=seller_id) or {}
        if office.get('amount_t_lock') is None:
            return (None, _num(office.get('amount_t_free')), ESTIMATE)
        else:
            return (_num(office.get('amount_t_lock')), _num(office.get('amount_t_free')), CABINET)
            except (RuntimeError, ValueError, OSError, httpx.HTTPError) as exc:
                    logger.warning('GGSel web balance for the hold card failed, the card estimates by orders: %s', exc)
                    return (None, 0.0, ESTIMATE)
def split_hold(cabinet: Optional[float], by_orders: float) -> Tuple[float, float, float]:
    if cabinet is None:
        return (by_orders, 0.0, 0.0)
    else:
        return (cabinet, max(0.0, cabinet - by_orders), max(0.0, by_orders - cabinet))