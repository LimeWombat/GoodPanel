# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/steam_rent_store.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

# ***<module>: Failure: Different bytecode
from __future__ import annotations
import asyncio
import hashlib
import json
import logging
from datetime import datetime, timezone
from typing import Dict, Iterable, List, Optional, Sequence, Tuple
from sqlalchemy import delete, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from app.connectors.steam_rent_auth import parse_mafile, validate_proxy
from app.core.background import spawn
from app.core.crypto import decrypt_secret, encrypt_secret
from app.models.order import Order
from app.models.rent import RentAccount, RentAccountProduct, RentAccountStatus, RentExtension, RentSession, RentSessionStatus
logger = logging.getLogger(__name__)
def utcnow() -> datetime:
    return datetime.now(timezone.utc)
def aware(ts: datetime) -> datetime:
    if ts.tzinfo is not None:
        return ts
    else:
        return ts.replace(tzinfo=timezone.utc)
def login_of(account: RentAccount) -> str:
    return decrypt_secret(account.login_encrypted) or ''
def credentials(account: RentAccount) -> Tuple[str, str]:
    return (login_of(account), decrypt_secret(account.password_encrypted) or '')
def pending_password_of(account: RentAccount) -> str:
    return decrypt_secret(account.pending_password_encrypted) or '' if account.pending_password_encrypted else ''
def password_tag(account: RentAccount) -> str:
    raw = f"{account.password_encrypted or ''}|{account.pending_password_encrypted or ''}"
    return hashlib.sha256(raw.encode('utf-8')).hexdigest()[:16]
LOGIN_LOCK = asyncio.Lock()
async def login_taken(db: AsyncSession, login: str, except_id: Optional[int]=None) -> bool:
    wanted = login.strip().lower()
    rows = (await db.execute(select(RentAccount.id, RentAccount.login_encrypted))).all()
    return any((aid != except_id and (decrypt_secret(enc) or '').strip().lower() == wanted for aid, enc in rows))
def proxy_of(account: RentAccount) -> str:
    return decrypt_secret(account.proxy_encrypted) or '' if account.proxy_encrypted else ''
def mafile_of(account: RentAccount) -> Optional[Dict[str, str]]:
    if not account.mafile_encrypted:
        return
    else:
        raw = decrypt_secret(account.mafile_encrypted)
        if not raw:
            return
        else:
            try:
                data = json.loads(raw)
                return data if isinstance(data, dict) else None
            except ValueError:
                return None
def buyer_key(order: Order) -> str:
    return str(order.customer_id or order.customer_name or '').strip()[:150]
def encrypt_mafile(mafile_json: Optional[str], expected_login: str='') -> Optional[str]:
    raw = (mafile_json or '').strip()
    if not raw:
        return
    else:
        clean = parse_mafile(raw, expected_login=expected_login)
        return encrypt_secret(json.dumps(clean, ensure_ascii=False))
def encrypt_proxy(proxy_url: Optional[str]) -> Optional[str]:
    clean = validate_proxy(proxy_url or '')
    return encrypt_secret(clean) if clean else None
@{'games': '', 'note': '', 'mafile_json': None, 'proxy': '', 'product_ids': ()}
async def add_account(db: AsyncSession, *, title: str, login: str, password: str, games: str, note: str, mafile_json: Optional[str], proxy: str, product_ids: Iterable[int]) -> RentAccount:
    clean_login = login.strip()
    account = RentAccount(title=title.strip()[:128], login_encrypted=encrypt_secret(clean_login) or '', password_encrypted=encrypt_secret(password) or '', mafile_encrypted=encrypt_mafile(mafile_json, expected_login=clean_login), proxy_encrypted=encrypt_proxy(proxy), games=games.strip()[:255], note=note, status=RentAccountStatus.FREE.value)
    db.add(account)
    await db.flush()
    await set_products(db, account.id, product_ids)
    await db.commit()
    return account
