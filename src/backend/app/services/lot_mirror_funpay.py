# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/lot_mirror_funpay.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import time
from typing import Any, Dict, List, Optional, Tuple
from app.connectors import funpay_lot_scan
QUIET_AFTER_START = 180.0
PARTIAL_RETRY = 90.0
_PROCESS_START = time.monotonic()
def quiet_after_start(marketplace: str) -> bool:
    return marketplace == 'funpay' and time.monotonic() - _PROCESS_START < QUIET_AFTER_START
def hold_seconds(proxy_url: Optional[str], have_copy: bool) -> float:
    from app.connectors.funpay import FunPayThrottle
    blocked = FunPayThrottle.blocked_for(FunPayThrottle.key(proxy_url))
    if blocked > 0:
        return blocked
    else:
        if have_copy and quiet_after_start('funpay'):
            return QUIET_AFTER_START - (time.monotonic() - _PROCESS_START)
        else:
            return 0.0
def section_times(raw: Any, prev_lots: List[Dict[str, Any]]) -> Dict[str, float]:
    if not isinstance(raw, dict):
        return {str(x['node_id']): 0.0 for x in prev_lots if x.get('node_id')}
    else:
        out = {}
        for node, val in raw.items():
            if isinstance(val, dict):
                val = val.get('read_at')
            try:
                out[str(node)] = float(val or 0.0)
            except (TypeError, ValueError):
                out[str(node)] = 0.0
        return out
def _max_age(force: bool, forced_at: float) -> float:
    if not force:
        return funpay_lot_scan.SECTION_MAX_AGE
    else:
        return max(0.0, time.time() - forced_at) if forced_at else 0.0
async def read(raw_key: str, proxy_url: Optional[str], account: Any, prev: Dict[str, Any], force: bool=False, forced_at: float=0.0, recheck_nodes: set[str] | None=None) -> Tuple[List[Dict[str, Any]], bool, Dict[str, Any]]:
    # irreducible cflow, using cdg fallback
    # ***<module>.read: Failure: Compilation Error
    from app.connectors.funpay import FunPayConnector
    prev_lots = list(prev.get('lots') or [])
    sections = section_times(prev.get('sections'), prev_lots)
    async with FunPayConnector(golden_key=raw_key or '', proxy=proxy_url) as connector:
        if account.seller_id and str(account.seller_id) not in ['0', 'unknown']:
                connector.user_id = str(account.seller_id)
        if account.currency:
            connector.currency = account.currency
        if not connector.user_id or connector.user_id in ('unknown', '0'):
            from app.services import funpay_auth_alert
            prof = await connector.get_profile_and_balance()
            await funpay_auth_alert.observe_profile(account, prof)
        res = await funpay_lot_scan.scan_sections(connector, prev_lots, sections, max_age=_max_age(force, forced_at), recheck_nodes=recheck_nodes)
                for lot in res.lots:
                    if 'status' not in lot:
                        lot['status'] = 'active' if lot.get('is_active') else 'paused'
                    lot['marketplace_status'] = lot['status']
                extra = {'sections': res.read_at, 'sections_pending': res.pending, 'sections_total': res.total}
                extra['observed_ids'] = res.observed_ids
                if not res.complete:
                    extra['retry_in'] = PARTIAL_RETRY
                if res.rate_limited:
                    extra['rate_limited'] = True
                if force and (res.rate_limited or res.errors):
                        extra['force_again'] = True
                return (res.lots, res.complete, extra)