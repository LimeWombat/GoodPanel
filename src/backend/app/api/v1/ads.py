# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/api/v1/ads.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

# ***<module>: Failure: Different bytecode
import gzip
import json
import logging
import time
from datetime import date
from typing import Any, Dict, List, Optional, Tuple
from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession
from app.api.v1.ads_competitor_payback import router as competitor_router
from app.connectors.ggsel_client import GGselAdsAuthError, GGselAdsRateLimited
from app.core import service_health
from app.core.i18n import tr
from app.db.session import get_db
from app.models.ads import AdsCategory
from app.services import ad_packs, ads_analytics, market_picks, supplier_modules
from app.services.ads_my_offers import AdsMyOffers, AdsPurchaseError, AdsPurchaseService, wire
from app.services.ads_stats_collector import AdsStatsCollector, default_client_factory, msk_now
from app.services.lot_visibility import owned_lots_by_platform as _lots_by_platform
logger = logging.getLogger(__name__)
router = APIRouter(prefix='/ads', tags=['ads'])
router.include_router(competitor_router)
PeriodDays = Query(7, ge=1, le=365)
TODAY_CACHE_SECONDS = 600
_today_cache: Dict[Tuple[int, date], Tuple[float, List[Dict[str, Any]]]] = {}
PICKS_CACHE_SECONDS = 300
PICKS_CACHE_MAX = 64
_picks_cache: Dict[Tuple[Any, ...], Tuple[float, Dict[str, Any]]] = {}
def _cached_picks(key: Tuple[Any, ...]) -> Optional[Dict[str, Any]]:
    hit = _picks_cache.get(key)
    return hit[1] if hit and time.time() - hit[0] < PICKS_CACHE_SECONDS else None
def _store_picks(key: Tuple[Any, ...], data: Dict[str, Any]) -> Dict[str, Any]:
    now = time.time()
    for k in [k for k, (t, _) in _picks_cache.items() if now - t >= PICKS_CACHE_SECONDS]:
        _picks_cache.pop(k, None)
    if len(_picks_cache) >= PICKS_CACHE_MAX:
        _picks_cache.pop(min(_picks_cache, key=lambda k: _picks_cache[k][0]), None)
    _picks_cache[key] = (now, data)
    return data
class CategoryPatch(BaseModel):
    watched: bool
@router.get('/collector/status')
async def collector_status() -> Dict[str, Any]:
    return await AdsStatsCollector.status()
@router.get('/collectors')
async def collectors_status() -> Dict[str, Any]:
    if not supplier_modules.available():
        demand = {'running': False, 'last_snapshot_at': None, 'age_hours': None, 'late': True, 'items': 0, 'last_status': None, 'last_error': None}
    else:
        from app.services.catalog_demand_service import CatalogDemandCollector
        demand = await CatalogDemandCollector.status()
    return {'ads': await AdsStatsCollector.status(), 'catalog_demand': demand}
@router.get('/categories')
@PeriodDays
async def list_categories(days: int, q: Optional[str]=None, watched_only: bool=False, amount: Optional[float]=Query(None, gt=0, le=1000000), limit: int=Query(50, ge=1, le=200), offset: int=Query(0, ge=0), db: AsyncSession=Depends(get_db)) -> Dict[str, Any]:
    return await ads_analytics.categories_overview(db, days=days, q=q, watched_only=watched_only, limit=limit, offset=offset, amount=amount)
@router.get('/market-picks')
@PeriodDays
async def get_market_picks(days: int, amount: Optional[float]=Query(None, gt=0, le=1000000), min_sold: int=Query(market_picks.MIN_SOLD, ge=0, le=100000), db: AsyncSession=Depends(get_db)) -> Dict[str, Any]:
    offers = AdsMyOffers.cached()
    AdsMyOffers.warm(days=30)
    key = ('picks', days, amount, min_sold, offers['loaded_at'] if offers else None)
    hit = _cached_picks(key)
    if hit is not None:
        return hit
    else:
        lots = (await _lots_by_platform(db)).get('ggsel', [])
        own_categories = {int(o['category']['id']) for o in offers['items'] if o['category'].get('id')} if offers else None
        out = await market_picks.build_picks(db, lots, days=days, amount=amount, min_sold=min_sold, own_category_ids=own_categories)
        return _store_picks(key, out)
@router.get('/market-link')
async def get_market_link(db: AsyncSession=Depends(get_db)) -> Dict[str, Any]:
    return await market_picks.link_overview(db)
@router.patch('/categories/{category_id}')
async def update_category(category_id: int, body: CategoryPatch, db: AsyncSession=Depends(get_db)) -> Dict[str, Any]:
    cat = await db.get(AdsCategory, category_id)
    if cat is None:
        raise HTTPException(status_code=404, detail=tr('Категория не найдена'))
    else:
        cat.watched = body.watched
        await db.commit()
        return {'id': cat.id, 'watched': cat.watched}
