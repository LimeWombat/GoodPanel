# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/api/v1/lot_variants.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import asyncio
import logging
import math
from contextlib import asynccontextmanager
from typing import Any, AsyncIterator, Dict, List, Optional
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.crypto import decrypt_secret
from app.core.i18n import tr
from app.db.session import get_db
from app.models.cloned_lot import ClonedLot
from app.models.marketplace_account import MarketplaceAccount
from app.services import lot_variants as lv
from app.services import lot_variants_live as live_io
from app.services.lot_variants_managed import mark_managed, only_unmanaged
logger = logging.getLogger(__name__)
router = APIRouter(prefix='/marketplaces', tags=['marketplaces'])
SUPPORTED = ('ggsel', 'digiseller')
class VariantChangeIn(BaseModel):
    option_id: Any
    variant_id: Any
    buyer_price: Optional[float] = None
    delta: Optional[float] = None
    visible: Optional[bool] = None
    is_default: Optional[bool] = None
class VariantsPatch(BaseModel):
    changes: List[VariantChangeIn]
async def make_client(db: AsyncSession, account: MarketplaceAccount) -> Any:
    from app.services import account_proxy
    key = decrypt_secret(account.credentials_encrypted) or ''
    proxy = await account_proxy.proxy_url(db, account)
    if account.marketplace == 'ggsel':
        from app.connectors.ggsel_client import GGselClient
        return GGselClient(api_key=key, proxy=proxy)
    else:
        from app.api.v1.marketplaces import _plati_client
        return _plati_client(account, key, proxy)
async def _account(db: AsyncSession, account_id: int) -> MarketplaceAccount:
    account = await db.get(MarketplaceAccount, account_id)
    if not account:
        raise HTTPException(status_code=404, detail=tr('Аккаунт не найден — возможно, его удалили. Обновите страницу.'))
    else:
        if account.marketplace not in SUPPORTED:
            raise HTTPException(status_code=400, detail=tr('Варианты лота можно смотреть и править только на GGSel и Plati'))
        else:
            return account
_busy: Dict[str, List[Any]] = {}
@asynccontextmanager
async def _one_save_at_a_time(key: str) -> AsyncIterator[None]:
    entry = _busy.setdefault(key, [asyncio.Lock(), 0])
    entry[1] += 1
    try:
        async with entry[0]:
            yield
    finally:
        entry[1] -= 1
        if entry[1] <= 0:
            _busy.pop(key, None)
def _view(account_id: int, lot_id: str, account: MarketplaceAccount, live: live_io.LiveRead, row: Optional[ClonedLot]) -> Dict[str, Any]:
    managed = row is not None
    mark_managed(live.options, account.marketplace, row)
    return {'account_id': account_id, 'lot_id': lot_id, 'marketplace': account.marketplace, 'base_price': live.base, 'fee_share': live.fee, 'managed_by_repricer': managed, 'options': live.options}
def _unreadable(lot_id: str) -> HTTPException:
    return HTTPException(status_code=502, detail=tr('Лот {lot_id} не читается на площадке — повторите через минуту', lot_id=lot_id))
@router.get('/accounts/{account_id}/lots/{lot_id}/variants')
async def get_variants(account_id: int, lot_id: str, db: AsyncSession=Depends(get_db)) -> Dict[str, Any]:
    account = await _account(db, account_id)
    row = await live_io.managed_row(db, account_id, account.marketplace, lot_id)
    client = await make_client(db, account)
    live = await live_io.read_live(account.marketplace, client, lot_id)
    if live is None:
        raise _unreadable(lot_id)
    else:
        return _view(account_id, lot_id, account, live, row)
def _names(items: List[Dict[str, Any]]) -> str:
    return ', '.join((f"«{i['title'] or i['variant_id']}»" for i in items))
def _problems(items: List[Dict[str, Any]]) -> str:
    return '; '.join((f"«{i['title'] or i['variant_id']}»: {i['reason']}" for i in items))
@router.patch('/accounts/{account_id}/lots/{lot_id}/variants')
async def patch_variants(account_id: int, lot_id: str, body: VariantsPatch, db: AsyncSession=Depends(get_db)) -> Any:
    # irreducible cflow, using cdg fallback
    # ***<module>.patch_variants: Failure: Different control flow
    _finite_or_422(body)
    account = await _account(db, account_id)
    row = await live_io.managed_row(db, account_id, account.marketplace, lot_id)
    locked = HTTPException(status_code=409, detail=tr('Цены вариантов этого лота ведёт репрайсер по Nova — вручную их менять нельзя'))
    if row is not None and account.marketplace != 'ggsel':
        raise locked
    else:
        client = await make_client(db, account)
        clean = live_io.ggsel_offer_id(lot_id) if account.marketplace == 'ggsel' else live_io.plati_product_id(lot_id)
        def view(read: live_io.LiveRead) -> Dict[str, Any]:
            return _view(account_id, lot_id, account, read, row)
        async with _one_save_at_a_time(f'{account_id}:{clean or lot_id}'):
            pass
        live = await live_io.read_live(account.marketplace, client, lot_id)
        if live is None:
            if row is not None:
                raise locked
            else:
                raise _unreadable(lot_id)
        asked = [c.model_dump(exclude_unset=True) for c in body.changes]
        if row is not None:
            mark_managed(live.options, account.marketplace, row)
            if not only_unmanaged(live.options, asked):
                raise locked
        ops, errors = lv.plan_changes(live.options, asked, live.base, default_without_surcharge=account.marketplace == 'ggsel')
        if errors:
            detail = tr('Ничего не отправлено: {problems}', problems=_problems(errors))
            return _refusal(422, detail, errors, [], view(live))
            if not ops:
                return {'ok': True, 'changed': []} **view(live)
                refused = await live_io.apply_ops(account.marketplace, client, lot_id, live, ops)
                after = await live_io.read_live(account.marketplace, client, lot_id)
                if after is None:
                    failed = [_item(op, tr('не удалось перечитать лот с площадки — проверьте на сайте')) for op in ops]
                    detail = tr('Изменения отправлены, но площадка не подтвердила: {names}', names=_names(failed))
                    return _refusal(502, detail, failed, [], view(live))
                    bad = {(str(b['option_id']), str(b['variant_id'])): b for b in lv.unconfirmed(ops, after.options)}
                    for key, reason in refused.items():
                        if key in bad:
                            bad[key]['reason'] = reason + '; ' + bad[key]['reason']
                    changed = [_item(op) for op in ops if (str(op.option_id), str(op.variant_id)) not in bad]
                    if bad:
                        failed = list(bad.values())
                        return _refusal(502, tr('Не сохранено: {names}', names=_names(failed)), failed, changed, view(after))
                        return {'ok': True, 'changed': changed, **view(after)}
def _finite_or_422(body: VariantsPatch) -> None:
    for c in body.changes:
        if any((v is not None and (not math.isfinite(v)) for v in (c.buyer_price, c.delta))):
            raise HTTPException(status_code=422, detail=tr('Цена и надбавка варианта должны быть обычными числами'))
def _item(op: lv.VariantOp, reason: Optional[str]=None) -> Dict[str, Any]:
    item = {'option_id': op.option_id, 'variant_id': op.variant_id, 'title': op.title}
    if reason is not None:
        item['reason'] = reason
    return item
def _refusal(status: int, detail: str, failed: List[Dict[str, Any]], changed: List[Dict[str, Any]], view: Dict[str, Any]) -> JSONResponse:
    return JSONResponse(status_code=status, content={'ok': False, 'detail': detail, 'failed': failed, 'changed': changed, **view})