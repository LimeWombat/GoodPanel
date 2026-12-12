# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/hub_report.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import hashlib
import logging
import os
import shutil
import threading
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional
from sqlalchemy import func, or_, select
from app.core import build_integrity, env_fingerprint, service_health
from app.core.config import settings
from app.core.paths import sqlite_file
from app.services import hub_report_stuck
logger = logging.getLogger(__name__)
AUTO_WINDOW_DAYS = 30
TOP_ERROR_SOURCES = 10
RECENT_ERRORS = 15
class _ErrorCounter(logging.Handler):
    def __init__(self) -> None:
        super().__init__(level=logging.ERROR)
        self.counts = Counter()
        self.lock_ = threading.Lock()
    def emit(self, record: logging.LogRecord) -> None:
        source = '.'.join(record.name.split('.')[:3])
        with self.lock_:
            self.counts[source] += 1
_counter = _ErrorCounter()
def install_error_counter() -> None:
    root = logging.getLogger()
    if _counter not in root.handlers:
        root.addHandler(_counter)
def errors_since_last_report() -> Dict[str, Any]:
    with _counter.lock_:
        counts = dict(_counter.counts)
    top = dict(sorted(counts.items(), key=lambda kv: -kv[1])[:TOP_ERROR_SOURCES])
    return {'total': sum(counts.values()), 'top': top}
def reset_errors() -> None:
    with _counter.lock_:
        _counter.counts.clear()
