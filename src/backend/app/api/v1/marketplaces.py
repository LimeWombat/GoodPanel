# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/api/v1/marketplaces.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

global _funpay_cache_timestamp
global _funpay_nodes_cache
import asyncio
import logging
import re
import time
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from curl_cffi import requests as curl_requests
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import delete, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from app.api.deps import get_current_active_user
from app.api.v1.ggsel_webhook import router as ggsel_webhook_router
from app.constants import FunPayNodes
from app.core import service_health
from app.core.background import spawn
from app.core.crypto import decrypt_secret, encrypt_secret
from app.core.i18n import owner_lang, tr, use_lang
from app.core.search_text import Matcher
from app.db.archive_scope import archive_scope
from app.db.session import get_db
from app.models.chat import ChatConversation, ChatMessage
from app.models.finance_operation import FinanceOperation
from app.models.marketplace_account import MarketplaceAccount
from app.models.order import Order
from app.models.proxy import Proxy
from app.models.review import Review
from app.models.user import User
from app.schemas.marketplace import LotBatchAction, LotCreate, LotUpdate, MarketplaceAccountCreate, MarketplaceAccountOut, MarketplaceAccountUpdate, ProxyCreate, ProxyOut, ProxyUpdate
from app.services import category_search, funnel_steps, funpay_auth_alert, lot_edit_errors, lot_mirror, supplier_modules
from app.services.lot_supply_view import _attach_delivery, _attach_supply
from app.services.lot_supply_view import _delivery_mode
logger = logging.getLogger(__name__)
def merge_ggsel_cookies(current_credentials: str, cookies: str) -> str:
    import json
    from app.connectors.ggsel_client import GGselClient
    from app.services.ggsel_session_keeper import build_cookie_header, parse_cookie_header
    cookies = cookies.strip()
    if cookies.lower().startswith('cookie:'):
        cookies = cookies[7:].strip()
    if '=' not in cookies:
        cookies = f'ACCESS_TOKEN={cookies}'
    old = GGselClient(api_key=current_credentials or '')
    jar = parse_cookie_header(old.cookies)
    for name, value in parse_cookie_header(cookies).items():
        prefix = f'{name}='
        jar[name] = value[len(prefix):] if value.startswith(prefix) else value
    data = {'api_key': old.api_key, 'cookies': build_cookie_header(jar)}
    if old.seller_id:
        data['seller_id'] = old.seller_id
    login = _stored_panel_login(current_credentials)
    if login:
        data['panel_login'] = login
    return json.dumps(data, ensure_ascii=False)
def _stored_panel_login(current_credentials: str) -> dict:
    import json
    try:
        parsed = json.loads(current_credentials or '')
    except ValueError:
        return {}
    login = parsed.get('panel_login') if isinstance(parsed, dict) else None
    return dict(login) if isinstance(login, dict) else {}
def merge_ggsel_login(current_credentials: str, login: dict) -> str:
    import json
    from app.connectors.ggsel_client import GGselClient
    try:
        parsed = json.loads(current_credentials or '')
    except ValueError:
        parsed = None
    if isinstance(parsed, dict):
        data = parsed
    else:
        old = GGselClient(api_key=current_credentials or '')
        data = {'api_key': old.api_key}
    merged = _stored_panel_login(current_credentials)
    for key in ['email', 'password', 'mail_password', 'mail_login', 'totp_secret']:
        value = str(login.get(key) or '').strip()
        if value:
            merged[key] = value
    data['panel_login'] = merged
    return json.dumps(data, ensure_ascii=False)
router = APIRouter(prefix='/marketplaces', tags=['marketplaces'])
@router.get('/proxies', response_model=List[ProxyOut])
async def list_proxies(db: AsyncSession=Depends(get_db)):
    result = await db.execute(select(Proxy).order_by(Proxy.id.desc()))
    return result.scalars().all()
@router.post('/proxies', response_model=ProxyOut)
async def create_proxy(proxy_in: ProxyCreate, db: AsyncSession=Depends(get_db), current_user: User=Depends(get_current_active_user)):
    pw_enc = encrypt_secret(proxy_in.password) if proxy_in.password else None
    proxy = Proxy(name=proxy_in.name, protocol=proxy_in.protocol, host=proxy_in.host, port=proxy_in.port, username=proxy_in.username, password_encrypted=pw_enc, is_active=True)
    db.add(proxy)
    await db.commit()
    await db.refresh(proxy)
    return proxy
@router.patch('/proxies/{proxy_id}', response_model=ProxyOut)
async def update_proxy(proxy_id: int, proxy_in: ProxyUpdate, db: AsyncSession=Depends(get_db), current_user: User=Depends(get_current_active_user)):
    proxy = await db.get(Proxy, proxy_id)
    if not proxy:
        raise HTTPException(status_code=404, detail=tr('Прокси не найден — обновите страницу.'))
    else:
        for field in ['name', 'protocol', 'host', 'port', 'username']:
            value = getattr(proxy_in, field)
            if value is not None:
                setattr(proxy, field, value)
        if proxy_in.password:
            proxy.password_encrypted = encrypt_secret(proxy_in.password)
        proxy.latency_ms = None
        proxy.last_checked_at = None
        proxy.error_message = None
        await db.commit()
        await db.refresh(proxy)
        return proxy
@router.delete('/proxies/{proxy_id}')
async def delete_proxy(proxy_id: int, db: AsyncSession=Depends(get_db), current_user: User=Depends(get_current_active_user)):
    proxy = await db.get(Proxy, proxy_id)
    if not proxy:
        raise HTTPException(status_code=404, detail=tr('Прокси не найден — обновите страницу.'))
    else:
        linked = (await db.execute(select(MarketplaceAccount).where(MarketplaceAccount.proxy_id == proxy_id))).scalars().all()
        for account in linked:
            account.proxy_id = None
        await db.delete(proxy)
        await db.commit()
        return {'status': 'ok', 'unlinked_accounts': len(linked)}
PROXY_CHECK_TIMEOUT = 20
@router.post('/proxies/{proxy_id}/test')
async def test_proxy(proxy_id: int, db: AsyncSession=Depends(get_db)):
    # irreducible cflow, using cdg fallback
    # ***<module>.test_proxy: Failure: Compilation Error
    proxy = await db.get(Proxy, proxy_id)
    if not proxy:
        raise HTTPException(status_code=404, detail=tr('Прокси не найден — обновите страницу.'))
    else:
        from app.services.account_proxy import format_proxy
        proxy_url = format_proxy(proxy)
        proxies = {'http': proxy_url, 'https': proxy_url}
        start_time = time.time()
        async with curl_requests.AsyncSession(impersonate='chrome120', proxies=proxies, timeout=PROXY_CHECK_TIMEOUT) as client:
            ip_resp = await client.get('https://api.ipify.org?format=json')
            latency = (time.time() - start_time) * 1000
            ip = ip_resp.json().get('ip')
            site_resp = await client.get('https://funpay.com/')
        proxy.latency_ms = round(latency, 1)
        proxy.last_checked_at = time.strftime('%Y-%m-%d %H:%M:%S')
        proxy.error_message = None
        await db.commit()
        return {'status': 'ok', 'latency_ms': proxy.latency_ms, 'ip': ip, 'funpay_status': site_resp.status_code}
            except Exception as e:
                    message = tr('Прокси не отвечает за 20 секунд или отказал в соединении. Проверьте адрес, порт, логин и пароль.')
                    logger.info('proxy %s check failed: %s', proxy_id, type(e).__name__)
                    proxy.error_message = message
                    proxy.last_checked_at = time.strftime('%Y-%m-%d %H:%M:%S')
                    await db.commit()
                    return {'status': 'error', 'error': message}
from app.services.account_sync_service import AccountSyncService
@router.get('/accounts', response_model=List[MarketplaceAccountOut])
async def list_accounts(db: AsyncSession=Depends(get_db)):
    result = await db.execute(select(MarketplaceAccount).order_by(MarketplaceAccount.id.desc()))
    return result.scalars().all()
async def _find_archived_account(db: AsyncSession, acc_in: MarketplaceAccountCreate) -> Optional[MarketplaceAccount]:
    # ***<module>._find_archived_account: Failure: Different control flow
    token = archive_scope.set('archived')
    try:
        rows = (await db.execute(select(MarketplaceAccount).where(MarketplaceAccount.marketplace == acc_in.marketplace).order_by(MarketplaceAccount.id.desc()))).scalars().all()
    except:
        pass
    archive_scope.reset(token)
    key = (acc_in.credentials_raw or '').strip()
    for row in rows:
        old = decrypt_secret(row.credentials_encrypted)
        if key and old and (old.strip() == key):
                    return row
    seller = (acc_in.seller_id or '').strip()
    if seller:
        for row in rows:
            if (row.seller_id or '').strip() == seller:
                return row
    return None
@router.post('/accounts', response_model=MarketplaceAccountOut)
async def create_account(acc_in: MarketplaceAccountCreate, db: AsyncSession=Depends(get_db), current_user: User=Depends(get_current_active_user)):
    if acc_in.marketplace == 'digiseller':
        acc_in.seller_id = (acc_in.seller_id or '').strip()
        if not acc_in.seller_id.isdigit():
            raise HTTPException(status_code=400, detail=tr('Для Plati нужен числовой Seller ID из my.digiseller.com'))
    stmt = select(MarketplaceAccount).where(MarketplaceAccount.marketplace == acc_in.marketplace)
    res = await db.execute(stmt)
    existing_accounts = res.scalars().all()
    for existing in existing_accounts:
        existing_key = decrypt_secret(existing.credentials_encrypted)
        if existing_key and acc_in.credentials_raw and (existing_key.strip() == acc_in.credentials_raw.strip()):
                    logger.info(f'Account already exists (#{existing.id}), syncing instead of duplicating')
                    if acc_in.seller_id:
                        existing.seller_id = acc_in.seller_id
                    if acc_in.proxy_id is not None:
                        existing.proxy_id = acc_in.proxy_id
                    try:
                        await asyncio.wait_for(AccountSyncService.sync_account(db, existing.id, quick_mode=True), timeout=8.0)
                    except Exception as e:
                        logger.warning(f'Existing account re-sync note: {e}')
                    await db.refresh(existing)
                    return existing
    archived = await _find_archived_account(db, acc_in)
    if archived is not None:
        logger.info(f'Archived account #{archived.id} reconnected')
        archived.deleted_at = None
        archived.is_active = acc_in.is_active
        archived.status_message = None
        archived.credentials_encrypted = encrypt_secret(acc_in.credentials_raw)
        if acc_in.seller_id:
            archived.seller_id = acc_in.seller_id
        archived.proxy_id = acc_in.proxy_id
        archived.auto_raise_lots = acc_in.auto_raise_lots
        archived.auto_delivery_enabled = acc_in.auto_delivery_enabled
        archived.auto_response_enabled = acc_in.auto_response_enabled
        await db.commit()
        await db.refresh(archived)
        await funpay_auth_alert.clear_account(archived.id, marketplace=archived.marketplace)
        spawn(AccountSyncService._background_deep_sync(archived.id), name=f'account-deep-sync-{archived.id}')
        return archived
    else:
        encrypted_creds = encrypt_secret(acc_in.credentials_raw)
        account_name = acc_in.name if acc_in.name and acc_in.name not in ('FunPay Магазин', tr('FunPay Магазин')) else tr('{marketplace} Магазин', marketplace=acc_in.marketplace.capitalize())
        account = MarketplaceAccount(marketplace=acc_in.marketplace, name=account_name, seller_id=acc_in.seller_id, proxy_id=acc_in.proxy_id, credentials_encrypted=encrypted_creds, is_active=acc_in.is_active, auto_raise_lots=acc_in.auto_raise_lots, auto_delivery_enabled=acc_in.auto_delivery_enabled, auto_response_enabled=acc_in.auto_response_enabled)
        db.add(account)
        await db.commit()
        await db.refresh(account)
        funnel_steps.report('marketplace_connected')
        try:
            await asyncio.wait_for(AccountSyncService.sync_account(db, account.id, quick_mode=True), timeout=8.0)
            await db.refresh(account)
        except asyncio.TimeoutError:
            logger.warning(f'Initial sync for account #{account.id} took > 8s, completing in background')
            account.status_message = tr('Подключен • Синхронизация в фоне')
            await db.commit()
            await db.refresh(account)
            spawn(AccountSyncService._background_deep_sync(account.id), name=f'account-deep-sync-{account.id}')
        except Exception as e:
            logger.warning(f'Initial sync failed on account creation: {e}')
        return account
