# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/steam_rent_verify.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from __future__ import annotations
import logging
from typing import Any, Dict, Optional
from app.connectors import steam_rent_reset
from app.core.i18n import tr
from app.services import steam_rent_return
logger = logging.getLogger(__name__)
_MAX_REMEMBERED = 64
_results: Dict[int, Dict[str, Any]] = {}
def state_of(account_id: int) -> Optional[Dict[str, Any]]:
    found = _results.get(account_id)
    return dict(found) if found is not None else None
def is_running(account_id: int) -> bool:
    return (_results.get(account_id) or {}).get('state') == 'running'
def mark_running(account_id: int) -> None:
    if len(_results) >= _MAX_REMEMBERED and account_id not in _results:
            for key, value in list(_results.items()):
                if value.get('state') != 'running':
                    del _results[key]
                    break
    _results[account_id] = {'state': 'running', 'ok': False, 'error': ''}
async def run(account_id: int, *, login: str, password: str, mafile_json: Optional[str], proxy: Optional[str]) -> None:
    # irreducible cflow, using cdg fallback
    try:
        async with steam_rent_return.lock_for('proxy', (proxy or '').strip() or '__direct__'):
            ok, error = await steam_rent_reset.verify_account(login=login, password=password, mafile_json=mafile_json, proxy=proxy)
    except Exception as e:
        logger.exception('[SteamRent] verify of account #%s failed', account_id)
        ok, error = (False, tr('Неожиданная ошибка при проверке входа ({kind})', kind=type(e).__name__))
    _results[account_id] = {'state': 'done', 'ok': ok, 'error': error}