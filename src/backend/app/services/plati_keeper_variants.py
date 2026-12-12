# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/plati_keeper_variants.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import json
from typing import Any, Dict, Optional, Sequence
from app.models.cloned_lot import ClonedLot
def _radio(lot: ClonedLot) -> Optional[Dict[str, Any]]:
    # ***<module>._radio: Failure: Different control flow
    for g in json.loads(lot.custom_options or '[]'):
        if isinstance(g, dict) and g.get('type') == 'radio_button':
                if lot.category_type == 'mobile' and any(('offer_id' in v for v in g.get('variants') or [])):
                    return g
    return
def mark_hidden(lot: ClonedLot, variant_ids: Sequence[int], hidden: bool) -> None:
    groups = json.loads(lot.custom_options or '[]')
    for g in groups:
        if isinstance(g, dict) and g.get('type') == 'radio_button':
                for v in g.get('variants') or []:
                    if v.get('plati_variant_id') in variant_ids:
                        v['plati_hidden'] = hidden
    lot.custom_options = json.dumps(groups, ensure_ascii=False)