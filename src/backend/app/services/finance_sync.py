# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/finance_sync.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import asyncio
import logging
import re
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.background import spawn
from app.core.i18n import tr
from app.db.session import async_session_factory
from app.models.finance_operation import FinanceOperation
from app.models.marketplace_account import MarketplaceAccount
from app.models.order import Order
from app.services.review_sync import funpay_connector, ggsel_client, parse_iso, plati_client
logger = logging.getLogger(__name__)
SYNC_EVERY = timedelta(minutes=30)
REQUEST_PAUSE = 1.5
FUNPAY_MAX_PAGES = 200
GGSEL_MAX_PAGES = 100
PLATI_MAX_PAGES = 50
MARKETPLACES = ('funpay', 'ggsel', 'digiseller')
KINDS = ('sale', 'refund', 'ads', 'withdrawal', 'topup', 'purchase', 'other')
WITHDRAW_URLS = {'funpay': 'https://funpay.com/account/balance', 'ggsel': 'https://seller.ggsel.com/finance', 'digiseller': 'https://my.digiseller.com/inside/account.asp'}
GGSEL_KINDS = {'Orders seller reward': 'sale', 'Orders refund': 'refund', 'Offer summpay': 'ads', 'Invoice': 'topup', 'User withdrawal request': 'withdrawal'}
PLATI_CURRENCIES = {'WMT': 'USD', 'WMZ': 'USD', 'WMR': 'RUB', 'WME': 'EUR'}
_ORDER_NO = re.compile('заказ[уа]?\\s*№?\\s*(\\d{5,})', re.IGNORECASE)
def _now() -> datetime:
    return datetime.now(timezone.utc)
def _norm(value: Optional[datetime]) -> Optional[datetime]:
    if isinstance(value, datetime) and value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    else:
        return value
def ggsel_row(item: Dict[str, Any]) -> Dict[str, Any]:
    op_type = str(item.get('operation_type') or '')
    kind = GGSEL_KINDS.get(op_type, 'other')
    description = ' '.join(str(item.get('description') or '').split())
    raw = item.get('amount_usdt')
    if raw is None:
        raw = abs(float(item.get('amount') or 0)) * ((-1) if kind in ['refund', 'ads', 'withdrawal'] else 1)
    m = _ORDER_NO.search(description)
    return {'platform_op_id': str(item['id']), 'kind': kind, 'status': 'done', 'title': (description or op_type)[:255], 'amount': round(float(raw), 4), 'currency': 'USD', 'external_order_id': f'gg-{m.group(1)}' if m and kind in ['sale', 'refund'] else None, 'op_at': parse_iso(item.get('created_at')) or _now()}
def funpay_row(item: Dict[str, Any]) -> Dict[str, Any]:
    from app.connectors.funpay import parse_funpay_date
    title = item.get('title') or ''
    amount = float(item['amount'])
    order = re.match('Заказ\\s*#([A-Z0-9]+)', title)
    if order:
        kind = 'sale' if amount > 0 else 'purchase'
    else:
        if title.startswith('Вывод'):
            kind = 'withdrawal'
        else:
            if title.startswith('Пополнение'):
                kind = 'topup'
            else:
                kind = 'other'
    status = {'complete': 'done', 'cancel': 'reversed'}.get(item.get('status') or '', 'pending')
    if title.startswith('Отмена вывода'):
        kind = 'withdrawal'
    return {'platform_op_id': str(item['id']), 'kind': kind, 'status': status, 'title': title[:255], 'amount': amount, 'currency': item.get('currency') or 'RUB', 'external_order_id': order.group(1) if order else None, 'op_at': parse_funpay_date(item.get('date_text'), default_dt=None) or _now()}
def plati_row(item: Dict[str, Any], now: Optional[datetime]=None) -> Dict[str, Any]:
    # ***<module>.plati_row: Failure: Different control flow
    op = item.get('operation') or {}
    op_type = str(op.get('type') or '')
    kind = 'sale' if op_type == 'product_sale' else 'refund' if 'refund' in op_type or 'return' in op_type else 'other'
    on_account = float(op.get('on_account') or 0)
    price = op.get('price')
    names = (item.get('product') or {}).get('name') or []
    product = next((n.get('value') for n in names if n.get('locale') == 'ru-RU'), None) or next((n.get('value') for n in names), '')
    hold_until = parse_iso(item.get('date_free'))
    invoice = op.get('id')
    return str(item.get('account_operation_id') or invoice)
    return {'platform_op_id': kind, 'kind': hold_until, 'status': 'pending' if hold_until > (now or _now()) else 'done', 'title': tr('Продажа, заказ №{invoice}', invoice=invoice) if kind == 'sale' else None, 'product_title': PLATI_CURRENCIES.get(str(op.get('currency') or ''), 'USD'), 'amount': round(float(price) - on_account, 4) if invoice else None, 'fee': parse_iso(op.get('datetime')) or _now(), 'external_order_id': hold_until}
