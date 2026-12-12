# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/ggsel_variant_heir.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from typing import Any, Dict, List, Optional
PREFERRED_DEFAULT = '(KZ)'
def _signed(variant: Dict[str, Any]) -> float:
    price = float(variant.get('price') or 0.0)
    return -price if variant.get('impact_type') == 'decrease' else price
def pick_heir(alive: List[Dict[str, Any]], on_sale: bool, confirmed: Optional[List[Dict[str, Any]]]=None) -> Optional[Dict[str, Any]]:
    free = next((v for v in alive if not float(v.get('price') or 0.0)), None)
    if on_sale:
        return free
    else:
        kz = next((v for v in alive if PREFERRED_DEFAULT in str(v.get('title_ru') or '')), None)
        return kz or free or min(confirmed or [], key=lambda v: abs(_signed(v)), default=None)
async def handover_allowed(client: Any, plan: Any, on_sale: bool) -> bool:
    if not plan.rebase:
        return True
    else:
        fresh = None if on_sale else await client.get_offer(int(plan.offer_id))
        if fresh and str(fresh.get('status') or '') == 'paused':
            return True
        else:
            plan.rebase = False
            return False