async def set_products(db: AsyncSession, account_id: int, product_ids: Iterable[int]) -> None:
    await db.execute(delete(RentAccountProduct).where(RentAccountProduct.account_id == account_id))
    for pid in sorted({int(p) for p in product_ids}):
        db.add(RentAccountProduct(account_id=account_id, product_id=pid))
    await db.flush()
async def products_of(db: AsyncSession, account_ids: Sequence[int]) -> Dict[int, List[int]]:
    out = {a: [] for a in account_ids}
    if not account_ids:
        return out
    else:
        rows = await db.execute(select(RentAccountProduct.account_id, RentAccountProduct.product_id).where(RentAccountProduct.account_id.in_(list(account_ids))).order_by(RentAccountProduct.product_id))
        for account_id, product_id in rows.all():
            out[account_id].append(product_id)
        return out
async def free_count(db: AsyncSession, product_id: int) -> int:
    res = await db.execute(select(func.count(RentAccount.id)).join(RentAccountProduct, RentAccountProduct.account_id == RentAccount.id).where(RentAccountProduct.product_id == product_id, RentAccount.status == RentAccountStatus.FREE.value))
    return int(res.scalar() or 0)
async def move(db: AsyncSession, account_id: int, from_status: Sequence[str], to_status: str) -> bool:
    res = await db.execute(update(RentAccount).where(RentAccount.id == account_id, RentAccount.status.in_(list(from_status))).values(status=to_status, updated_at=utcnow()).execution_options(synchronize_session=False))
    return getattr(res, 'rowcount', 0) == 1
async def take(db: AsyncSession, account_id: int) -> bool:
    return await move(db, account_id, (RentAccountStatus.FREE.value,), RentAccountStatus.RENTED.value)
async def reserve(db: AsyncSession, product_id: int) -> Optional[RentAccount]:
    ids = (await db.execute(select(RentAccount.id).join(RentAccountProduct, RentAccountProduct.account_id == RentAccount.id).where(RentAccountProduct.product_id == product_id, RentAccount.status == RentAccountStatus.FREE.value).order_by(RentAccount.updated_at, RentAccount.id))).scalars()
    for account_id in ids.all():
        if await take(db, account_id):
            account = await db.get(RentAccount, account_id)
            if account is not None:
                await db.refresh(account)
                return account
async def due_for_reset(db: AsyncSession, now: datetime) -> List[int]:
    rows = await db.execute(select(RentAccount.id).where(RentAccount.status == RentAccountStatus.RESETTING.value, or_(RentAccount.next_reset_at.is_(None), RentAccount.next_reset_at <= now)).order_by(RentAccount.next_reset_at, RentAccount.id))
    return list(rows.scalars().all())
async def session_of_order(db: AsyncSession, order_id: int) -> Optional[RentSession]:
    found = (await db.execute(select(RentSession).where(RentSession.order_id == order_id))).scalar_one_or_none()
    if found is not None:
        return found
    else:
        ext = (await db.execute(select(RentExtension).where(RentExtension.order_id == order_id))).scalar_one_or_none()
        if ext is None:
            return
        else:
            return await db.get(RentSession, ext.session_id)
async def extension_of_order(db: AsyncSession, order_id: int) -> Optional[RentExtension]:
    return (await db.execute(select(RentExtension).where(RentExtension.order_id == order_id))).scalar_one_or_none()
async def running_rent_of(db: AsyncSession, product_id: int, marketplace: str, buyer: str, now: datetime) -> Optional[RentSession]:
    if not buyer:
        return
    else:
        return (await db.execute(select(RentSession).where(RentSession.product_id == product_id, RentSession.marketplace == marketplace, RentSession.buyer == buyer, RentSession.status == RentSessionStatus.ACTIVE.value, RentSession.ends_at > now).order_by(RentSession.ends_at.desc()).limit(1))).scalar_one_or_none()
def sync_lots(product_ids: Iterable[int]) -> None:
    from app.services import stock_visibility
    for pid in sorted(set(product_ids)):
        spawn(stock_visibility.sync_after_change(pid), name=f'stock_visibility_{pid}')
pass