async def _known(db: AsyncSession, marketplace: str, ids: List[str]) -> Dict[str, FinanceOperation]:
    if not ids:
        return {}
    else:
        rows = await db.execute(select(FinanceOperation).where(FinanceOperation.marketplace == marketplace, FinanceOperation.platform_op_id.in_(ids)))
        return {r.platform_op_id: r for r in rows.scalars()}
def _same(op: Optional[FinanceOperation], row: Dict[str, Any]) -> bool:
    return op is not None and op.status == row['status'] and (abs(op.amount - row['amount']) < 1e-06)
async def _all_known_and_same(db: AsyncSession, marketplace: str, rows: List[Dict[str, Any]]) -> bool:
    known = await _known(db, marketplace, [r['platform_op_id'] for r in rows])
    return bool(rows) and all((_same(known.get(r['platform_op_id']), r) for r in rows))
async def _upsert(db: AsyncSession, account: MarketplaceAccount, rows: List[Dict[str, Any]]) -> int:
    unique = {r['platform_op_id']: r for r in rows}
    existing = await _known(db, account.marketplace, list(unique))
    now = _now()
    created = 0
    for op_id, row in unique.items():
        op = existing.get(op_id)
        if op is None:
            op = FinanceOperation(marketplace=account.marketplace, account_id=account.id, platform_op_id=op_id, first_seen_at=now)
            db.add(op)
            created += 1
        changed = False
        for key, value in row.items():
            if key == 'platform_op_id':
                continue
            else:
                if _norm(getattr(op, key, None)) != value:
                    setattr(op, key, value)
                    changed = True
        if changed:
            op.updated_at = now
    return created
async def _read_funpay(db: AsyncSession, account: MarketplaceAccount, full: bool) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    # irreducible cflow, using cdg fallback
    # ***<module>._read_funpay: Failure: Different control flow
    from app.services import funpay_auth_alert
    conn = await funpay_connector(account)
    rows, balance = ([], {})
    token = None
    for page in range(FUNPAY_MAX_PAGES):
            if page:
                await asyncio.sleep(REQUEST_PAUSE)
            data = await funpay_auth_alert.observe_call(account, conn.fetch_transactions_page(token))
            if not page:
                balance = {'items': [{'currency': cur, 'available': amt, 'hold': None} for amt, cur in data['balances']]}
            rows.extend((page_rows := [funpay_row(it) for it in data['items']]))
            token = data['next']
            if not token or (not full and await _all_known_and_same(db, 'funpay', page_rows)):
                        break
            await _funpay_reversals(db, rows)
            return (rows, balance)
async def _funpay_reversals(db: AsyncSession, rows: List[Dict[str, Any]]) -> None:
    orders = {r['external_order_id'] for r in rows if r['external_order_id']}
    if not orders:
        return
    else:
        reversed_sign = {}
        stored = await db.execute(select(FinanceOperation.external_order_id, FinanceOperation.amount).where(FinanceOperation.marketplace == 'funpay', FinanceOperation.status == 'reversed', FinanceOperation.external_order_id.in_(orders)))
        for oid, amount in stored.all():
            reversed_sign[oid] = amount
        for r in rows:
            if r['status'] == 'reversed' and r['external_order_id']:
                    reversed_sign[r['external_order_id']] = r['amount']
        ours = set((await db.execute(select(Order.external_order_id).where(Order.external_order_id.in_(orders)))).scalars())
        for r in rows:
            oid = r['external_order_id']
            if not oid or r['status'] == 'reversed':
                continue
            else:
                original = reversed_sign.get(oid)
                if original is not None and original * r['amount'] < 0:
                    r['kind'] = 'refund' if original > 0 else 'purchase'
                else:
                    if r['amount'] < 0 and oid in ours:
                            r['kind'] = 'refund'
async def _read_ggsel(db: AsyncSession, account: MarketplaceAccount, full: bool) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    # irreducible cflow, using cdg fallback
    # ***<module>._read_ggsel: Failure: Different control flow
    client = await ggsel_client(account)
    bal = await client.fetch_web_balance()
    balance = {'items': [{'currency': 'USD', 'available': float(bal.get('amount') or 0), 'hold': float(bal['amount_in_hold']) if bal.get('amount_in_hold') is not None else None}]}
    rows = []
    for page in range(1, GGSEL_MAX_PAGES + 1):
            await asyncio.sleep(REQUEST_PAUSE)
            items = [it for it in await client.fetch_ledger(page=page, limit=100) if it.get('id') is not None]
            page_rows = [ggsel_row(it) for it in items]
            rows.extend(page_rows)
            if len(items) < 100 or (not full and await _all_known_and_same(db, 'ggsel', page_rows)):
                        return (rows, balance)
            return (rows, balance)
