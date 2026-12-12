# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/api/v1/analytics_plati_hold.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import time
from typing import Any, Dict, List, Optional, Tuple
from fastapi import Depends, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.api.v1.analytics import router
from app.core.i18n import tr
from app.db.session import get_db
from app.models.marketplace_account import MarketplaceAccount
from app.services.analytics_fx import display_usd_rub
CACHE_TTL = 300
_CACHE: Dict[int, Dict[str, Any]] = {}
def _num(balance: Dict[str, Any], *keys: str) -> float:
    total = 0.0
    for key in keys:
        try:
            total += float(balance.get(key) or 0)
        except (TypeError, ValueError):
            pass
    return total
async def _active_accounts(db: AsyncSession) -> List[MarketplaceAccount]:
    rows = await db.execute(select(MarketplaceAccount).where(MarketplaceAccount.marketplace == 'digiseller', MarketplaceAccount.is_active.is_(True), MarketplaceAccount.deleted_at.is_(None)).order_by(MarketplaceAccount.id))
    return list(rows.scalars().all())
async def _balance(acc: MarketplaceAccount, force: bool) -> Optional[Dict[str, Any]]:
    from app.services.review_sync import plati_client
    hit = _CACHE.get(acc.id)
    if not force and hit is not None and (time.time() - hit['at'] < CACHE_TTL):
        cached = hit['balance']
        return cached
    else:
        try:
            balance = await plati_client(acc).fetch_balance()
        except (RuntimeError, ValueError, OSError):
            return
        if not isinstance(balance, dict):
            return
        else:
            _CACHE[acc.id] = {'at': time.time(), 'balance': balance}
            return balance
async def _read_plati_balances(db: AsyncSession, force: bool) -> Tuple[List[Dict[str, Any]], int, int]:
    accounts = await _active_accounts(db)
    live = {a.id for a in accounts}
    for gone in [i for i in _CACHE if i not in live]:
        _CACHE.pop(gone, None)
    ok = []
    for acc in accounts:
        balance = await _balance(acc, force)
        if balance is not None:
            ok.append(balance)
    return (ok, len(accounts), len(accounts) - len(ok))
@router.get('/plati/hold')
async def get_plati_hold(currency: str=Query('RUB', pattern='^(RUB|USD)$'), force_refresh: bool=False, db: AsyncSession=Depends(get_db)) -> Dict[str, Any]:
    rate = await display_usd_rub()
    balances, total, failed = await _read_plati_balances(db, force_refresh)
    base = {'connected': total > 0, 'error': total > 0 and (not balances), 'incomplete': failed > 0, 'accounts_total': total, 'accounts_failed': failed, 'currency': currency, 'exchange_rate': rate if currency == 'RUB' else 1.0, 'total_locked': 0.0, 'total_free': 0.0}
    if total == 0:
        base['message'] = tr('Аккаунт Plati не подключён или не отвечает')
        return base
    else:
        locked_usd = sum((_num(b, 'amount_t_lock', 'amount_z_lock') for b in balances))
        free_usd = sum((_num(b, 'amount_t_free', 'amount_z_free') for b in balances))
        locked_rub = sum((_num(b, 'amount_r_lock') for b in balances))
        free_rub = sum((_num(b, 'amount_r_free') for b in balances))
        if currency == 'RUB':
            locked, free = (locked_usd * rate + locked_rub, free_usd * rate + free_rub)
        else:
            locked, free = (locked_usd + locked_rub / rate, free_usd + free_rub / rate)
        base.update(total_locked=round(locked, 2), total_free=round(free, 2))
        return base