# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/lot_variants_managed.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from typing import Any, Dict, List, Optional, Set
from app.models.cloned_lot import ClonedLot
from app.services.addon_options import ADDON_FIELD, load_options
def _norm(text: Any) -> str:
    cleaned = str(text or '').replace('&gt;', '>').replace('&amp;', '&').replace('&', '+')
    return ' '.join(cleaned.split()).lower()
def _addon_titles(custom_options: Any) -> Set[str]:
    titles = set()
    for opt in load_options(custom_options):
        if opt.get('type') not in ['check_box', 'checkbox']:
            continue
        else:
            if not any((isinstance(v, dict) and (v.get(ADDON_FIELD) or v.get('key_id')) for v in opt.get('variants') or [])):
                pass
            else:
                titles.add(_norm(opt.get('title_ru') or opt.get('title')))
    return titles
def mark_managed(options: List[Dict[str, Any]], marketplace: str, row: Optional[ClonedLot]) -> None:
    addons = _addon_titles(row.custom_options) if row is not None and marketplace == 'ggsel' else set()
    for opt in options:
        if row is None:
            opt['managed'] = False
        else:
            if marketplace != 'ggsel':
                opt['managed'] = True
            else:
                if opt.get('type') == 'radio':
                    opt['managed'] = True
                else:
                    opt['managed'] = opt.get('type') == 'checkbox' and _norm(opt.get('title')) in addons
def only_unmanaged(options: List[Dict[str, Any]], changes: List[Dict[str, Any]]) -> bool:
    if not changes:
        return False
    else:
        free = {str(o.get('id')) for o in options if o.get('managed') is False}
        return all((str(c.get('option_id')) in free for c in changes))