# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/lot_region.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import re
from typing import Any, Dict, Optional
_LOT_ID_REGION_RE = re.compile('-\\d+RUB-([A-Z]{2}|CIS)-GG\\d+$')
def single_region_of_lot(target_lot_id: Optional[str]) -> Optional[str]:
    m = _LOT_ID_REGION_RE.search(str(target_lot_id or '').upper())
    return m.group(1) if m else None
def gift_region(lot: Any, variant: Optional[Dict[str, Any]]=None) -> Optional[str]:
    code = str((variant or {}).get('region_code') or '').strip().upper()
    return code or single_region_of_lot(getattr(lot, 'target_lot_id', None))