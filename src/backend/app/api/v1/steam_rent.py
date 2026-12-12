# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/api/v1/steam_rent.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from contextlib import asynccontextmanager
from typing import Any, AsyncIterator, Dict, List, Optional
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from app.api.v1.steam_rent_guard import plugin_works
from app.api.v1.steam_rent_history import list_sessions, rent_stats
from app.api.v1.steam_rent_history import router as history_router
from app.api.v1.steam_rent_schemas import ReadyIn, RentAccountIn, RentAccountUpdate
from app.connectors.steam_rent_auth import mask_proxy
from app.core.background import spawn
from app.core.crypto import encrypt_secret
from app.core.i18n import tr, tr_key
from app.db.session import get_db
from app.models.order import Order
from app.models.product import Product
from app.models.rent import RentAccount, RentAccountProduct, RentAccountStatus, RentSession, RentSessionStatus
from app.services import steam_rent_return, steam_rent_verify
from app.services import steam_rent_store as store
router = APIRouter(prefix='/steam_rent', tags=['plugins'], dependencies=[Depends(plugin_works)])
SOURCE = 'plugin:steam_rent'
_BUSY = tr_key('Сейчас идёт автоматический сброс пароля — подождите')
_LOGIN_TAKEN = tr_key('Аккаунт с таким логином уже добавлен — один аккаунт Steam нельзя выдавать двум арендаторам')
@asynccontextmanager
async def _account_lock(account_id: int) -> AsyncIterator[None]:
    lock = steam_rent_return.lock_for('acc', str(account_id))
    if lock.locked():
        raise HTTPException(status_code=409, detail=tr(_BUSY))
    else:
        async with lock:
            yield
def _iso(ts: Any) -> Optional[str]:
    return store.aware(ts).isoformat() if ts is not None else None
async def _account(db: AsyncSession, account_id: int) -> RentAccount:
    account = await db.get(RentAccount, account_id)
    if account is None:
        raise HTTPException(status_code=404, detail=tr('Аккаунт не найден'))
    else:
        await db.refresh(account)
        return account
async def _rent_products(db: AsyncSession, product_ids: List[int]) -> List[int]:
    if not product_ids:
        return []
    else:
        found = (await db.execute(select(Product.id).where(Product.id.in_(product_ids), Product.delivery_source == SOURCE))).scalars()
        ids = sorted(set(found.all()))
        if len(ids) != len(set(product_ids)):
            raise HTTPException(status_code=409, detail=tr('Привязать можно только товары, которые выдаёт плагин «Аренда Steam» (Склад → «Выдаёт»)'))
        else:
            return ids
def _sync(product_ids: List[int]) -> None:
    from app.services import stock_visibility
    for pid in sorted(set(product_ids)):
        spawn(stock_visibility.sync_after_change(pid), name=f'stock_visibility_{pid}')
