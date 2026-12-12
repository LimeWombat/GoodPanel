# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/freeze_hide_refreeze.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from typing import Any, Awaitable, Callable, Dict, Optional
def mark(state: Dict[str, Any]) -> None:
    state['told'] = [m for m in state.get('told', []) if not m.startswith('hide:')]
    state['snap'] = {}
    for key, e in state['accounts'].items():
        if e.pop('restore_failed', None):
            state['told'] = [m for m in state['told'] if m != f'restore:{key}']
        e['reopen'] = True
        e['done'] = False
        e['passes'] = 0
        e.pop('hide_failed', None)
        e.pop('dismissed', None)
async def reopen(entry: Dict[str, Any], kind: str, account: Any, snapshot: Callable[[str, Any], Awaitable[Optional[Dict[str, Any]]]]) -> bool:
    if kind != 'funpay':
        snap = await snapshot(kind, account)
        if snap is None:
            return False
        else:
            entry['ids'] = sorted(set(entry.get('ids', [])) | set(snap['ids']))
    entry.pop('reopen', None)
    return True