@router.patch('/accounts/{account_id}', response_model=MarketplaceAccountOut)
async def update_account_endpoint(account_id: int, acc_in: MarketplaceAccountUpdate, db: AsyncSession=Depends(get_db), current_user: User=Depends(get_current_active_user)):
    # ***<module>.update_account_endpoint: Failure: Different control flow
    account = await db.get(MarketplaceAccount, account_id)
    if not account:
        raise HTTPException(status_code=404, detail=tr('Аккаунт не найден — возможно, его удалили. Обновите страницу.'))
    else:
        old_seller_id = account.seller_id
        if acc_in.name is not None:
            account.name = acc_in.name
        if acc_in.seller_id is not None:
            new_seller_id = acc_in.seller_id.strip() if acc_in.seller_id else None
            if account.marketplace == 'digiseller' and new_seller_id != (account.seller_id or None):
                from app.services.onboarding import check_marketplace
                key = (acc_in.credentials_raw or '').strip() or decrypt_secret(account.credentials_encrypted) or ''
                checked = await check_marketplace('digiseller', key, new_seller_id or '')
                if not checked.get('ok'):
                    raise HTTPException(status_code=400, detail=checked.get('message') or tr('Seller ID Plati не подошёл'))
            account.seller_id = new_seller_id
        if acc_in.proxy_id is not None:
            account.proxy_id = acc_in.proxy_id if acc_in.proxy_id > 0 else None
        if acc_in.is_active is not None:
            account.is_active = acc_in.is_active
        if acc_in.auto_raise_lots is not None:
            account.auto_raise_lots = acc_in.auto_raise_lots
        if acc_in.auto_delivery_enabled is not None:
            account.auto_delivery_enabled = acc_in.auto_delivery_enabled
        if acc_in.auto_response_enabled is not None:
            account.auto_response_enabled = acc_in.auto_response_enabled
        if acc_in.credentials_raw:
            account.credentials_encrypted = encrypt_secret(acc_in.credentials_raw.strip())
        if acc_in.ggsel_cookies and acc_in.ggsel_cookies.strip():
                if account.marketplace != 'ggsel':
                    raise HTTPException(status_code=400, detail=tr('Cookie сессии поддерживается только для GGsel'))
                else:
                    current = decrypt_secret(account.credentials_encrypted) if account.credentials_encrypted else ''
                    account.credentials_encrypted = encrypt_secret(merge_ggsel_cookies(current or '', acc_in.ggsel_cookies))
                    from app.services.ads_stats_collector import AdsStatsCollector
                    AdsStatsCollector.wake()
        if acc_in.ggsel_login and any((str(v or '').strip() for v in acc_in.ggsel_login.model_dump().values())):
                if account.marketplace != 'ggsel':
                    raise HTTPException(status_code=400, detail=tr('Автовход поддерживается только для GGsel'))
                else:
                    if str(acc_in.ggsel_login.totp_secret or '').strip():
                        from app.services import ggsel_auto_login
                        try:
                            ggsel_auto_login.totp_key(acc_in.ggsel_login.totp_secret or '')
                        except ggsel_auto_login.LoginError as e:
                            raise HTTPException(status_code=400, detail=str(e)) from e
                    current = decrypt_secret(account.credentials_encrypted) if account.credentials_encrypted else ''
                    account.credentials_encrypted = encrypt_secret(merge_ggsel_login(current or '', acc_in.ggsel_login.model_dump()))
        if acc_in.plati_cookies and acc_in.plati_cookies.strip():
                if account.marketplace != 'digiseller':
                    raise HTTPException(status_code=400, detail=tr('Cookie сессии поддерживаются только для Plati (Digiseller)'))
                else:
                    from app.services.plati_session_keeper import merge_plati_cookies
                    current = decrypt_secret(account.credentials_encrypted) if account.credentials_encrypted else ''
                    account.credentials_encrypted = encrypt_secret(merge_plati_cookies(current or '', acc_in.plati_cookies))
        if acc_in.plati_login and any((str(v or '').strip() for v in acc_in.plati_login.model_dump().values())):
                if account.marketplace != 'digiseller':
                    raise HTTPException(status_code=400, detail=tr('Автовход поддерживается только для Plati (Digiseller)'))
                else:
                    from app.services.plati_session_keeper import merge_plati_login
                    current = decrypt_secret(account.credentials_encrypted) if account.credentials_encrypted else ''
                    account.credentials_encrypted = encrypt_secret(merge_plati_login(current or '', acc_in.plati_login.model_dump()))
        await db.commit()
        if acc_in.is_active is False:
            await funpay_auth_alert.clear_account(account.id, marketplace=account.marketplace)
        if acc_in.ggsel_login and account.marketplace == 'ggsel':
                from app.services.ggsel_session_keeper import GGselSessionKeeper
                spawn(GGselSessionKeeper.refresh_now(force=True), name='ggsel-session-after-login-save')
        if acc_in.plati_login and account.marketplace == 'digiseller':
                from app.services.plati_session_keeper import PlatiSessionKeeper
                spawn(PlatiSessionKeeper.refresh_now(force=True), name='plati-session-after-login-save')
        await db.refresh(account)
        if acc_in.credentials_raw or (acc_in.seller_id is not None and account.seller_id != old_seller_id):
            try:
                await AccountSyncService.sync_account(db, account.id, quick_mode=True)
                await db.refresh(account)
            except Exception as e:
                logger.warning(f'Re-sync failed on account update: {e}')
            return account
@router.post('/accounts/{account_id}/import-browser-cookies')
async def import_browser_cookies_endpoint(account_id: int, db: AsyncSession=Depends(get_db), current_user: User=Depends(get_current_active_user)):
    account = await db.get(MarketplaceAccount, account_id)
    if not account:
        raise HTTPException(status_code=404, detail=tr('Аккаунт не найден'))
    else:
        if account.marketplace != 'digiseller':
            raise HTTPException(status_code=400, detail=tr('Импорт кук из браузера доступен для Plati (Digiseller)'))
        else:
            from app.services.browser.chrome_cdp_manager import ChromeCDPManager
            from app.services.plati_session_keeper import merge_plati_cookies
            res = await ChromeCDPManager.inspect_digiseller_tab(port=9222, auto_launch=True)
            if res.get('status') != 'ok' or not res.get('cookies'):
                return {'status': res.get('status', 'error'), 'message': res.get('message', tr('Не удалось извлечь куки из браузера'))}
            else:
                cookies = str(res['cookies'])
                current = decrypt_secret(account.credentials_encrypted) if account.credentials_encrypted else ''
                account.credentials_encrypted = encrypt_secret(merge_plati_cookies(current or '', cookies))
                await db.commit()
                await db.refresh(account)
                service_health.record_ok('plati_session', note=tr('куки импортированы из Chrome'))
                return {'status': 'ok', 'message': tr('Куки сессии Digiseller успешно импортированы из открытого Chrome и сохранены!')}
@router.post('/accounts/{account_id}/test-session')
async def test_session_endpoint(account_id: int, db: AsyncSession=Depends(get_db), current_user: User=Depends(get_current_active_user)):
    account = await db.get(MarketplaceAccount, account_id)
    if not account:
        raise HTTPException(status_code=404, detail=tr('Аккаунт не найден'))
    else:
        raw = decrypt_secret(account.credentials_encrypted) if account.credentials_encrypted else ''
        if account.marketplace == 'digiseller':
            from app.services.plati_session_keeper import PlatiSessionKeeper, parse_plati_credentials
            data = parse_plati_credentials(raw)
            cookies = str(data.get('cookies') or '').strip()
            if not cookies:
                return {'status': 'no_cookies', 'is_alive': False, 'message': tr('Куки my.digiseller.com ещё не сохранены')}
            else:
                alive = await PlatiSessionKeeper.is_session_alive(cookies)
                return {'status': 'ok' if alive else 'expired', 'is_alive': alive, 'message': tr('Сессия my.digiseller.com активна') if alive else tr('Сессия my.digiseller.com устарела или недействительна')}
        else:
            return {'status': 'unsupported', 'is_alive': True, 'message': tr('Проверка сессии не требуется для этой площадки')}
@router.post('/accounts/{account_id}/sync')
async def sync_account_endpoint(account_id: int, db: AsyncSession=Depends(get_db)):
    res = await AccountSyncService.sync_account(db, account_id, quick_mode=False)
    account = await db.get(MarketplaceAccount, account_id)
    return {'status': 'ok', 'sync_result': res, 'account': account}
@router.post('/sync-all')
async def sync_all_accounts_endpoint():
    results = await AccountSyncService.sync_all_active_accounts()
    return {'status': 'ok', 'results': results}
GGSEL_MAX_PAGES = 100
def _ggsel_offer_to_lot(off: Dict[str, Any]) -> Dict[str, Any]:
    # ***<module>._ggsel_offer_to_lot: Failure detected at line number 359 and instruction offset 294: Different bytecode
    off_id = str(off.get('id') or off.get('offer_id') or '')
    cat_raw = off.get('category')
    if isinstance(cat_raw, dict):
        cat_str = cat_raw.get('title') or cat_raw.get('tree') or tr('GGsel Товары')
    else:
        cat_str = str(off.get('category_name') or cat_raw or tr('GGsel Товары'))
    title_str = off.get('title_ru') or off.get('title_en') or off.get('name') or off.get('title') or f'GGsel Offer #{off_id}'
    raw_status = str(off.get('status') or off.get('state') or 'draft').lower()
    return {'id': off_id, 'lot_id': off_id, 'node_id': str(off.get('category_id') or ''), 'title': title_str, 'description': off.get('description', ''), 'price': float(off.get('price') or 0.0), 'raw_price': f"{off.get('currency', 'RUB')} {off.get('currency', 'RUB')}", 'currency': off.get('currency', 'RUB'), 'category': cat_str, 'auto_delivery': off.get('is_autoselling') is True, 'is_active': raw_status == 'active', 'status': raw_status, 'marketplace_status': raw_status}