@router.post('/categories/discover')
async def discover_categories(q: str=Query(..., min_length=2, max_length=100), db: AsyncSession=Depends(get_db)) -> List[Dict[str, Any]]:
    # ***<module>.discover_categories: Failure: Different control flow
    client = await default_client_factory()
    if client is None:
        raise HTTPException(status_code=409, detail=tr('Для рекламы GGSel нужен cookie кабинета продавца: Аккаунты → GGSel → настройки аккаунта'))
    else:
        try:
            res = await client.ads_list_categories(msk_now().date(), page=1, rows=100, q=q.strip())
        except Exception as e:
            pass
        cats = [c for c in res['data'] if c.get('id')]
        await AdsStatsCollector._upsert_categories(db, cats)
        await db.commit()
        watched = {c.id: c.watched for c in [await db.get(AdsCategory, int(x['id'])) for x in cats] if c}
        return [{'id': int(c['id']), 'full_title': c.get('full_category_title') or '', 'watched': watched.get(int(c['id']), False)} for c in cats]
@router.get('/categories/{category_id}/stats')
async def category_stats(category_id: int, days: int=Query(30, ge=1, le=365), db: AsyncSession=Depends(get_db)) -> Dict[str, Any]:
    res = await ads_analytics.category_stats(db, category_id, days=days)
    if res is None:
        raise HTTPException(status_code=404, detail=tr('Категория не найдена'))
    else:
        return res
@router.get('/categories/{category_id}/today')
async def category_today(category_id: int) -> Dict[str, Any]:
    today = msk_now().date()
    key = (category_id, today)
    hit = _today_cache.get(key)
    if hit and time.time() - hit[0] < TODAY_CACHE_SECONDS:
        fetched_at, rows = hit
    else:
        client = await default_client_factory()
        if client is None:
            raise HTTPException(status_code=409, detail=tr('Для рекламы GGSel нужен cookie кабинета продавца: Аккаунты → GGSel → настройки аккаунта'))
        else:
            try:
                rows = await AdsStatsCollector.fetch_bids(client, category_id, today)
            except Exception as e:
                raise HTTPException(status_code=502, detail=f'GGsel: {service_health.mask_secrets(e)[:200]}')
            fetched_at = time.time()
            _today_cache[key] = (fetched_at, rows)
    sums = [float(r['sum']) for r in rows]
    return {'date': today.isoformat(), 'fetched_at': fetched_at, 'bids': [{'position': r['position'], 'offer_id': r['offer_id'], 'offer_title': r['offer_title'], 'seller_name': r['seller_name'], 'sum': ads_analytics.r2(float(r['sum'])), 'is_own': r['is_own']} for r in rows], 'price': {str(n): ads_analytics.price_to_take(sums, n) for n in ads_analytics.TOP_PLACES}}
@router.get('/categories/{category_id}/days/{ad_date}')
async def category_day(category_id: int, ad_date: date, db: AsyncSession=Depends(get_db)) -> List[Dict[str, Any]]:
    return await ads_analytics.category_day(db, category_id, ad_date)
class PurchaseItem(BaseModel):
    offer_id: int
    daily_sum: float = Field(..., gt=0)
class PurchasePreviewIn(BaseModel):
    items: List[PurchaseItem]
    date_from: date
    date_to: date
class PurchaseIn(PurchasePreviewIn):
    expected_total: float
    idempotency_key: str
def _items(body: PurchasePreviewIn) -> List[Dict[str, Any]]:
    return [i.model_dump() for i in body.items]
COOKIE_HINT = tr('Сессия GGsel истекла: вставьте заново все cookie seller.ggsel.com в «Аккаунты» → GGsel')
def _gzip_json(request: Request, payload: Dict[str, Any]) -> Response:
    body = json.dumps(payload, ensure_ascii=False, separators=(',', ':')).encode()
    if len(body) > 1024 and 'gzip' in request.headers.get('accept-encoding', ''):
        return Response(gzip.compress(body, compresslevel=5), media_type='application/json', headers={'Content-Encoding': 'gzip', 'Vary': 'Accept-Encoding'})
    else:
        return Response(body, media_type='application/json')
@router.get('/my-offers')
async def my_offers(request: Request, days: int=Query(30, ge=1, le=365), refresh: bool=False, wait: bool=True, db: AsyncSession=Depends(get_db)) -> Response:
    # irreducible cflow, using cdg fallback
    # ***<module>.my_offers: Failure: Compilation Error
    if refresh and wait:
        data = await AdsMyOffers.load(db, days=days, refresh=True)
        refreshing = False
    else:
        data, refreshing = await AdsMyOffers.serve(days=days, force=refresh)
    if data is None:
        return _gzip_json(request, {'loading': True, 'refreshing': True})
        error = AdsMyOffers._last_error
        return _gzip_json(request, {**wire(data), 'refreshing': refreshing, 'refresh_error': service_health.mask_secrets(error)[:300] if error and (not refreshing) else None})
            except AdsPurchaseError as e:
                    raise HTTPException(status_code=409, detail=str(e))
                except GGselAdsAuthError as e:
                        raise HTTPException(status_code=409, detail=f'{e}. {COOKIE_HINT}')
                    except GGselAdsRateLimited as e:
                            raise HTTPException(status_code=503, detail=tr('{e}. Попробуйте через несколько минут.', e=e))
                        except Exception as e:
                                raise HTTPException(status_code=502, detail=f'GGsel: {service_health.mask_secrets(e)[:200]}')