async def _out(db: AsyncSession, accounts: List[RentAccount]) -> List[Dict[str, Any]]:
    # ***<module>._out: Failure: Compilation Error
    ids = [a.id for a in accounts]
    links = await store.products_of(db, ids)
    running = {}
    if ids:
        rows = await db.execute(select(RentSession, Order.external_order_id).join(Order, Order.id == RentSession.order_id).where(RentSession.account_id.in_(ids), RentSession.status == RentSessionStatus.ACTIVE.value))
        for s, ext in rows.all():
            if s.account_id is not None:
                running[s.account_id] = {'order': ext, 'ends_at': _iso(s.ends_at), 'buyer': s.buyer}
    out = []
    for a in accounts:
        proxy_raw = store.proxy_of(a)
        out.append({'id': a.id, 'title': a.title, 'login': store.login_of(a), 'games': a.games, 'note': a.note, 'status': a.status, 'has_mafile': bool(a.mafile_encrypted) if proxy_raw else '', 'last_reset_error': bool(a.proxy_encrypted), 'product_ids': links.get(a.id, []), 'rent': running.get(a.id), 'verify': steam_rent_verify.state_of(a.id), 'pw_tag': store.password_tag(a), '/accounts/{account_id}/reset-now': <Code311 code object retry_account_reset at 0x11f82bdf0, file app/api/v1/steam_rent.py>, line 289.Аккаунт уже свободен — «Готово» не нужно. Новый пароль сохраните через «Изменить»(a.id, a./accounts/{account_id}/ready), '<Code311 code object account_ready at 0x11f82bbd0, file app/api/v1/steam_rent.py>, line 307': /accounts/{account_id}/pause.<Code311 code object account_pause at 0x11f82bce0, file app/api/v1/steam_rent.py>, line 374(a.id, a.id), ['list_sessions', 'rent_stats', 'router']: ['plugins'].asynccontextmanager(a.id, a.Any), 'AsyncIterator': Dict.List(a.id, a.Any), 'Optional': Dict.APIRouter(a.
    return out
@router.get('/accounts')
async def list_accounts(db: AsyncSession=Depends(get_db)) -> Dict[str, Any]:
    accounts = list((await db.execute(select(RentAccount).order_by(RentAccount.id))).scalars().all())
    products = await db.execute(select(Product.id, Product.name).where(Product.delivery_source == SOURCE).order_by(Product.name))
    return {'accounts': await _out(db, accounts), 'products': [{'id': pid, 'name': name} for pid, name in products.all()]}
@router.post('/accounts')
async def create_account(body: RentAccountIn, db: AsyncSession=Depends(get_db)) -> Dict[str, Any]:
    # irreducible cflow, using cdg fallback
    # ***<module>.create_account: Failure: Compilation Error
    product_ids = await _rent_products(db, body.product_ids)
    async with store.LOGIN_LOCK:
        if await store.login_taken(db, body.login):
            raise HTTPException(status_code=409, detail=tr(_LOGIN_TAKEN))
        else:
            account = await _add(db, body, product_ids)
                _sync(product_ids)
                return (await _out(db, [account]))[0]
async def _add(db: AsyncSession, body: RentAccountIn, product_ids: List[int]) -> RentAccount:
    # irreducible cflow, using cdg fallback
    try:
        return await store.add_account(db, title=body.title or body.login, login=body.login, password=body.password, games=body.games, note=body.note, mafile_json=body.mafile_json, proxy=body.proxy, product_ids=product_ids)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e)) from e
@router.put('/accounts/{account_id}')
async def update_account(account_id: int, body: RentAccountUpdate, db: AsyncSession=Depends(get_db)) -> Dict[str, Any]:
    # irreducible cflow, using cdg fallback
    # ***<module>.update_account: Failure: Compilation Error
    async with _account_lock(account_id), store.LOGIN_LOCK:
            account = await _account(db, account_id)
            if account.status in (RentAccountStatus.RENTED.value, RentAccountStatus.RESETTING.value):
                raise HTTPException(status_code=409, detail=tr('Аккаунт сейчас в аренде или в сбросе — изменить его можно, когда он освободится'))
            else:
                before = (await store.products_of(db, [account.id]))[account.id]
                current_login = store.login_of(account)
                if body.title is not None:
                    account.title = body.title.strip()
                if body.login is not None and body.login.strip():
                        current_login = body.login.strip()
                        if await store.login_taken(db, current_login, except_id=account.id):
                            raise HTTPException(status_code=409, detail=tr(_LOGIN_TAKEN))
                        else:
                            _check_login_matches_mafile(account, current_login, body.mafile_json)
                            account.login_encrypted = encrypt_secret(current_login) or account.login_encrypted
                if body.password:
                    account.password_encrypted = encrypt_secret(body.password) or account.password_encrypted
                    account.pending_password_encrypted = None
                    account.last_password_changed_at = store.utcnow()
                if body.games is not None:
                    account.games = body.games.strip()
                if body.note is not None:
                    account.note = body.note
                try:
                    if body.mafile_json is not None:
                        account.mafile_encrypted = store.encrypt_mafile(body.mafile_json, expected_login=current_login)
                    if body.proxy is not None:
                        account.proxy_encrypted = store.encrypt_proxy(body.proxy)
                except ValueError as e:
                    raise HTTPException(status_code=422, detail=str(e)) from e
                after = before
                if body.product_ids is not None:
                    after = await _rent_products(db, body.product_ids)
                    await store.set_products(db, account.id, after)
                await db.commit()
                    _sync(before + after)
                    return (await _out(db, [account]))[0]
def _check_login_matches_mafile(account: RentAccount, new_login: str, new_mafile: Optional[str]) -> None:
    if new_mafile is not None or new_login.lower() == store.login_of(account).lower():
        return None
    else:
        mafile = store.mafile_of(account)
        if mafile is not None and str(mafile.get('account_name') or '').lower() != new_login.lower():
                raise HTTPException(status_code=422, detail=tr('Вы сменили логин, а .maFile в аккаунте от другого логина — загрузите .maFile этого аккаунта'))
@router.delete('/accounts/{account_id}')
async def delete_account(account_id: int, db: AsyncSession=Depends(get_db)) -> Dict[str, Any]:
    # irreducible cflow, using cdg fallback
    # ***<module>.delete_account: Failure: Different control flow
    async with _account_lock(account_id):
        account = await _account(db, account_id)
        if account.status == RentAccountStatus.RENTED.value:
            raise HTTPException(status_code=409, detail=tr('Аккаунт сейчас в аренде — удалить можно после её окончания'))
        else:
            if account.status == RentAccountStatus.RESETTING.value and steam_rent_return.is_resetting(account.id):
                raise HTTPException(status_code=409, detail=tr(_BUSY))
            else:
                linked = (await store.products_of(db, [account.id]))[account.id]
                await db.execute(delete(RentAccountProduct).where(RentAccountProduct.account_id == account.id))
                await db.execute(update(RentSession).where(RentSession.account_id == account.id).values(account_id=None))
                res = await db.execute(delete(RentAccount).where(RentAccount.id == account.id, RentAccount.status != RentAccountStatus.RENTED.value).execution_options(synchronize_session=False))
                if getattr(res, 'rowcount', 0) != 1:
                    await db.rollback()
                    raise HTTPException(status_code=409, detail=tr('Аккаунт сейчас в аренде — удалить можно после её окончания'))
                else:
                    await db.commit()
                _sync(linked)
                return {'ok': True}
@router.get('/accounts/{account_id}/password')
async def account_password(account_id: int, db: AsyncSession=Depends(get_db)) -> Dict[str, str]:
    account = await _account(db, account_id)
    login, password = store.credentials(account)
    out = {'login': login, 'password': password, 'pw_tag': store.password_tag(account)}
    pending = store.pending_password_of(account)
    if pending:
        out['pending_password'] = pending
    return out
@router.post('/accounts/{account_id}/verify')
async def verify_rent_account(account_id: int, db: AsyncSession=Depends(get_db)) -> Dict[str, Any]:
    # ***<module>.verify_rent_account: Failure: Compilation Error
    account = await _account(db, account_id)
    aid = account.id
    return {'started': True, 'ok': False, 'error': ''} if steam_rent_verify.is_running(aid) else store.credentials(account)
        mafile_raw = None
        if account.mafile_encrypted:
            from app.core.crypto import decrypt_secret
            mafile_raw = decrypt_secret(account.mafile_encrypted)
        proxy = store.proxy_of(account) or None
        steam_rent_verify.mark_running(aid)
        await db.rollback()
        spawn(steam_rent_verify.run(aid, login=login, password=password, mafile_json=mafile_raw, proxy=proxy), name=f'steam_rent_verify_{aid}')
        return {'started': True, 'ok': False, 'error': ''}
@router.post('/accounts/{account_id}/reset-now')
async def retry_account_reset(account_id: int, db: AsyncSession=Depends(get_db)) -> Dict[str, Any]:
    account = await _account(db, account_id)
    if account.status == RentAccountStatus.RENTED.value:
        raise HTTPException(status_code=409, detail=tr('Аккаунт сейчас в аренде'))
    else:
        if steam_rent_return.is_resetting(account.id):
            raise HTTPException(status_code=409, detail=tr(_BUSY))
        else:
            out, work = await steam_rent_return.queue_reset_now(db, account_id)
            if work is not None:
                spawn(work, name=f'steam_rent_reset_{account_id}')
            return out
_UNFINISHED_RESET = ('pending', 'deauth_only', 'failed')
_NOT_WAITING = tr_key('Аккаунт уже свободен — «Готово» не нужно. Новый пароль сохраните через «Изменить»')
@router.post('/accounts/{account_id}/ready')
async def account_ready(account_id: int, db: AsyncSession=Depends(get_db), body: Optional[ReadyIn]=None) -> Dict[str, Any]:
    # irreducible cflow, using cdg fallback
    # ***<module>.account_ready: Failure: Different control flow
    async with _account_lock(account_id):
        account = await _account(db, account_id)
        if account.status == RentAccountStatus.RENTED.value:
            raise HTTPException(status_code=409, detail=tr('Аккаунт сейчас в аренде'))
        else:
            if account.status == RentAccountStatus.RESETTING.value and steam_rent_return.is_resetting(account.id):
                raise HTTPException(status_code=409, detail=tr(_BUSY))
            else:
                if account.status == RentAccountStatus.FREE.value:
                    raise HTTPException(status_code=409, detail=tr(_NOT_WAITING))
                else:
                    password = ((body.password if body else '') or '').strip()
                    last_sess = (await db.execute(select(RentSession.id).where(RentSession.account_id == account.id, RentSession.reset_status.in_(_UNFINISHED_RESET)).order_by(RentSession.id.desc()).limit(1))).scalar_one_or_none()
                    needs_password = account.status != RentAccountStatus.PAUSED.value or bool(account.pending_password_encrypted) or last_sess is not None
                    if needs_password and (not password):
                        raise HTTPException(status_code=422, detail=tr('Укажите новый пароль аккаунта — тот, который сейчас стоит в Steam: его получит следующий арендатор'))
                    else:
                        moved = await store.move(db, account.id, (RentAccountStatus.NEEDS_RESET.value, RentAccountStatus.RESETTING.value, RentAccountStatus.PAUSED.value), RentAccountStatus.FREE.value)
                        if not moved and password:
                            await db.rollback()
                            raise HTTPException(status_code=409, detail=tr(_NOT_WAITING))
                        else:
                            if moved:
                                values = {'reset_attempts': 0, 'next_reset_at': None, 'last_reset_error': ''}
                                if password:
                                    values['password_encrypted'] = encrypt_secret(password) or account.password_encrypted
                                    values['pending_password_encrypted'] = None
                                    values['last_password_changed_at'] = store.utcnow()
                                await db.execute(update(RentAccount).where(RentAccount.id == account.id).values(**values))
                                if last_sess is not None:
                                    await db.execute(update(RentSession).where(RentSession.id == last_sess).values(reset_status='manual_ok'))
                            await db.commit()
                            await db.refresh(account)
                if moved:
                    _sync((await store.products_of(db, [account.id]))[account.id])
                return (await _out(db, [account]))[0]
@router.post('/accounts/{account_id}/pause')
async def account_pause(account_id: int, db: AsyncSession=Depends(get_db)) -> Dict[str, Any]:
    # irreducible cflow, using cdg fallback
    # ***<module>.account_pause: Failure: Different control flow
    async with _account_lock(account_id):
        account = await _account(db, account_id)
        if account.status == RentAccountStatus.RENTED.value:
            raise HTTPException(status_code=409, detail=tr('Аккаунт сейчас в аренде — поставить на паузу можно после неё'))
        else:
            if account.status == RentAccountStatus.RESETTING.value and steam_rent_return.is_resetting(account.id):
                raise HTTPException(status_code=409, detail=tr(_BUSY))
            else:
                moved = await store.move(db, account.id, (RentAccountStatus.FREE.value, RentAccountStatus.NEEDS_RESET.value, RentAccountStatus.RESETTING.value), RentAccountStatus.PAUSED.value)
                await db.commit()
                await db.refresh(account)
                if moved:
                    _sync((await store.products_of(db, [account.id]))[account.id])
                return (await _out(db, [account]))[0]
router.include_router(history_router)
__all__ = ['list_sessions', 'rent_stats', 'router']