def _disk_free_mb() -> Optional[int]:
    try:
        return int(shutil.disk_usage(Path(settings.DATA_DIR).resolve()).free // 1048576)
    except OSError:
        return None
def _db_mb() -> Optional[float]:
    path = sqlite_file(settings.DATABASE_URL)
    try:
        return round(Path(path).stat().st_size / 1048576, 1) if path else None
    except OSError:
        return None
def _proc_rss_mb() -> Optional[float]:
    try:
        pages = int(Path('/proc/self/statm').read_text().split()[1])
        return round(pages * os.sysconf('SC_PAGE_SIZE') / 1048576, 1)
    except (OSError, ValueError, IndexError, AttributeError):
        return None
def rss_mb() -> Optional[float]:
    try:
        import psutil
        return round(psutil.Process(os.getpid()).memory_info().rss / 1048576, 1)
    except Exception:
        return _proc_rss_mb()
def seller_fingerprint(marketplace: str, seller_id: Optional[str]) -> str:
    if not seller_id:
        return ''
    else:
        market = 'plati' if marketplace == 'digiseller' else marketplace
        return hashlib.sha256(f'sellerist-seller:{market}:{str(seller_id).strip().lower()}'.encode()).hexdigest()[:20]
async def _auto_orders_30d(db: Any, include_sums: bool) -> Dict[str, Any]:
    from app.models.order import Order, OrderStatus
    since = datetime.now(timezone.utc) - timedelta(days=AUTO_WINDOW_DAYS)
    rows = (await db.execute(select(Order.marketplace, Order.currency, func.count(Order.id), func.sum(Order.total_price)).where(Order.created_at >= since, Order.status.in_([OrderStatus.DELIVERED.value, OrderStatus.COMPLETED.value]), Order.delivered_by_hand.is_(False), or_(Order.delivered_item_id.is_not(None), func.coalesce(Order.supplier_order_id, '') != '', func.coalesce(Order.delivery_payload_delivered, '') != '')).group_by(Order.marketplace, Order.currency))).all()
    counts = {}
    rub = {}
    other = {}
    for market, currency, n, total in rows:
        counts[market] = counts.get(market, 0) + int(n)
        code = (currency or 'RUB').strip().upper() or 'RUB'
        if code == 'RUB':
            rub[market] = rub.get(market, 0.0) + float(total or 0)
        else:
            other[code] = other.get(code, 0.0) + float(total or 0)
    out = {'auto_orders_30d': counts}
    if include_sums:
        out['auto_rub_30d'] = {m: round(v, 2) for m, v in rub.items() if v}
        out['auto_other_30d'] = {c: round(v, 2) for c, v in other.items() if v}
    return out
async def _accounts_and_orders(include_sales: bool) -> Dict[str, Any]:
    # irreducible cflow, using cdg fallback
    # ***<module>._accounts_and_orders: Failure: Different control flow
    from app.db.session import async_session_maker
    from app.models.marketplace_account import MarketplaceAccount
    from app.models.order import Order, OrderStatus
    from app.services import onboarding_checklist
    out = {}
    stale = None if not settings.BACKGROUND_WORKERS_ENABLED else 600
    async with async_session_maker() as db:
        accounts = []
        for acc in (await db.execute(select(MarketplaceAccount).order_by(MarketplaceAccount.id))).scalars():
            accounts.append({'id': acc.id, 'marketplace': acc.marketplace, 'active': bool(acc.is_active), 'orders': service_health.snapshot(f'account_orders:{acc.id}', stale_after_s=stale)['state'], 'chats': service_health.snapshot(f'account_chats:{acc.id}', stale_after_s=stale)['state'], 'auto_delivery': bool(acc.auto_delivery_enabled), 'auto_raise': bool(acc.auto_raise_lots), 'auto_response': bool(acc.auto_response_enabled), 'seller': seller_fingerprint(acc.marketplace, acc.seller_id)})
        out['accounts'] = accounts
        since = datetime.now(timezone.utc) - timedelta(days=1)
        stuck = (await db.execute(select(func.count(Order.id)).where(Order.created_at >= since, Order.status.in_([OrderStatus.REQUIRES_MANUAL.value, OrderStatus.FAILED.value])))).scalar_one()
        out['stuck_orders_24h'] = int(stuck or 0)
        try:
            out['stuck_reasons'] = await hub_report_stuck.stuck_reasons(db, since) if out['stuck_orders_24h'] else {}
        except Exception as e:
            logger.warning('[HubReport] stuck_reasons not read: %s', e, exc_info=True)
        out['orders_total'] = int((await db.execute(select(func.count(Order.id)))).scalar_one() or 0)
        try:
            out['onboarding_step'] = await onboarding_checklist.first_incomplete_step(db)
        except Exception as e:
            logger.warning('[HubReport] onboarding_step not read: %s', e, exc_info=True)
        out.update(await _auto_orders_30d(db, include_sales))
        if include_sales:
            rows = (await db.execute(select(Order.marketplace, func.count(Order.id), func.sum(Order.total_price)).where(Order.created_at >= since, Order.status.in_([OrderStatus.DELIVERED.value, OrderStatus.COMPLETED.value]), Order.currency == 'RUB').group_by(Order.marketplace))).all()
            out['sales_24h'] = {m: {'orders': int(n), 'rub': round(float(s or 0), 2)} for m, n, s in rows}
            return out
async def build_health(include_sales: Optional[bool]=None) -> Dict[str, Any]:
    from app.api.v1.health import process_uptime_s, service_states
    from app.services import supplier_modules
    if include_sales is None:
        include_sales = bool(settings.SHARE_SALES_STATS)
    out = {'v': 1, 'workers': bool(settings.BACKGROUND_WORKERS_ENABLED), 'uptime_min': process_uptime_s() // 60, 'services': service_states(), 'suppliers': {'nova': supplier_modules.nova_on(), 'dessly': supplier_modules.dessly_on()}, 'telegram': bool((settings.TELEGRAM_BOT_TOKEN or '').strip()), 'errors': errors_since_last_report(), 'disk_free_mb': _disk_free_mb(), 'db_mb': _db_mb(), 'rss_mb': rss_mb(), 'sales_shared': include_sales, 'integrity': build_integrity.summary(), 'env_fp': env_fingerprint.fingerprint()}
    try:
        out.update(await _accounts_and_orders(include_sales))
    except Exception as e:
        logger.warning(f'[HubReport] accounts not read: {e}')
        out['accounts_error'] = type(e).__name__
    return out
def recent_service_errors() -> List[Dict[str, Any]]:
    items = []
    for sid in service_health.all_ids():
        snap = service_health.snapshot(sid)
        if snap.get('last_error'):
            items.append({'service': sid, 'at': snap['last_error_at'], 'error': str(snap['last_error'])[:300]})
    items.sort(key=lambda x: x['at'] or '', reverse=True)
    return items[:RECENT_ERRORS]