@router.post('/purchase/preview')
async def purchase_preview(body: PurchasePreviewIn, db: AsyncSession=Depends(get_db)) -> Dict[str, Any]:
    # irreducible cflow, using cdg fallback
    try:
        return await AdsPurchaseService.preview(db, _items(body), body.date_from, body.date_to)
    except AdsPurchaseError as e:
        raise HTTPException(status_code=400, detail=str(e))
@router.post('/purchase')
async def purchase(body: PurchaseIn, db: AsyncSession=Depends(get_db)) -> Dict[str, Any]:
    # irreducible cflow, using cdg fallback
    try:
        return await AdsPurchaseService.purchase(db, _items(body), body.date_from, body.date_to, body.expected_total, body.idempotency_key)
    except AdsPurchaseError as e:
        raise HTTPException(status_code=400, detail=str(e))
@router.get('/purchases')
async def purchases(limit: int=Query(100, ge=1, le=500), db: AsyncSession=Depends(get_db)) -> List[Dict[str, Any]]:
    return await AdsPurchaseService.history(db, limit=limit)
class PackRowIn(BaseModel):
    offer_id: int
    daily_sum: float = Field(gt=0)
    place: Optional[int] = Field(None, ge=1, le=10)
    title: str = ''
    category: Optional[Dict[str, Any]] = None
class PackTemplateIn(BaseModel):
    name: str = Field(min_length=1, max_length=ad_packs.TEMPLATE_NAME_MAX)
    rows: List[PackRowIn] = Field(max_length=ad_packs.MAX_ITEMS)
async def _pack_inputs(db: AsyncSession) -> Tuple[Optional[Dict[str, Any]], List[Any]]:
    # ***<module>._pack_inputs: Failure: Different bytecode
    offers = AdsMyOffers.cached()
    AdsMyOffers.warm(days=30) if offers is None else (offers, (await _lots_by_platform(db)).get('ggsel', []))
@router.get('/packs')
async def get_packs(days: int=Query(7, ge=1, le=10), amount: Optional[float]=Query(None, gt=0, le=1000000), db: AsyncSession=Depends(get_db)) -> Dict[str, Any]:
    # ***<module>.get_packs: Failure: Compilation Error
    cached = AdsMyOffers.cached()
    key = ('packs', days, amount, cached['loaded_at'] if cached else None)
    hit = _cached_picks(key) if cached else None
    if hit is not None:
        return hit
    else:
        offers, lots = await _pack_inputs(db)
        return {'loading': True} if offers is None else await ad_packs.build_packs(db, offers['items'], lots, days=days, amount=amount)
            out['balance'] = offers.get('balance')
            out['loading'] = False
            return _store_picks(key, out)
@router.get('/packs/templates')
async def list_pack_templates(db: AsyncSession=Depends(get_db)) -> List[Dict[str, Any]]:
    return await ad_packs.list_templates(db)
@router.post('/packs/templates')
async def create_pack_template(body: PackTemplateIn, db: AsyncSession=Depends(get_db)) -> Dict[str, Any]:
    # irreducible cflow, using cdg fallback
    try:
        return await ad_packs.save_template(db, body.name, [r.model_dump() for r in body.rows])
    except ad_packs.PackTemplateError as e:
        raise HTTPException(status_code=400, detail=str(e))
@router.put('/packs/templates/{template_id}')
async def update_pack_template(template_id: int, body: PackTemplateIn, db: AsyncSession=Depends(get_db)) -> Dict[str, Any]:
    # irreducible cflow, using cdg fallback
    try:
        return await ad_packs.save_template(db, body.name, [r.model_dump() for r in body.rows], template_id)
    except ad_packs.PackTemplateError as e:
        raise HTTPException(status_code=400, detail=str(e))
@router.delete('/packs/templates/{template_id}')
async def delete_pack_template(template_id: int, db: AsyncSession=Depends(get_db)) -> Dict[str, Any]:
    # irreducible cflow, using cdg fallback
    # ***<module>.delete_pack_template: Failure: Different control flow
    try:
        await ad_packs.delete_template(db, template_id)
        return {'ok': True}
    except ad_packs.PackTemplateError as e:
        raise HTTPException(status_code=404, detail=str(e))
@router.get('/packs/templates/{template_id}')
async def open_pack_template(template_id: int, db: AsyncSession=Depends(get_db)) -> Dict[str, Any]:
    offers, lots = await _pack_inputs(db)
    if offers is None:
        return {'loading': True}
    else:
        try:
            out = await ad_packs.open_template(db, template_id, offers['items'], lots)
        except ad_packs.PackTemplateError as e:
            raise HTTPException(status_code=404, detail=str(e))
        out['loading'] = False
        return out