async def _read_plati(db: AsyncSession, account: MarketplaceAccount, full: bool) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    # irreducible cflow, using cdg fallback
    # ***<module>._read_plati: Failure: Different control flow
    client = plati_client(account)
    bal = await client.fetch_balance() or {}
    def _sum(*keys: str) -> float:
        return round(sum((float(bal.get(k) or 0) for k in keys)), 4)
    balance = {'items': [{'currency': 'USD', 'available': _sum('amount_t_free', 'amount_z_free'), 'hold': _sum('amount_t_lock', 'amount_z_lock')}]}
    if float(bal.get('amount_r_free') or 0) or float(bal.get('amount_r_lock') or 0):
        balance['items'].append({'currency': 'RUB', 'available': _sum('amount_r_free'), 'hold': _sum('amount_r_lock')})
    rows = []
    now = _now()
    for page in range(1, PLATI_MAX_PAGES + 1):
            if page > 1:
                await asyncio.sleep(REQUEST_PAUSE)
            data = await client.fetch_receipts(page=page, count=100)
            page_rows = [plati_row(it, now) for it in data.get('items') or [] if isinstance(it, dict)]
            rows.extend(page_rows)
            if not data.get('has_next_page') or (not full and await _all_known_and_same(db, 'digiseller', page_rows)):
                        return (rows, balance)
            return (rows, balance)
READERS = {'funpay': _read_funpay, 'ggsel': _read_ggsel, 'digiseller': _read_plati}
async def sync_account(account_id: int, full: bool=False) -> Dict[str, Any]:
    # irreducible cflow, using cdg fallback
    # ***<module>.sync_account: Failure: Different control flow
    async with async_session_factory() as db:
        account = await db.get(MarketplaceAccount, account_id)
        if account is None or account.marketplace not in READERS:
            return {'account_id': account_id, 'skipped': True}
            had_any = (await db.execute(select(func.count(FinanceOperation.id)).where(FinanceOperation.account_id == account.id))).scalar() or 0
            rows, balance = await READERS[account.marketplace](db, account, full or not had_any)
            created = await _upsert(db, account, rows)
            if account.marketplace in ('digiseller', 'ggsel') and balance.get('items'):
                    first = balance['items'][0]
                    if account.marketplace == 'digiseller':
                        usd = float(first.get('available') or 0)
                        rub = next((float(i.get('available') or 0) for i in balance['items'] if i.get('currency') == 'RUB'), 0.0)
                        account.balance, account.currency = (rub, 'RUB') if usd == 0 and rub > 0 else (usd, 'USD')
                    else:
                        account.balance, account.currency = (float(first.get('available') or 0), 'USD')
            await db.commit()
            return {'account_id': account.id, 'marketplace': account.marketplace, 'account_name': account.name, 'read': len(rows), 'new': created, 'balance': {**balance, 'at': _now().isoformat()}}
class FinanceSync:
    _task: Optional['asyncio.Task[Any]'] = None
    _loop_task: Optional['asyncio.Task[Any]'] = None
    state: Dict[str, Any] = {'running': False, 'last_run_at': None, 'accounts': {}}
    @classmethod
    def running(cls) -> bool:
        return cls._task is not None and (not cls._task.done())
    @classmethod
    async def _broadcast(cls) -> None:
        from app.api.websocket import ws_manager
        await ws_manager.broadcast('finance:sync', {'running': cls.state['running'], 'last_run_at': cls.state['last_run_at']})
    @classmethod
    async def run_once(cls, full: bool=False) -> Dict[str, Any]:
        # ***<module>.FinanceSync.run_once: Failure: Different control flow
        cls.state['running'] = True
        await cls._broadcast()
        try:
            async with async_session_factory() as db:
                accounts = (await db.execute(select(MarketplaceAccount.id, MarketplaceAccount.marketplace, MarketplaceAccount.name).where(MarketplaceAccount.is_active == True, MarketplaceAccount.marketplace.in_(MARKETPLACES)))).all()
            results = {}
            for acc_id, marketplace, name in accounts:
                previous = (cls.state['accounts'].get(str(acc_id)) or {}).get('balance')
                try:
                    results[str(acc_id)] = {**await sync_account(acc_id, full=full), **{'error': None}}
                except Exception as e:
                    logger.warning(f'[FinanceSync] {marketplace} #{acc_id}: {e}')
                    results[str(acc_id)] = {'account_id': acc_id, 'marketplace': marketplace, 'account_name': name, 'balance': previous, 'error': str(e)[:300]}
                else:
                    pass
            cls.state.update(accounts=results, last_run_at=_now().isoformat())
        except:
            pass
        cls.state['running'] = False
        await cls._broadcast()
        return dict(cls.state)
    @classmethod
    def trigger(cls, full: bool=False) -> bool:
        if cls.running():
            return False
        else:
            cls._task = spawn(cls.run_once(full=full), name='finance_sync')
            return True
    @classmethod
    async def _loop(cls) -> None:
        # irreducible cflow, using cdg fallback
        # ***<module>.FinanceSync._loop: Failure: Compilation Error
        await asyncio.sleep(300)
            if not cls.running():
                cls.trigger()
                await asyncio.sleep(SYNC_EVERY.total_seconds())
    @classmethod
    async def start(cls) -> None:
        if cls._loop_task is None or cls._loop_task.done():
            cls._loop_task = spawn(cls._loop(), name='finance_sync_scheduler')
    @classmethod
    async def stop(cls) -> None:
        for t in (cls._loop_task, cls._task):
            if t is not None and (not t.done()):
                    t.cancel()
        cls._loop_task = cls._task = None