def _ggsel_page_totals(pagination: Dict[str, Any], n_offers: int, page: int, limit: int) -> tuple[Optional[int], int]:
    raw_total = pagination.get('total_count')
    total = raw_total if isinstance(raw_total, int) and (not isinstance(raw_total, bool)) else None
    has_next = pagination.get('has_next_page')
    seen = (page - 1) * limit + n_offers
    if has_next is True:
        total = None
        pages = page + 1
    else:
        if has_next is False:
            pages = page
            total = seen
        else:
            pages = int(pagination.get('total_pages') or 0) or (page if n_offers < limit else page + 1)
    if total is not None and total < seen:
            total = None
    if total is not None and limit > 0:
            pages = max(pages, (total + limit - 1) // limit)
    return (total, max(1, pages))
def _summarize_lots(lots: List[Dict[str, Any]], auto_ids: set[str]) -> Dict[str, Any]:
    active = sum((1 for lot in lots if lot.get('is_active')))
    return {'total': len(lots), 'active': active, 'inactive': len(lots) - active, 'categories': len({str(lot.get('category') or '') for lot in lots}), 'auto_delivery': sum((1 for lot in lots if lot.get('auto_delivery') is True or str(lot.get('id') or '') in auto_ids))}
def _filter_lots(lots: List[Dict[str, Any]], search: Optional[str]=None, category: Optional[str]=None, status: Optional[str]=None, sort: Optional[str]=None) -> List[Dict[str, Any]]:
    # ***<module>._filter_lots: Failure: Different control flow
    out = lots
    q = (search or '').strip()
    if q:
        match = Matcher(q)
        out = [lot for lot in out if match(lot.get('title'), lot.get('category')) or q.lower() == str(lot.get('id') or lot.get('lot_id') or '')]
    if category and category != 'all':
            c = category.lower()
            out = [lot for lot in out if c in str(lot.get('category') or '').lower()]
    if status and status != 'all':
            if status == 'inactive':
                out = [lot for lot in out if not lot.get('is_active')]
            else:
                out = [lot for lot in out if str(lot.get('status') or '') == status]
    if sort == 'old':
        out = list(reversed(out))
        return out
    else:
        if sort in ['price_asc', 'price_desc']:
            out = sorted(out, key=lambda lot: float(lot.get('price') or 0), reverse=sort == 'price_desc')
            return out
        else:
            if sort == 'title':
                out = sorted(out, key=lambda lot: str(lot.get('title') or '').lower())
            return out
_LOTS_SUMMARY_TTL = 120.0
_lots_summary_cache: Dict[int, tuple[float, Dict[str, Any]]] = {}
def _forget_lots_summary(account_id: int) -> None:
    from app.services import lot_mirror
    _lots_summary_cache.pop(account_id, None)
    lot_mirror.schedule_refresh(account_id, delay=8.0, force=True)
async def _supplier_lot_ids(db: AsyncSession, account_id: int) -> set[str]:
    from app.models.cloned_lot import ClonedLot
    rows = await db.execute(select(ClonedLot.target_lot_id).where(ClonedLot.target_account_id == account_id))
    ids = set()
    for tid in rows.scalars().all():
        t = str(tid or '').strip()
        if not t:
            continue
        else:
            ids.add(t)
            m = re.search('GG-?(\\d+)$', t, re.IGNORECASE)
            if m:
                ids.add(m.group(1))
    return ids
def _only_part(lots: List[Dict[str, Any]], part: Optional[str], supplier_ids: set[str]) -> List[Dict[str, Any]]:
    if part not in ['own', 'supplier']:
        return lots
    else:
        want_supplier = part == 'supplier'
        return [lot for lot in lots if (str(lot.get('id') or lot.get('lot_id') or '') in supplier_ids) == want_supplier]
async def _account_proxy_url(db: AsyncSession, account: MarketplaceAccount) -> Optional[str]:
    from app.services import account_proxy
    return await account_proxy.proxy_url(db, account)
@router.get('/accounts/{account_id}/lots/summary')
async def get_account_lots_summary(account_id: int, refresh: bool=False, part: Optional[str]=Query(None, pattern='^(all|own|supplier)$'), db: AsyncSession=Depends(get_db)):
    # ***<module>.get_account_lots_summary: Failure: Compilation Error
    key = part if part in ('own', 'supplier') else 'all'
    cached = _lots_summary_cache.get(account_id)
    if cached and (not refresh) and (time.time() - cached[0] < _LOTS_SUMMARY_TTL) and (key in cached[1]):
        return cached[1][key]
    else:
        account = await db.get(MarketplaceAccount, account_id)
        if not account:
            raise HTTPException(status_code=404, detail=tr('Аккаунт не найден — возможно, его удалили. Обновите страницу.'))
        else:
            if account.marketplace not in ['funpay', 'ggsel', 'digiseller']:
                raise HTTPException(status_code=400, detail=tr('Сводка есть только для FunPay, GGsel и Plati'))
            else:
                from app.services import lot_mirror
                mirror = lot_mirror.get(account_id)
                if refresh or mirror is None:
                    lot_mirror.schedule_refresh(account_id, force=refresh)
                if not mirror or not mirror.get('synced_at'):
                    detail = mirror.get('error') if mirror else None
                    raise HTTPException(status_code=502 if detail and (not lot_mirror.refreshing(account_id)) else 503, detail=tr('Площадка не отдала лоты: {detail}', detail=detail) if detail else tr('Лоты ещё читаются с площадки'))
                else:
                    lots = mirror.get('lots') or []
                    exact = bool(mirror.get('exact', True))
                    from app.models.inventory_item import InventoryItem, ItemStatus
                    from app.models.product import Product
                    from app.services.supplier_modules import any_supplier_on
                    supplier_on = any_supplier_on()
                    id_col = {'funpay': Product.funpay_lot_id, 'ggsel': Product.ggsel_offer_id, 'digiseller': Product.digiseller_id}[account.marketplace]
                    ids = [i for i in (str(lot.get('id') or lot.get('lot_id') or '') for lot in lots) if i]
                    supplier_ids = await _supplier_lot_ids(db, account_id)
                    if supplier_on:
                        auto_ids = {i for i in ids if i in supplier_ids} if set()
                    for start in range(0, len(ids), 500):
                        chunk = ids[start:start + 500]
                        prod_rows = await db.execute(select(id_col).join(InventoryItem, InventoryItem.product_id == Product.id).where(id_col.in_(chunk), InventoryItem.status == ItemStatus.AVAILABLE.value).distinct())
                        auto_ids.update((str(x) for x in prod_rows.scalars().all() if x))
                    counted_at = datetime.fromtimestamp(float(mirror['synced_at']), timezone.utc).isoformat()
                    results = {k: {'status': 'ok', 'account_id': account_id, 'part': k, **_summarize_lots(_only_part(lots, k, supplier_ids), auto_ids), 'exact': exact, 'counted_at': counted_at} for k in ['all', 'own', 'supplier']}
                    _lots_summary_cache[account_id] = (time.time(), results)
                    return results[key]
@router.get('/accounts/{account_id}/lots')
async def get_account_lots(account_id: int, page: int=1, limit: int=50, search: Optional[str]=None, category: Optional[str]=None, status: Optional[str]=None, node_id: Optional[str]=None, part: Optional[str]=Query(None, pattern='^(all|own|supplier)$'), sort: Optional[str]=Query(None, pattern='^(new|old|price_asc|price_desc|title)$'), fresh: bool=False, db: AsyncSession=Depends(get_db)):
    # irreducible cflow, using cdg fallback
    # ***<module>.get_account_lots: Failure: Compilation Error
    if part not in ['own', 'supplier']:
        part = None
    supplier_ids = await _supplier_lot_ids(db, account_id) if part else set()
    account = await db.get(MarketplaceAccount, account_id)
    if not account:
        raise HTTPException(status_code=404, detail=tr('Аккаунт не найден — возможно, его удалили. Обновите страницу.'))
    from app.services import lot_mirror
    node_ids = None
    if account.marketplace == 'funpay':
        if node_id:
            node_ids = re.findall('\\d+', str(node_id))[:1] or None
        else:
            if search and 'funpay.com/lots/' in search.lower():
                    node_ids = re.findall('lots/(\\d+)', search.lower())[:1] or None
                    search = None
    meta = {}
    if node_ids:
        from app.connectors.funpay import FunPayConnector
        raw_key = decrypt_secret(account.credentials_encrypted)
        proxy_url = await _account_proxy_url(db, account)
        async with FunPayConnector(golden_key=raw_key or '', proxy=proxy_url) as connector:
            if account.seller_id and str(account.seller_id) not in ['0', 'unknown']:
                    connector.user_id = str(account.seller_id)
            if account.currency:
                connector.currency = account.currency
            every = await connector.fetch_my_lots(node_ids=node_ids)
                    for lot in every:
                        if 'status' not in lot:
                            lot['status'] = 'active' if lot.get('is_active') else 'paused'
                        lot['marketplace_status'] = lot['status']
                    every = [lot for lot in every if str(lot.get('node_id')) == node_ids[0]]
        mirror = lot_mirror.get(account_id)
        if fresh or mirror is None or lot_mirror.is_stale(account_id, account.marketplace):
            lot_mirror.schedule_refresh(account_id, force=bool(fresh))
        mirror = mirror or {}
        if not mirror.get('synced_at') and mirror.get('error') and (not lot_mirror.refreshing(account_id)):
            raise HTTPException(status_code=502, detail=tr('Площадка не отдала лоты: {error}', error=mirror['error']))
        else:
            every = mirror.get('lots') or []
            meta = {'synced_at': datetime.fromtimestamp(mirror['synced_at'], timezone.utc).isoformat() if mirror.get('synced_at') else None, 'exact': mirror.get('exact', True), 'sync_error': mirror.get('error'), 'refreshing': lot_mirror.refreshing(account_id)}
            if status == 'deleted':
                from app.models.cloned_lot import ClonedLot
                gone_rows = await db.execute(select(ClonedLot.target_lot_id).where(ClonedLot.target_account_id == account_id, ClonedLot.status == 'deleted'))
                gone = {_offer_id_of(t) for t in gone_rows.scalars().all() if t}
                every = [{**lot, 'status': 'deleted'} if str(lot.get('id') or lot.get('lot_id') or '') in gone else lot for lot in every]
            filtered = _filter_lots(every, search=search, category=category, status=status, sort=sort)
            filtered = _only_part(filtered, part, supplier_ids)
            total_count = len(filtered)
            if 0 < limit < 99999:
                total_pages = max(1, (total_count + limit - 1) // limit)
                page = min(max(1, page), total_pages)
                page_rows = filtered[(page - 1) * limit:page * limit]
            else:
                total_pages, page, page_rows = (1, 1, filtered)
            lots = [dict(lot) for lot in page_rows]
            try:
                from app.models.cloned_lot import ClonedLot
                from app.models.product import Product
                lot_ids = [str(l.get('id') or l.get('lot_id') or '') for l in lots if l.get('id') or l.get('lot_id')]
                if lot_ids:
                    id_match = ClonedLot.target_lot_id.in_(lot_ids)
                    if account.marketplace == 'ggsel':
                        tails = [t for i in lot_ids if i.isdigit() for t in [f'%GG{i}', f'%GG-{i}']]
                        id_match = or_(id_match, *[ClonedLot.target_lot_id.like(t) for t in tails])
                    cloned_stmt = select(ClonedLot).where((ClonedLot.target_account_id == account_id) & id_match)
                    cloned_res = await db.execute(cloned_stmt)
                    db_cloned = cloned_res.scalars().all()
                    cloned_by_lot_id = {}
                    for c in sorted(db_cloned, key=lambda c: (c.status != 'deleted', c.id or 0)):
                        tid = str(c.target_lot_id or '').strip()
                        if not tid:
                            continue
                        else:
                            m = re.search('GG-?(\\d+)$', tid, re.IGNORECASE)
                            cloned_by_lot_id[m.group(1) if m and tid not in lot_ids else tid] = c
                    p_stmt = select(Product).where(Product.own_stock.is_(True), Product.funpay_lot_id.in_(lot_ids) | Product.ggsel_offer_id.in_(lot_ids) | Product.digiseller_id.in_(lot_ids))
                    db_prods = (await db.execute(p_stmt)).scalars().all()
                    id_col = {'funpay': 'funpay_lot_id', 'ggsel': 'ggsel_offer_id', 'digiseller': 'digiseller_id'}.get(account.marketplace, 'ggsel_offer_id')
                    prod_by_lot_id = {str(getattr(p, id_col)): p for p in db_prods if getattr(p, id_col)}
                    from app.models.inventory_item import InventoryItem, ItemStatus
                    stock_by_product = {}
                    if db_prods:
                        stock_rows = await db.execute(select(InventoryItem.product_id, func.count(InventoryItem.id)).where(InventoryItem.product_id.in_([p.id for p in db_prods]), InventoryItem.status == ItemStatus.AVAILABLE.value).group_by(InventoryItem.product_id))
                        stock_by_product = {pid: cnt for pid, cnt in stock_rows.all()}
                    from app.services.supplier_modules import any_supplier_on
                    supplier_on = any_supplier_on()
                    for lot in lots:
                        lid = str(lot.get('id') or lot.get('lot_id') or '')
                        matched_c = cloned_by_lot_id.get(lid)
                        matched_p = prod_by_lot_id.get(lid)
                        if matched_c or matched_p:
                            lot['is_system_created'] = True
                            if matched_c:
                                lot['delivery_template'] = matched_c.auto_delivery_template
                                lot['image_url'] = matched_c.image_url
                                lot['wholesale_rub'] = matched_c.wholesale_cost_rub
                                lot['description'] = lot.get('description') or matched_c.source_description or ''
                                if matched_c.status == 'deleted':
                                    lot['status'] = 'deleted'
                                    lot['is_deleted'] = True
                                    lot['is_active'] = False
                            else:
                                if matched_p:
                                    lot['delivery_template'] = matched_p.delivery_template
                                    lot['description'] = lot.get('description') or matched_p.description or ''
                        _attach_supply(lot, matched_c, matched_p, stock_by_product)
                        _attach_delivery(lot, matched_c, matched_p, stock_by_product, supplier_on)
            except Exception as e:
                logger.debug(f'Error enriching page lots with local data: {e}')
            return {'status': 'ok', 'page': page, 'limit': limit, 'total_count': total_count, 'total_pages': total_pages, 'lots_count': len(lots), 'lots': lots, **meta}
def _thanks_for_purchase() -> str:
    with use_lang(owner_lang()):
        return tr('Спасибо за покупку!')
def stock_payment_msg() -> str:
    with use_lang(owner_lang()):
        return tr('Спасибо за покупку! Товар придёт в этот чат автоматически.')
def manual_payment_msg() -> str:
    with use_lang(owner_lang()):
        return tr('Спасибо за покупку! Продавец отправит товар в этот чат.')
def default_stock_template() -> str:
    with use_lang(owner_lang()):
        return tr('Спасибо за покупку!\n\n{data}\n\nЕсли что-то не так — напишите в этот чат.')
def _plain_error(err: Any) -> str:
    text = str(err or '').strip()
    return text[:300] or tr('площадка не ответила')
_GATEWAY_CODE = re.compile('(?<!\\d)(50[234])(?!\\d)')
def _create_failed(where: str, noun: str, err: Any) -> str:
    text = str(err or '').strip()
    code = _GATEWAY_CODE.search(text)
    if '<html' in text.lower() or '<!doctype' in text.lower() or '<body' in text.lower() or code:
        return tr('{where} сейчас недоступен{v1}, {noun} не создан. Повторите через минуту.', where=where, v1=f' ({code.group(1)})' if code else '', noun=noun)
    else:
        return tr('{where} не создал {noun}: {v1}', where=where, noun=noun, v1=_plain_error(err))
@router.post('/accounts/{account_id}/lots', dependencies=[Depends(_forget_lots_summary)])
async def create_account_lot(account_id: int, lot_in: LotCreate, db: AsyncSession=Depends(get_db), current_user: User=Depends(get_current_active_user)):
    # irreducible cflow, using cdg fallback
    # ***<module>.create_account_lot: Failure: Compilation Error
    from app.models.product import Product
    from app.services.inventory_service import InventoryService
    from app.services.stock_links import StockLinkError, link_lot
    account = await db.get(MarketplaceAccount, account_id)
    if not account:
        raise HTTPException(status_code=404, detail=tr('Аккаунт не найден — возможно, его удалили. Обновите страницу.'))
    if account.marketplace not in ['funpay', 'ggsel', 'digiseller']:
        raise HTTPException(status_code=400, detail=tr('На этой площадке панель лоты не создаёт'))
    stock = lot_in.delivery_mode == 'stock'
    items_text = (lot_in.stock_items or '').strip()
    if stock and lot_in.stock_product_id is None and (not items_text):
        raise HTTPException(status_code=400, detail=tr('Для выдачи со склада добавьте позиции или выберите готовый товар склада'))
    if stock and lot_in.stock_product_id is not None and (await db.get(Product, lot_in.stock_product_id) is None):
        raise HTTPException(status_code=404, detail=tr('Товар склада не найден — возможно, его удалили'))
    raw_key = decrypt_secret(account.credentials_encrypted) or ''
    proxy_url = await _account_proxy_url(db, account)
    title = lot_in.title.strip()
    description = (lot_in.description or '').strip()
    if stock:
        after_payment = stock_payment_msg() if account.auto_delivery_enabled else manual_payment_msg()
    else:
        after_payment = (lot_in.delivery_template or '').strip() or manual_payment_msg()
    lot_id = None
    lot_url = None
    notes = []
    if account.marketplace == 'digiseller':
        lot_id, notes = await _create_plati_lot(db, account, lot_in, raw_key, proxy_url, title, description)
        lot_url = f'https://plati.market/itm/{lot_id}' if lot_id else None
        if stock:
            from app.services.plati_own_lot import auto_fulfill_problem
            off = auto_fulfill_problem()
            if off:
                notes.append(off)
        if account.marketplace == 'ggsel':
            from app.connectors.ggsel_client import GGselClient
            if not lot_in.category_id:
                raise HTTPException(status_code=400, detail=tr('Выберите категорию GGSel'))
            else:
                client = GGselClient(api_key=raw_key, proxy=proxy_url)
                res = await client.create_offer(title_ru=title, price=lot_in.price, category_id=lot_in.category_id, description_ru=description or title, instructions_ru=after_payment, cover_image_ru=lot_in.image_url or None)
                if not res.get('success') or not res.get('offer'):
                    raise HTTPException(status_code=502, detail=_create_failed('GGSel', tr('лот'), res.get('error')))
                else:
                    off = res['offer']
                    lot_id = str(off.get('id') or off.get('offer_id') or res.get('id') or '') or None
                    lot_url = f'https://ggsel.net/item/{lot_id}' if lot_id else None
            from app.connectors.funpay import FunPayConnector
            nums = re.findall('\\d+', str(lot_in.node_id or ''))
            if not nums:
                raise HTTPException(status_code=400, detail=tr('Выберите раздел FunPay'))
            else:
                async with FunPayConnector(golden_key=raw_key, proxy=proxy_url) as client:
                    pass
                res = await client.create_or_update_offer(node_id=nums[(-1)], price=lot_in.price, summary_ru=title, desc_ru=description or title, payment_msg_ru=after_payment, server_id=lot_in.server_id or None, extra_fields=lot_in.extra_fields or None, active=lot_in.active, image_url=lot_in.image_url or None, own_lot=True)
                        if not res.get('success'):
                            raise HTTPException(status_code=502, detail=_create_failed('FunPay', tr('лот'), res.get('error')))
                        else:
                            lot_id = str(res.get('offer_id') or '') or None
                            lot_url = res.get('url')
                            warning = None
                            product_id = None
                            stock_count = 0
                            if stock:
                                if not lot_id:
                                    warning = tr('Площадка не вернула номер лота: подключите склад к нему в таблице лотов («+ склад»).')
                                else:
                                    try:
                                        product = await link_lot(db, account.id, lot_id, product_id=lot_in.stock_product_id, name=title)
                                    except StockLinkError as e:
                                        warning = tr('Склад не подключён: {e}', e=e)
                                    else:
                                        if lot_in.stock_product_id is None:
                                            product.price = lot_in.price
                                            product.currency = lot_in.currency
                                            product.description = description
                                        product.delivery_template = (lot_in.delivery_template or '').strip() or default_stock_template()
                                        await db.commit()
                                        product_id = product.id
                                        if items_text and lot_in.stock_reusable:
                                            stock_count = await InventoryService.add_reusable_item(db, product.id, items_text)
                                        else:
                                            if items_text:
                                                stock_count = await InventoryService.batch_import_items(db=db, product_id=product.id, items_raw_text=items_text)
                            if notes:
                                warning = ' '.join([warning] + notes if warning else notes)
                            _lots_summary_cache.pop(account_id, None)
                            if lot_id:
                                from app.services import lot_mirror
                                lot_mirror.add_created_lot(account_id, {'id': lot_id, 'lot_id': lot_id, 'title': title, 'price': float(lot_in.price), 'currency': lot_in.currency or 'RUB', 'category': '', 'node_id': nums[(-1)] if account.marketplace == 'funpay' else None, 'auto_delivery': stock, 'delivery': 'stock_empty' if stock and stock_count else 'manual', 'is_active': bool(lot_in.active), 'status': 'active' if lot_in.active else 'paused', 'marketplace_status': 'active' if lot_in.active else 'paused'})
                            where = {'funpay': 'FunPay', 'ggsel': 'GGSel', 'digiseller': 'Plati'}[account.marketplace]
                            return {'status': 'warning' if warning else 'ok', 'message': tr('Лот «{title}» создан на {where}', title=title, where=where) + (f'. {warning}' if warning else ''), 'warning': warning, 'lot_id': lot_id, 'url': lot_url, 'product_id': product_id, 'stock_added': stock_count}
async def _create_plati_lot(db: AsyncSession, account: MarketplaceAccount, lot_in: LotCreate, raw_key: str, proxy_url: Optional[str], title: str, description: str) -> tuple[Optional[str], List[str]]:
    from app.services import plati_cataloguer, plati_en, plati_own_lot
    if (problem := plati_en.lot_problem(lot_in, title, description)):
        raise HTTPException(status_code=400, detail=problem)
    else:
        category_id = plati_en.require_category(lot_in)
        client = _plati_client(account, raw_key, proxy_url)
        attrs = await plati_cataloguer.game_attributes(client, category_id)
        if attrs is None:
            raise HTTPException(status_code=502, detail=tr('Plati не отдал поля этой страницы каталога — попробуйте ещё раз'))
        else:
            picked, why = plati_own_lot.pick_attributes(attrs, lot_in.attributes or {})
            if picked is None:
                raise HTTPException(status_code=400, detail=why)
            else:
                res = await plati_own_lot.create(client, title=title, description=description, **plati_en.en_kwargs(lot_in, description), price=lot_in.price, category_id=category_id, attributes=picked, image_url=lot_in.image_url, active=lot_in.active)
                if not res['lot_id']:
                    raise HTTPException(status_code=502, detail=_create_failed('Plati', tr('товар'), res['error']))
                else:
                    return (res['lot_id'], list(res['warnings']))
_HELD_STATUSES = ('paused', 'deleted', 'paused_loss')
def _sync_cloned_status(cl_item: Any, action: str, mass: bool) -> None:
    if action == 'delete':
        cl_item.status = 'deleted'
    else:
        if action in ['deactivate', 'draft']:
            if cl_item.status != 'deleted':
                cl_item.status = 'paused'
        else:
            if action == 'activate':
                if cl_item.status == 'deleted' or (mass and cl_item.status in _HELD_STATUSES):
                    return None
                else:
                    cl_item.status = 'published'
def _offer_id_of(target_lot_id: Optional[str]) -> str:
    return str(target_lot_id or '').split('-GG')[(-1)]
async def _cloned_for_offer_ids(db: AsyncSession, account_id: int, offer_ids: List[str]) -> List[Any]:
    from app.models.cloned_lot import ClonedLot
    wanted = {str(x) for x in offer_ids}
    if not wanted:
        return []
    else:
        rows = await db.execute(select(ClonedLot).where(ClonedLot.target_account_id == account_id))
        return [cl for cl in rows.scalars().all() if _offer_id_of(cl.target_lot_id) in wanted]
async def _held_offer_ids(db: AsyncSession, account_id: int) -> set:
    from app.models.cloned_lot import ClonedLot
    rows = await db.execute(select(ClonedLot.target_lot_id).where(ClonedLot.target_account_id == account_id, ClonedLot.status.in_(_HELD_STATUSES)))
    return {_offer_id_of(t) for t in rows.scalars().all() if t}
_BATCH_ACTIONS = ('activate', 'deactivate', 'draft', 'delete')
def _batch_result(action: str, marketplace: str, requested: List[str], done: List[str], target_desc: str, reasons: Dict[str, str]) -> Dict[str, Any]:
    done_set = {str(x) for x in done}
    failed_ids = [x for x in requested if str(x) not in done_set]
    success = len(done_set)
    name = marketplace.upper()
    if requested and success == 0:
        sample = ', '.join((f'{x}' + (f' ({reasons[x]})' if x in reasons else '') for x in failed_ids[:10]))
        raise HTTPException(status_code=502, detail=tr('Действие «{action}» не выполнено ни для одного из {count} лотов на {name}. ID с ошибкой: {sample}', action=action, count=len(requested), name=name, sample=sample))
    else:
        message = tr('Действие «{action}» выполнено для {success} из {count} лотов ({target_desc}) на {name}', action=action, success=success, count=len(requested), target_desc=target_desc, name=name)
        if failed_ids:
            message += tr('; не выполнено {count}: ', count=len(failed_ids)) + ', '.join((f'{x}' + (f' ({reasons[x]})' if x in reasons else '') for x in failed_ids[:10]))
        return {'status': 'partial' if failed_ids else 'ok', 'action': action, 'requested_count': len(requested), 'affected_count': success, 'success_count': success, 'failed_count': len(failed_ids), 'failed_ids': failed_ids[:200], 'message': message}
async def _sync_db_after_batch(db: AsyncSession, account_id: int, action: str, done_ids: List[str], mass: bool, delete_stock: bool=False) -> None:
    from app.models.product import Product
    done = [str(x) for x in done_ids]
    if not done:
        return
    else:
        if action == 'delete':
            from app.services import lot_mirror
            lot_mirror.drop_lots(account_id, done)
        else:
            if action in ['activate', 'deactivate', 'draft']:
                from app.services import lot_mirror
                lot_mirror.edit_lots(account_id, done, {'is_active': action == 'activate'}, schedule=True)
        for cl_item in await _cloned_for_offer_ids(db, account_id, done):
            _sync_cloned_status(cl_item, action, mass=mass)
        p_res = await db.execute(select(Product).where(Product.ggsel_offer_id.in_(done) | Product.funpay_lot_id.in_(done)))
        for p_item in p_res.scalars().all():
            if action == 'delete' and delete_stock:
                await db.delete(p_item)
            else:
                if action == 'delete':
                    for col in ['funpay_lot_id', 'ggsel_offer_id']:
                        if getattr(p_item, col) in done:
                            setattr(p_item, col, None)
                    if p_item.funpay_lot_id is None:
                        p_item.funpay_node_id = p_item.funpay_title = p_item.funpay_account_id = None
                else:
                    if action in ['deactivate', 'draft']:
                        p_item.is_active = False
                    else:
                        if action == 'activate':
                            p_item.is_active = True
        await db.commit()
_LIVE_LIST_FROM = 20
async def _ggsel_switch(db: AsyncSession, client: Any, account_id: int, action: str, ids: List[Any], progress: Any) -> tuple[List[str], Dict[str, str]]:
    done = []
    reasons = {}
    if action == 'activate':
        from app.services import quick_actions as qa
        verdicts = await qa.vet_offers(db, client, account_id, [str(i) for i in ids], apply_prices=True, progress=progress)
        await qa.switch_offers(db, client, verdicts, activate=True, new_status='published')
        for v in verdicts:
            if v.done:
                done.append(v.offer_id)
            else:
                reasons[v.offer_id] = '; '.join(v.reasons[:2]) or tr('не включён')
        return (done, reasons)
    else:
        live = None
        if action != 'delete' and len(ids) > _LIVE_LIST_FROM:
                from app.services.ggsel_live_offers import all_offers as _all_offers
                live = {str(o.get('id')): str(o.get('status') or '') for o in await _all_offers(client)}
        for i in range(0, len(ids), 100):
            chunk = ids[i:i + 100]
            outcome = {}
            try:
                if action == 'delete':
                    ok = await client.batch_delete_offers(chunk)
                else:
                    outcome = await client.toggle_offers(chunk, False, live_status=live)
                    ok = False
            except Exception as e:
                logger.error(f'Error executing batch {action} on GGsel chunk: {e}', exc_info=True)
                ok = False
            for x in chunk:
                if action == 'delete':
                    landed, why = (ok, tr('GGSel не подтвердил'))
                else:
                    why = outcome.get(int(x), tr('GGSel не подтвердил'))
                    landed = why == ''
                if landed:
                    done.append(str(x))
                else:
                    reasons[str(x)] = why
            progress(min(i + 100, len(ids)), len(ids), '')
        return (done, reasons)
async def _funpay_switch(client: Any, action: str, targets: List[str], lot_to_node: Dict[str, str], progress: Any, db: Optional[AsyncSession]=None, account_id: int=0) -> tuple[List[str], Dict[str, str]]:
    # ***<module>._funpay_switch: Failure: Different bytecode
    if action == 'activate':
        if db is None:
            raise ValueError('db session is required for FunPay offer activation')
        else:
            ids = [re.sub('[^\\d]', '', t) or t for t in targets]
            if not supplier_modules.available():
                return ([], {i: tr('оффера нет в базе: цену проверить нечем') for i in ids})
            else:
                from app.services import funpay_activation as fa
                verdicts = await fa.vet_and_activate(db, client, account_id, ids, apply=True, progress=progress)
                return ([v.offer_id for v in verdicts if v.done], fa.reasons_by_offer(verdicts))
    else:
        sem = asyncio.Semaphore(2)
        finished = 0
        async def _apply(lid: str) -> bool:
            # irreducible cflow, using cdg fallback
            # ***<module>._funpay_switch._apply: Failure: Compilation Error
            clean_id = re.sub('[^\\d]', '', lid)
            if not clean_id:
                return False
            else:
                node_for_lot = lot_to_node.get(clean_id) or lot_to_node.get(lid)
                async with sem:
                    pass
                await asyncio.sleep(0.2)
                for attempt in range(4):
                            if action == 'delete':
                                ok = await client.delete_offer(offer_id=clean_id, node_id=node_for_lot)
                            else:
                                if action in ['deactivate', 'draft']:
                                    ok = await client.toggle_offer_active(offer_id=clean_id, active=False)
                                else:
                                    ok = False
                            if ok:
                                return True
                                logger.warning(f'FunPay lot {clean_id} action {action} returned False (attempt {attempt + 1}/4)')
                                                    await asyncio.sleep(1.0 * (attempt + 1))
                        return False
                                    except Exception as e:
                                            logger.warning(f'Error {action} FunPay lot {clean_id} (attempt {attempt + 1}/4): {e}')
        async def _counted(lid: str) -> bool:
            # irreducible cflow, using cdg fallback
            nonlocal finished
            # ***<module>._funpay_switch._counted: Failure: Different control flow
            return await _apply(lid)
            try:
                pass
            finally:
                finished += 1
                progress(finished, len(targets), '')
        results = await asyncio.gather(*(_counted(lid) for lid in targets), return_exceptions=True)
        done = [lid for lid, r in zip(targets, results, strict=True) if r is True]
        reasons = {lid: tr('FunPay не подтвердил') for lid, r in zip(targets, results, strict=True) if r is not True}
        return (done, reasons)
def _exclusions(action_in: LotBatchAction, normalize: Any) -> set:
    raw = {str(x).strip() for x in action_in.exclude_lot_ids or action_in.lot_ids if str(x).strip()}
    return raw | {normalize(x) for x in raw if normalize(x)}
def _plati_client(account: MarketplaceAccount, raw_key: str, proxy_url: Optional[str]) -> Any:
    from app.connectors.digiseller_client import DigisellerClient
    raw_sid = str(account.seller_id or '').strip()
    if not raw_sid.isdigit() or not raw_key:
        raise HTTPException(status_code=400, detail=tr('У аккаунта Plati не заданы Seller ID и API-ключ'))
    else:
        return DigisellerClient(seller_id=int(raw_sid), api_key=raw_key, proxy=proxy_url)
async def _run_plati_batch(db: AsyncSession, account: MarketplaceAccount, raw_key: str, proxy_url: Optional[str], action: str, action_in: LotBatchAction, mass: bool, excluded: bool, progress: Any, in_part: Any=None) -> Dict[str, Any]:
    from app.services import plati_lot_actions as pla
    client = _plati_client(account, raw_key, proxy_url)
    if mass:
        try:
            targets = await pla.mass_targets(db, client, account.id, action, action_in.target_hidden_only, action_in.exclude_lot_ids or action_in.lot_ids if excluded else [])
        except RuntimeError as e:
            raise HTTPException(status_code=502, detail=f'Plati: {e}') from e
        if in_part is not None:
            targets = [t for t in targets if in_part(pla.plati_id(t) or t)]
        target_desc = tr('все, кроме выбранных') if excluded else tr('выключенные') if action_in.target_hidden_only else tr('все')
    else:
        targets = [str(x) for x in action_in.lot_ids if str(x).strip()]
        target_desc = tr('выбранные')
    done, reasons = await pla.switch(db, client, account.id, action, targets, progress)
    requested = [pla.plati_id(t) or t for t in targets]
    result = _batch_result(action, 'plati', requested, done, target_desc, reasons)
    if action == 'delete':
        result['message'] += '. ' + tr(pla.NO_DELETE_NOTE)
    return result
async def _run_batch(db: AsyncSession, account: MarketplaceAccount, action_in: LotBatchAction, progress: Any) -> Dict[str, Any]:
    # irreducible cflow, using cdg fallback
    # ***<module>._run_batch: Failure: Compilation Error
    account_id = account.id
    raw_key = decrypt_secret(account.credentials_encrypted)
    proxy_url = await _account_proxy_url(db, account)
    action = action_in.action.lower()
    excluded = bool(action_in.target_except_selected or action_in.exclude_lot_ids)
    mass = bool(action_in.target_all or action_in.target_hidden_only or excluded)
    part = action_in.part if action_in.part in ('own', 'supplier') else None
    supplier_ids = await _supplier_lot_ids(db, account_id) if mass and part else set()
    def in_part(lot_id: Any) -> bool:
        # ***<module>._run_batch.in_part: Failure: Different bytecode
        return part is None or (str(lot_id) in supplier_ids) == (part == 'supplier')
    if account.marketplace == 'digiseller':
        return await _run_plati_batch(db, account, raw_key or '', proxy_url, action, action_in, mass, excluded, progress, in_part)
    else:
        if account.marketplace == 'ggsel':
            from app.connectors.ggsel_client import GGselClient
            client = GGselClient(api_key=raw_key or '', proxy=proxy_url)
            reasons_bad = {}
            if mass:
                status_filter = 'paused' if action_in.target_hidden_only else action_in.status_filter
                all_ids = await client.get_all_offer_ids(status=status_filter)
                all_ids = [x for x in all_ids if in_part(client._clean_offer_id(x) or x)]
                if action == 'activate':
                    held = await _held_offer_ids(db, account_id)
                    all_ids = [x for x in all_ids if str(client._clean_offer_id(x) or x) not in held]
                if excluded:
                    exclude_set = _exclusions(action_in, lambda x: str(client._clean_offer_id(x) or ''))
                    all_ids = [x for x in all_ids if str(x) not in exclude_set and str(client._clean_offer_id(x)) not in exclude_set]
                target_desc = tr('все, кроме выбранных') if excluded else tr('скрытые (на паузе)') if action_in.target_hidden_only else tr('все')
                requested = [str(x) for x in all_ids]
                ids = list(all_ids)
            else:
                ids, requested = ([], [])
                for lid in (str(x) for x in action_in.lot_ids):
                    clean = client._clean_offer_id(lid)
                    requested.append(str(clean) if clean else lid)
                    if clean:
                        ids.append(clean)
                    else:
                        reasons_bad[lid] = tr('не похоже на ID оффера')
                target_desc = tr('выбранные')
            done, reasons = await _ggsel_switch(db, client, account_id, action, ids, progress) if ids else ([], {})
            reasons.update(reasons_bad)
            await _sync_db_after_batch(db, account_id, action, done, mass, action_in.delete_stock)
            return _batch_result(action, 'ggsel', requested, done, target_desc, reasons)
        else:
            from app.connectors.funpay import FunPayConnector
            async with FunPayConnector(golden_key=raw_key or '', proxy=proxy_url) as fp_client:
                pass
        lot_to_node = {}
        if mass:
            my_lots = await fp_client.fetch_my_lots()
            lot_to_node = {str(l.get('id') or l.get('lot_id')): str(l.get('node_id') or '') for l in my_lots}
            target_lots = [l for l in my_lots if in_part(l.get('id') or l.get('lot_id') or '')]
            if excluded:
                exclude_set = _exclusions(action_in, lambda x: re.sub('[^\\d]', '', x))
                target_lots = [l for l in target_lots if str(l.get('id') or l.get('lot_id')) not in exclude_set and re.sub('[^\\d]', '', str(l.get('id') or l.get('lot_id'))) not in exclude_set]
            if action_in.target_hidden_only:
                target_lots = [l for l in target_lots if not l.get('is_active', True) or l.get('status') in ['paused', 'hidden']]
            if action_in.category and action_in.category != 'all':
                    target_lots = [l for l in target_lots if action_in.category.lower() in (l.get('category') or '').lower()]
            targets = [str(l.get('id') or l.get('lot_id')) for l in target_lots if l.get('id') or l.get('lot_id')]
            target_desc = tr('все, кроме выбранных') if excluded else tr('скрытые (неактивные)') if action_in.target_hidden_only else tr('все')
        else:
            targets = [str(x) for x in action_in.lot_ids if str(x).strip()]
            target_desc = tr('выбранные')
        if action == 'activate' and mass:
                held = await _held_offer_ids(db, account_id)
                targets = [t for t in targets if (re.sub('[^\\d]', '', t) or t) not in held]
        done, reasons = await _funpay_switch(fp_client, action, targets, lot_to_node, progress, db, account_id)
                await _sync_db_after_batch(db, account_id, action, [re.sub('[^\\d]', '', d) or d for d in done], mass, action_in.delete_stock)
                return _batch_result(action, 'funpay', targets, done, target_desc, reasons)
@router.post('/accounts/{account_id}/lots/batch-action', dependencies=[Depends(_forget_lots_summary)])
async def batch_account_lots_action(account_id: int, action_in: LotBatchAction, db: AsyncSession=Depends(get_db), current_user: User=Depends(get_current_active_user)):
    account = await db.get(MarketplaceAccount, account_id)
    if not account:
        raise HTTPException(status_code=404, detail=tr('Аккаунт не найден — возможно, его удалили. Обновите страницу.'))
    else:
        action = action_in.action.lower()
        if action not in _BATCH_ACTIONS:
            raise HTTPException(status_code=422, detail=tr('Неизвестное действие «{action}»', action=action_in.action))
        else:
            if account.marketplace not in ['ggsel', 'funpay', 'digiseller']:
                raise HTTPException(status_code=400, detail=tr('Массовые действия для {v1} пока не поддерживаются', v1=account.marketplace.upper()))
            else:
                if action_in.background:
                    from app.services import quick_jobs
                    if quick_jobs.running_for(account_id):
                        raise HTTPException(status_code=409, detail=tr('Для этого аккаунта уже идёт длинная операция, дождитесь окончания'))
                    else:
                        async def work(progress: Any) -> Dict[str, Any]:
                            from app.db.session import async_session_factory
                            async with async_session_factory() as job_db:
                                acc = await job_db.get(MarketplaceAccount, account_id)
                                try:
                                    return await _run_batch(job_db, acc, action_in, progress)
                                except HTTPException as e:
                                    raise RuntimeError(str(e.detail)) from e
                        return quick_jobs.start(account_id, f'batch_{action}', None, False, work).as_dict()
                else:
                    return await _run_batch(db, account, action_in, lambda *_: None)
@router.post('/accounts/{account_id}/lots/{lot_id}/restore', dependencies=[Depends(_forget_lots_summary)])
async def restore_single_account_lot(account_id: int, lot_id: str, db: AsyncSession=Depends(get_db)):
    # irreducible cflow, using cdg fallback
    # ***<module>.restore_single_account_lot: Failure: Compilation Error
    account = await db.get(MarketplaceAccount, account_id)
    if not account:
        raise HTTPException(status_code=404, detail=tr('Аккаунт не найден — возможно, его удалили. Обновите страницу.'))
    from app.connectors.ggsel_client import GGselClient
    from app.models.cloned_lot import ClonedLot
    cleaned_id = GGselClient._clean_offer_id(lot_id)
    clean_id = str(cleaned_id) if cleaned_id else re.sub('[^\\d]', '', lot_id) or lot_id
    cloned_stmt = select(ClonedLot).where((ClonedLot.target_account_id == account_id) & ((ClonedLot.target_lot_id == lot_id) | (ClonedLot.target_lot_id == clean_id) | ClonedLot.target_lot_id.like(f'%-GG{clean_id}') | (ClonedLot.id == int(clean_id) if clean_id.isdigit() else False)))
    cl_res = await db.execute(cloned_stmt)
    cl_item = cl_res.scalars().first()
    raw_key = decrypt_secret(account.credentials_encrypted)
    proxy_url = await _account_proxy_url(db, account)
    if account.marketplace == 'digiseller':
        from app.services import plati_lot_actions as pla
        if not await pla.restore(db, account_id, lot_id):
            raise HTTPException(status_code=404, detail=tr('Товар Plati {lot_id} не создан панелью — восстанавливать нечего', lot_id=lot_id))
        else:
            return {'status': 'ok', 'message': tr('Товар #{lot_id} снова в панели, на Plati он выключен — включите, когда нужно', lot_id=lot_id), 'target_lot_id': pla.plati_id(lot_id)}
    if not cl_item:
        raise HTTPException(status_code=404, detail=tr('Лот {lot_id} не создан панелью — восстанавливать его нечем', lot_id=lot_id))
    if not cl_item.selling_price_rub or cl_item.selling_price_rub <= 0:
        raise HTTPException(status_code=409, detail=tr('У лота нет сохранённой цены — создайте его заново через «Новый лот»'))
    restored_id = None
    if account.marketplace == 'ggsel':
        from app.connectors.ggsel_client import GGselClient
        client = GGselClient(api_key=raw_key or '', proxy=proxy_url)
        try:
            create_res = await client.create_offer(title_ru=cl_item.source_lot_title, price=cl_item.selling_price_rub, description_ru=cl_item.source_description or '', cover_image_ru=cl_item.image_url)
            if create_res.get('success') and create_res.get('offer'):
                    restored_id = f"LOT-GG-{cl_item.id}-GG{create_res['offer']['id']}"
        except Exception as e:
            logger.warning(f'Failed to re-create GGsel offer on restore: {e}')
        else:
            pass
        if account.marketplace == 'funpay':
            from app.connectors.funpay import FunPayConnector
                from app.services.cloner.category_classifier import is_telegram_premium_product, is_telegram_stars_product
                restore_node = FunPayNodes.STEAM_KEYS_STR
                t_low = (cl_item.source_lot_title or cl_item.game_name or '').lower()
                c_low = (cl_item.category_type or '').lower()
                if 'gift' in t_low or 'гифт' in t_low or c_low in ('steam_gifts', 'gifts'):
                    restore_node = FunPayNodes.OTHER_GAMES_STR
                else:
                    if is_telegram_stars_product(t_low, c_low):
                        restore_node = FunPayNodes.TELEGRAM_STARS_STR
                    else:
                        if is_telegram_premium_product(t_low, c_low):
                            restore_node = FunPayNodes.TELEGRAM_PREMIUM_STR
                        else:
                            if 'пополнение' in t_low and 'steam' in t_low or c_low == 'steam_topup':
                                restore_node = FunPayNodes.STEAM_ACCOUNTS_STR
                async with FunPayConnector(golden_key=raw_key or '', proxy=proxy_url) as connector:
                    res = await connector.create_or_update_offer(node_id=restore_node, price=cl_item.selling_price_rub, summary_ru=cl_item.source_lot_title, desc_ru=cl_item.source_description or '', payment_msg_ru=cl_item.auto_delivery_template or _thanks_for_purchase(), active=False)
                            if res.get('success') and res.get('offer_id'):
                                    restored_id = str(res['offer_id'])
                                    if not restored_id:
                                        raise HTTPException(status_code=502, detail=tr('Площадка не создала лот заново — в панели он остался удалённым, попробуйте позже'))
                                    else:
                                        cl_item.target_lot_id = restored_id
                                        cl_item.status = 'paused'
                                        await db.commit()
                                        return {'status': 'ok', 'message': tr('Лот #{lot_id} создан заново и пока выключен — проверьте раздел и цену, потом включите', lot_id=lot_id), 'target_lot_id': restored_id}
                    except Exception as e:
                            logger.warning(f'Failed to re-create FunPay offer on restore: {e}')
@router.delete('/accounts/{account_id}/lots/{lot_id}', dependencies=[Depends(_forget_lots_summary)])
async def delete_single_account_lot(account_id: int, lot_id: str, delete_stock: bool=False, db: AsyncSession=Depends(get_db)):
    return await batch_account_lots_action(account_id=account_id, action_in=LotBatchAction(lot_ids=[lot_id], action='delete', delete_stock=delete_stock), db=db)
@router.patch('/accounts/{account_id}/lots/{lot_id}', dependencies=[Depends(_forget_lots_summary)])
async def patch_single_account_lot(account_id: int, lot_id: str, updates: dict, db: AsyncSession=Depends(get_db)):
    action = 'activate' if updates.get('is_active') else 'deactivate'
    return await batch_account_lots_action(account_id=account_id, action_in=LotBatchAction(lot_ids=[lot_id], action=action), db=db)
@router.get('/accounts/{account_id}/lots/{lot_id}/details')
async def get_account_lot_details(account_id: int, lot_id: str, db: AsyncSession=Depends(get_db)):
    account = await db.get(MarketplaceAccount, account_id)
    if not account:
        raise HTTPException(status_code=404, detail=tr('Аккаунт не найден — возможно, его удалили. Обновите страницу.'))
    else:
        if account.marketplace != 'digiseller':
            raise HTTPException(status_code=400, detail=tr('Карточка товара с площадки есть только для Plati'))
        else:
            from app.services import plati_lot_actions as pla
            client = _plati_client(account, decrypt_secret(account.credentials_encrypted) or '', await _account_proxy_url(db, account))
            try:
                return await pla.details(db, client, account_id, lot_id)
            except LookupError as e:
                raise HTTPException(status_code=502, detail=str(e)) from e
@router.put('/accounts/{account_id}/lots/{lot_id}', dependencies=[Depends(_forget_lots_summary)])
async def update_lot(account_id: int, lot_id: str, lot_in: LotUpdate, db: AsyncSession=Depends(get_db)):
    # irreducible cflow, using cdg fallback
    # ***<module>.update_lot: Failure: Compilation Error
    account = await db.get(MarketplaceAccount, account_id)
    if not account:
        raise HTTPException(status_code=404, detail=tr('Аккаунт не найден — возможно, его удалили. Обновите страницу.'))
    raw_key = decrypt_secret(account.credentials_encrypted)
    proxy_url = await _account_proxy_url(db, account)
    from app.services import lot_mirror
    if account.marketplace == 'digiseller':
        from app.services import plati_lot_actions as pla
        client = _plati_client(account, raw_key or '', proxy_url)
        changed, failed = await pla.update(db, client, account_id, lot_id, lot_in.title, lot_in.description, lot_in.price, lot_in.is_active)
        if failed and (not changed):
            raise HTTPException(status_code=502, detail='; '.join(failed))
        else:
            if not failed:
                lot_mirror.edit_from(account_id, pla.plati_id(lot_id) or lot_id, lot_in)
            return {'status': 'warning' if failed else 'ok', 'success': not failed, 'lot_id': lot_id, 'error': '; '.join(failed) or None, 'message': tr('Товар #{lot_id}: ', lot_id=lot_id) + (', '.join(changed) if changed else 'изменений нет')}
    from app.connectors.ggsel_client import GGselClient
    cleaned_id = GGselClient._clean_offer_id(lot_id)
    clean_id = str(cleaned_id) if cleaned_id else re.sub('[^\\d]', '', lot_id) or lot_id
    success = False
    error_msg = None
    active_refused = None
    if account.marketplace == 'funpay':
        from app.connectors.funpay import FunPayConnector
            async with FunPayConnector(golden_key=raw_key or '', proxy=proxy_url) as connector:
                if lot_in.price is None and lot_in.is_active is None and (lot_in.title is None) and (lot_in.description is None):
                    success = True
                else:
                    res = await connector.patch_offer(clean_id, price=lot_in.price, active=lot_in.is_active, summary_ru=lot_in.title, desc_ru=lot_in.description)
                    success = bool(res.get('success'))
                    if not success:
                        error_msg = str(res.get('error'))
        if account.marketplace == 'ggsel':
            from app.connectors.ggsel_client import GGselClient
            client = GGselClient(api_key=raw_key or '', proxy=proxy_url)
            try:
                patch_data = {}
                if lot_in.price is not None:
                    patch_data['price'] = float(lot_in.price)
                if lot_in.title is not None:
                    patch_data['title_ru'] = lot_in.title
                if lot_in.description is not None:
                    patch_data['description_ru'] = lot_in.description
                if patch_data and (not await client.patch_offer(clean_id, patch_data)):
                    raise RuntimeError(lot_edit_errors.ggsel_refusal(client))
                else:
                    if lot_in.is_active is False and (not await client.batch_pause_offers([clean_id])):
                        raise RuntimeError(tr('GGSel не поставил лот на паузу'))
                    else:
                        success = True
                        if lot_in.is_active:
                            done, reasons = await _ggsel_switch(db, client, account_id, 'activate', [clean_id], lambda *_: None)
                            if str(clean_id) not in {str(d) for d in done}:
                                active_refused = reasons.get(str(clean_id)) or tr('GGSel не включил лот')
            except Exception as e:
                logger.error(f'Error updating lot #{lot_id} on GGsel: {e}')
                error_msg = str(e)
                                from app.models.cloned_lot import ClonedLot
                                from app.models.product import Product
                                cloned_stmt = select(ClonedLot).where((ClonedLot.target_account_id == account_id) & ((ClonedLot.target_lot_id == lot_id) | (ClonedLot.target_lot_id == clean_id) | ClonedLot.target_lot_id.like(f'%-GG{clean_id}') | (ClonedLot.id == int(clean_id) if clean_id.isdigit() else False)))
                                cl_res = await db.execute(cloned_stmt)
                                on_site = success
                                set_active = lot_in.is_active if on_site and (not active_refused) else None
                                for cl in cl_res.scalars().all():
                                    if lot_in.delivery_template:
                                        cl.auto_delivery_template = lot_in.delivery_template
                                    if not on_site:
                                        continue
                                    else:
                                        if lot_in.title:
                                            cl.source_lot_title = lot_in.title
                                        if lot_in.price is not None:
                                            cl.selling_price_rub = float(lot_in.price)
                                        if lot_in.description:
                                            cl.source_description = lot_in.description
                                        if set_active is not None:
                                            _sync_cloned_status(cl, 'activate' if set_active else 'deactivate', mass=False)
                                p_stmt = select(Product).where((Product.funpay_lot_id == lot_id) | (Product.funpay_lot_id == clean_id) | (Product.ggsel_offer_id == lot_id) | (Product.ggsel_offer_id == clean_id) | (Product.id == int(clean_id) if clean_id.isdigit() else False))
                                p_res = await db.execute(p_stmt)
                                for p in p_res.scalars().all():
                                    if lot_in.delivery_template:
                                        p.delivery_template = lot_in.delivery_template
                                    if not on_site:
                                        continue
                                    else:
                                        if lot_in.title:
                                            p.name = lot_in.title
                                            if account.marketplace == 'funpay' and p.funpay_title:
                                                    p.funpay_title = lot_in.title.strip()[:100]
                                        if lot_in.price is not None:
                                            p.price = float(lot_in.price)
                                        if lot_in.description:
                                            p.description = lot_in.description
                                        if set_active is not None:
                                            p.is_active = set_active
                                await db.commit()
                                if success:
                                    lot_mirror.edit_from(account_id, clean_id, lot_in, active_refused is None)
                                if not success:
                                    raise HTTPException(status_code=502, detail=lot_edit_errors.refusal_detail(error_msg))
                                else:
                                    if active_refused:
                                        return {'status': 'warning', 'success': False, 'lot_id': lot_id, 'error': active_refused, 'message': tr('Лот #{lot_id} сохранён, но не включён: {reason}', lot_id=lot_id, reason=active_refused)}
                                    else:
                                        return {'status': 'ok', 'success': True, 'lot_id': lot_id, 'error': None, 'message': tr('Лот #{lot_id} успешно обновлен', lot_id=lot_id)}
                except Exception as e:
                        logger.error(f'Error updating lot #{lot_id} on FunPay: {e}')
                        error_msg = str(e)
_funpay_nodes_cache: List[Dict[str, Any]] = []
_funpay_cache_timestamp: float = 0.0
async def _get_funpay_all_nodes() -> List[Dict[str, Any]]:
    # irreducible cflow, using cdg fallback
    global _funpay_cache_timestamp
    global _funpay_nodes_cache
    # ***<module>._get_funpay_all_nodes: Failure: Compilation Error
    if _funpay_nodes_cache and time.time() - _funpay_cache_timestamp < 3600:
        return _funpay_nodes_cache
        from app.connectors.funpay_html_helpers import parse_promo_nodes_html
        from app.core.shared_transport import get_shared_client
        client = get_shared_client()
        r = await client.get('https://funpay.com/', headers={'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64)'}, timeout=10.0)
        if r.status_code == 200:
            nodes = await asyncio.to_thread(parse_promo_nodes_html, r.text, tr('Лоты'))
            if nodes:
                _funpay_nodes_cache = nodes
                _funpay_cache_timestamp = time.time()
                return _funpay_nodes_cache
            except Exception as e:
                    logger.warning(f'Failed to fetch live FunPay promo nodes: {e}')
@router.get('/categories/search')
async def search_marketplace_categories(marketplace: str='ggsel', query: str | None=None, parent_id: int | None=None, db: AsyncSession=Depends(get_db)):
    if marketplace == 'ggsel':
        acc_stmt = select(MarketplaceAccount).where(MarketplaceAccount.marketplace == 'ggsel')
        acc_res = await db.execute(acc_stmt)
        acc = acc_res.scalars().first()
        if not acc:
            return {'categories': []}
        else:
            api_key = decrypt_secret(acc.credentials_encrypted)
            from app.connectors.ggsel_client import GGselClient
            client = GGselClient(api_key=api_key)
            if query:
                return {'categories': await category_search.ggsel_categories(client, query)}
            else:
                cats = await client.get_categories_by_parent(parent_id)
                return {'categories': cats}
    else:
        if marketplace == 'funpay':
            all_nodes = await _get_funpay_all_nodes()
            if query:
                return {'categories': category_search.funpay_nodes(all_nodes, query)}
            else:
                return {'categories': all_nodes[:100]}
        else:
            return {'categories': []}
@router.get('/funpay/games')
async def list_funpay_games(query: Optional[str]=None):
    from app.connectors.funpay import get_funpay_all_games
    games = await get_funpay_all_games()
    if query:
        return {'games': category_search.funpay_games(games, query)}
    else:
        return {'games': games}
@router.get('/funpay/nodes/{node_id}/schema')
async def get_node_schema_endpoint(node_id: str, db: AsyncSession=Depends(get_db)):
    from app.connectors.funpay import get_funpay_node_schema
    acc_stmt = select(MarketplaceAccount).where(MarketplaceAccount.marketplace == 'funpay')
    acc_res = await db.execute(acc_stmt)
    acc = acc_res.scalars().first()
    golden_key = decrypt_secret(acc.credentials_encrypted) if acc else None
    schema = await get_funpay_node_schema(node_id, golden_key=golden_key)
    return schema
@router.get('/plati/wizard')
async def plati_wizard_info():
    from app.services import plati_own_lot
    return await plati_own_lot.wizard_info()
@router.post('/plati/catalogue/refresh')
async def refresh_plati_catalogue():
    from app.services import plati_catalogue_sync
    plati_catalogue_sync.force_refresh()
    return plati_catalogue_sync.status()
@router.get('/plati/categories')
async def search_plati_categories(query: str=''):
    from app.services import plati_own_lot
    return await plati_own_lot.categories_payload(query)
@router.get('/plati/categories/{category_id}/attributes')
async def plati_category_attributes(category_id: int, account_id: int, db: AsyncSession=Depends(get_db)):
    from app.services import plati_cataloguer, plati_own_lot
    acc = await db.get(MarketplaceAccount, account_id)
    if acc is None or acc.marketplace != 'digiseller':
        raise HTTPException(status_code=404, detail=tr('Аккаунт Plati не найден — обновите страницу'))
    else:
        client = _plati_client(acc, decrypt_secret(acc.credentials_encrypted) or '', await _account_proxy_url(db, acc))
        attrs = await plati_cataloguer.game_attributes(client, category_id)
        if attrs is None:
            raise HTTPException(status_code=502, detail=tr('Plati не отдал поля этой страницы — попробуйте ещё раз'))
        else:
            return {'attributes': plati_own_lot.attributes_view(attrs)}
@router.get('/categories/resolve')
async def resolve_category(marketplace: str='ggsel', game_name: str=Query(..., description='Name of the game or item'), item_type: str=Query('gift', description='Item type: gift, key, or currency'), region: Optional[str]=Query(None, description='Target region (e.g. Россия, RU, Turkey, TR)'), variation: Optional[str]=Query(None, description='Variation/denomination (e.g. 575 RP, 1000 VP, Standard Edition)'), delivery_method: Optional[str]=Query(None, description='Delivery method (e.g. С заходом на аккаунт, По коду)'), db: AsyncSession=Depends(get_db)):
    if marketplace == 'ggsel':
        acc_stmt = select(MarketplaceAccount).where(MarketplaceAccount.marketplace == 'ggsel')
        acc_res = await db.execute(acc_stmt)
        acc = acc_res.scalars().first()
        if not acc:
            raise HTTPException(status_code=409, detail=tr('Подключите аккаунт GGSel — без него категорию не определить'))
        else:
            api_key = decrypt_secret(acc.credentials_encrypted)
            from app.connectors.ggsel_client import GGselClient
            client = GGselClient(api_key=api_key, proxy=await _account_proxy_url(db, acc))
            res = await client.resolve_leaf_category(game_name=game_name, item_type=item_type, region=region, variation=variation)
            return res
    else:
        if marketplace == 'funpay':
            from app.connectors.funpay import smart_resolve_funpay_lot
            acc_stmt = select(MarketplaceAccount).where(MarketplaceAccount.marketplace == 'funpay')
            acc_res = await db.execute(acc_stmt)
            acc = acc_res.scalars().first()
            golden_key = decrypt_secret(acc.credentials_encrypted) if acc else None
            res = await smart_resolve_funpay_lot(game_name=game_name, item_type=item_type, region=region, variation=variation, delivery_method=delivery_method, golden_key=golden_key)
            return res
@router.post('/accounts/{account_id}/raise-all')
async def raise_account_lots(account_id: int, db: AsyncSession=Depends(get_db)):
    from app.services.lot_raise_scheduler import LotRaiseScheduler
    account = await db.get(MarketplaceAccount, account_id)
    if not account:
        raise HTTPException(status_code=404, detail=tr('Аккаунт не найден — возможно, его удалили. Обновите страницу.'))
    else:
        if account.marketplace != 'funpay':
            raise HTTPException(status_code=400, detail=tr('Поднятие лотов есть только у FunPay'))
        else:
            res = await LotRaiseScheduler.raise_account(account, trigger='manual')
            return {'status': 'ok', 'raise_result': res, 'raise_status': LotRaiseScheduler.status(account)}
@router.get('/raise-status')
async def lots_raise_status(db: AsyncSession=Depends(get_db)):
    from app.services.lot_raise_scheduler import LotRaiseScheduler
    rows = await db.execute(select(MarketplaceAccount).where(MarketplaceAccount.marketplace == 'funpay'))
    return [LotRaiseScheduler.status(acc) for acc in rows.scalars().all()]
@router.delete('/accounts/{account_id}')
async def delete_account(account_id: int, delete_history: bool=False, db: AsyncSession=Depends(get_db)):
    # ***<module>.delete_account: Failure: Different control flow
    token = archive_scope.set('all')
    try:
        acc = await db.get(MarketplaceAccount, account_id)
        if not acc or acc.deleted_at is not None:
            raise HTTPException(status_code=404, detail=tr('Аккаунт не найден — возможно, его уже отключили. Обновите страницу.'))
        else:
            acc.deleted_at = datetime.now(timezone.utc)
            acc.is_active = False
            acc.status_message = tr('Отключён')
            if delete_history:
                conv_ids = select(ChatConversation.id).where(ChatConversation.marketplace_account_id == account_id)
                order_ids = select(Order.id).where(Order.marketplace_account_id == account_id)
                await db.execute(delete(ChatMessage).where(ChatMessage.conversation_id.in_(conv_ids)))
                await db.execute(delete(ChatMessage).where(ChatMessage.order_id.in_(order_ids)))
                await db.execute(delete(ChatConversation).where(ChatConversation.marketplace_account_id == account_id))
                await db.execute(delete(Review).where(Review.account_id == account_id))
                await db.execute(delete(FinanceOperation).where(FinanceOperation.account_id == account_id))
                await db.execute(delete(Order).where(Order.marketplace_account_id == account_id))
            await db.commit()
    except:
        pass
    archive_scope.reset(token)
    await funpay_auth_alert.clear_account(account_id, marketplace=acc.marketplace)
    lot_mirror.forget(account_id)
    service_health.forget_account(account_id)
    return {'message': 'Account disconnected', 'history_deleted': delete_history}
@router.post('/funpay/auto-detect-cookie')
async def auto_detect_funpay_cookie():
    # irreducible cflow, using cdg fallback
    # ***<module>.auto_detect_funpay_cookie: Failure: Compilation Error
    from app.connectors.funpay import FunPayConnector
    from app.services.cookie_extractor import extract_funpay_golden_key
    found = extract_funpay_golden_key()
    if not found:
        return {'status': 'not_found', 'message': tr('Куки golden_key не найдены. Убедитесь, что вкладка FunPay открыта и вы авторизованы на сайте.')}
    else:
        golden_key = found['golden_key']
        browser_source = found['browser']
        username = None
        user_id = None
        async with FunPayConnector(golden_key=golden_key) as connector:
            is_valid = await connector.authenticate()
            if is_valid:
                username = connector.username
                user_id = connector.user_id
                            return {'status': 'ok', 'golden_key': golden_key, 'browser': browser_source, 'username': username, 'user_id': user_id, 'message': tr('Куки успешно извлечены из {browser_source}', browser_source=browser_source)}
            except Exception as auth_err:
                    logger.warning(f'[Marketplaces] FunPay auto-detect auth failed: {auth_err}', exc_info=True)
@router.post('/funpay/connect-open-tab')
async def connect_open_chrome_tab():
    from app.services.browser.chrome_cdp_manager import ChromeCDPManager
    return await ChromeCDPManager.inspect_funpay_tab(port=9222, auto_launch=True)
router.include_router(ggsel_webhook_router)