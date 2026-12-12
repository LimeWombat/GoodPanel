# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/freeze_hide_problems.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import asyncio
from typing import Any, Dict, List
from app.services import freeze_hide
LOCK_WAIT_S = 5.0
class PassBusy(Exception):
    pass
async def dismiss(account_id: int) -> List[Dict[str, Any]]:
    key = str(int(account_id))
    try:
        await asyncio.wait_for(freeze_hide._lock.acquire(), LOCK_WAIT_S)
    except asyncio.TimeoutError:
        raise PassBusy() from None
    try:
        state = freeze_hide._load()
        entry = state['accounts'].get(key)
        snap = (state.get('snap') or {}).get(key)
        changed = False
        if entry is not None and entry.get('restore_failed'):
            state['accounts'].pop(key)
            changed = True
        else:
            if entry is not None and entry.get('hide_failed') and (not entry.get('dismissed')):
                        entry['dismissed'] = True
                        changed = True
        if snap is not None and snap.get('failed') and (not snap.get('dismissed')):
                    snap['dismissed'] = True
                    changed = True
        if changed:
            freeze_hide._save(state)
    finally:
        freeze_hide._lock.release()
    return freeze_hide.problems()