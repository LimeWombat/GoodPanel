# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/lot_mirror_edits.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import re
import time
from typing import Any, Dict, List
just_edited: Dict[int, Dict[str, Dict[str, Any]]] = {}
EDIT_FIELDS = ('price', 'title', 'is_active')
_GGSEL_TAIL_RE = re.compile('GG-?(\\d+)$', re.IGNORECASE)
def norm_key(key: str) -> str:
    m = _GGSEL_TAIL_RE.search(key)
    if m:
        return m.group(1)
    else:
        digits = ''.join((c for c in key if c.isdigit()))
        return digits or key
def _lot_key(lot: Dict[str, Any]) -> str:
    return str(lot.get('id') or lot.get('lot_id') or '')
def _same(field: str, a: Any, b: Any) -> bool:
    if field == 'price':
        try:
            return abs(float(a) - float(b)) < 0.005
        except (TypeError, ValueError):
            return False
    else:
        if field == 'is_active':
            return bool(a) == bool(b)
        else:
            return str(a or '').strip() == str(b or '').strip()
def _put_fields(row: Dict[str, Any], fields: Dict[str, Any]) -> None:
    for name, value in fields.items():
        row[name] = value
        if name == 'price':
            row['raw_price'] = f"{value:g} {row.get('currency') or 'RUB'}"
        else:
            if name == 'is_active':
                row['status'] = row['marketplace_status'] = 'active' if value else 'paused'
def record(account_id: int, lots: List[Dict[str, Any]], lot_ids: List[str], fields: Dict[str, Any]) -> bool:
    fields = {k: v for k, v in fields.items() if k in EDIT_FIELDS and v is not None}
    keys = {norm_key(str(x)) for x in lot_ids if str(x)}
    if not fields or not keys:
        return False
    else:
        now = time.time()
        book = just_edited.setdefault(account_id, {})
        changed = False
        for row in lots:
            key = norm_key(_lot_key(row))
            if key not in keys:
                continue
            else:
                held = book.get(key)
                stale = {k: set(v) for k, v in held['stale'].items()} if held else {}
                for f in fields:
                    stale.setdefault(f, set()).add(held['new'][f] if held and f in held['new'] else row.get(f))
                book[key] = {'at': now, 'new': {**(held['new'] if held else {}), **fields}, 'stale': stale}
                _put_fields(row, fields)
                changed = True
        return changed
def keep(account_id: int, rows: List[Dict[str, Any]], now: float, hold: float, observed_ids: set[str] | None=None) -> bool:
    held = {k: v for k, v in just_edited.get(account_id, {}).items() if now - v['at'] < hold}
    just_edited[account_id] = held
    if not held:
        return False
    else:
        for row in rows:
            key = norm_key(_lot_key(row))
            edit = held.get(key)
            if edit is None:
                continue
            else:
                if observed_ids is not None and _lot_key(row) not in observed_ids:
                        _put_fields(row, edit['new'])
                        continue
                for f in list(edit['new']):
                    if f not in row or _same(f, row[f], edit['new'][f]):
                        del edit['new'][f]
                    else:
                        if any((_same(f, row[f], v) for v in edit['stale'].get(f, ()))):
                            _put_fields(row, {f: edit['new'][f]})
                        else:
                            del edit['new'][f]
                if not edit['new']:
                    held.pop(key)
        return bool(held)