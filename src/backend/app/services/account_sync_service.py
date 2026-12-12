# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/account_sync_service.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import logging
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.connectors.digiseller_client import DigisellerClient
from app.connectors.funpay import FunPayConnector
from app.connectors.ggsel_client import GGselClient
from app.core.background import spawn
from app.core.crypto import decrypt_secret
from app.core.i18n import tr, tr_in, tr_is
from app.db.session import async_session_factory
from app.models.marketplace_account import MarketplaceAccount
from app.models.order import Order
from app.models.product import Product
from app.models.proxy import Proxy
from app.services import funpay_auth_alert
from app.services.funpay_order_status import SUPPLIER_OWNED, note_supplier_refund, reread_status, set_status
from app.services.pre_panel_orders import mark_pre_panel_order
logger = logging.getLogger(__name__)
def digiseller_balance(bal: Dict[str, Any]) -> tuple[float, str]:
    def total(*keys: str) -> float:
        return round(sum((float(bal.get(k) or 0) for k in keys)), 2)
    usd = total('amount_t_free', 'amount_z_free')
    rub = total('amount_r_free')
    if usd == 0 and rub > 0:
        return (rub, 'RUB')
    else:
        return (usd, 'USD')
def merged_funpay_status(current: Optional[str], marketplace: Optional[str]) -> Optional[str]:
    if not marketplace or marketplace == current:
        return current
    else:
        if current in SUPPLIER_OWNED:
            return current
        else:
            if marketplace in ['completed', 'closed']:
                return 'completed'
            else:
                if marketplace == 'refunded':
                    return 'refunded'
                else:
                    if marketplace in ('paid', 'paid_waiting_delivery') and current in (None, 'failed', 'pending'):
                        return 'paid'
                    else:
                        return current
class AccountSyncService:
    @classmethod
    async def sync_account(cls, db: AsyncSession, account_id: int, quick_mode: bool=False) -> Dict[str, Any]:
        # irreducible cflow, using cdg fallback
        # ***<module>.AccountSyncService.sync_account: Failure: Different control flow
        account = await db.get(MarketplaceAccount, account_id)
        if not account:
            return {'status': 'error', 'message': tr('Аккаунт не найден')}
        else:
            if account.marketplace == 'funpay':
                if quick_mode:
                    return await cls._sync_funpay_account(db, account, quick_mode=True)
                else:
                    if account_id in cls._deep_sync_running:
                        return {'status': 'ok', 'message': tr('Синхронизация уже идёт')}
                    else:
                        cls._deep_sync_running.add(account_id)
            else:
                if account.marketplace == 'ggsel':
                    return await cls._sync_ggsel_account(db, account, quick_mode=quick_mode)
                else:
                    if account.marketplace == 'digiseller':
                        return await cls._sync_digiseller_account(db, account)
                    else:
                        account.last_sync_at = datetime.now(timezone.utc)
                        account.status_message = tr('Активен (API)')
                        await db.commit()
                        return {'status': 'ok', 'message': tr('{value} синхронизирован', value=account.marketplace.upper())}
            return await cls._sync_funpay_account(db, account, quick_mode=False)
            try:
                pass
            finally:
                cls._deep_sync_running.discard(account_id)
    @classmethod
    async def _sync_funpay_account(cls, db: AsyncSession, account: MarketplaceAccount, quick_mode: bool=False) -> Dict[str, Any]:
        # irreducible cflow, using cdg fallback
        # ***<module>.AccountSyncService._sync_funpay_account: Failure: Different control flow
        golden_key = decrypt_secret(account.credentials_encrypted)
        if not golden_key:
            account.status_message = tr('Ошибка: пустой ключ golden_key')
            await db.commit()
            return {'status': 'error', 'message': tr('Пустой ключ авторизации')}
        else:
            proxy_url = None
            if account.proxy_id:
                proxy = await db.get(Proxy, account.proxy_id)
                if proxy:
                    pw = decrypt_secret(proxy.password_encrypted) if proxy.password_encrypted else ''
                    auth = f'{proxy.username}:{pw}@' if proxy.username and pw else ''
                    proxy_url = f'{proxy.protocol}://{auth}{proxy.host}:{proxy.port}'
            async with FunPayConnector(golden_key=golden_key, proxy=proxy_url) as connector:
                pass
            profile = await connector.get_profile_and_balance()
            await funpay_auth_alert.observe_profile(account, profile)
            if not profile.get('authenticated'):
                account.status_message = tr('Ошибка: {value}', value=profile.get('error', tr('Не удалось авторизоваться')))
                account.last_sync_at = datetime.now(timezone.utc)
                await db.commit()
                return {'status': 'error', 'message': account.status_message}
                username = profile.get('username')
                user_id = profile.get('user_id')
                balance = profile.get('balance', 0.0)
                currency = profile.get('currency', 'RUB')
                account.seller_id = str(user_id) if user_id else account.seller_id
                if username:
                    account.name = f'FunPay: {username}'
                if profile.get('avatar_url'):
                    account.avatar_url = profile['avatar_url']
                account.balance = balance
                account.currency = currency
                account.status_message = tr('Активен • Синхронизирован')
                account.last_sync_at = datetime.now(timezone.utc)
                if quick_mode:
                    await db.commit()
                    await db.refresh(account)
                    spawn(cls._background_deep_sync(account.id), name=f'account-deep-sync-{account.id}')
                    return {'status': 'ok', 'username': username, 'seller_id': user_id, 'balance': balance, 'currency': currency, 'active_orders_count': profile.get('active_orders_count', 0), 'synced_orders_count': 0, 'synced_lots_count': 0}
                    synced_orders_count = 0
                    try:
                        fp_orders = await connector.fetch_all_orders(max_pages=2, limit=50)
                        if fp_orders:
                            ext_ids = [str(o['external_order_id']).strip().lstrip('#') for o in fp_orders if o.get('external_order_id')]
                            existing_orders_map = {}
                            if ext_ids:
                                all_id_variants = ext_ids + [f'#{i}' for i in ext_ids] + [f'fp-{i}' for i in ext_ids]
                                stmt = select(Order).where(Order.marketplace == 'funpay', Order.external_order_id.in_(all_id_variants))
                                existing_res = await db.execute(stmt)
                                for ex_ord in existing_res.scalars().all():
                                    clean_k = ex_ord.external_order_id.lstrip('#').replace('fp-', '')
                                    existing_orders_map[clean_k] = ex_ord
                            for fp_ord in reversed(fp_orders):
                                ext_id = str(fp_ord['external_order_id']).strip().lstrip('#')
                                existing = existing_orders_map.get(ext_id)
                                order_created_at = fp_ord.get('created_at') or datetime.now(timezone.utc)
                                ord_status = fp_ord.get('status') or 'paid'
                                if not existing:
                                    new_order = Order(external_order_id=ext_id, marketplace='funpay', marketplace_account_id=account.id, customer_name=fp_ord.get('customer_name', tr('Покупатель')), product_name=fp_ord.get('title', tr('Товар FunPay')), subcategory=fp_ord.get('subcategory'), order_date_str=fp_ord.get('order_date_str'), total_price=float(fp_ord.get('price', 0.0) or 0.0), currency=currency, status=ord_status, created_at=order_created_at)
                                    mark_pre_panel_order(new_order, account, order_created_at)
                                    db.add(new_order)
                                    existing_orders_map[ext_id] = new_order
                                    synced_orders_count += 1
                                    continue
                                else:
                                    existing.external_order_id = ext_id
                                    if fp_ord.get('title'):
                                        existing.product_name = fp_ord['title']
                                    if fp_ord.get('subcategory'):
                                        existing.subcategory = fp_ord['subcategory']
                                    if fp_ord.get('order_date_str'):
                                        existing.order_date_str = fp_ord['order_date_str']
                                    if order_created_at:
                                        existing.created_at = order_created_at
                                    if fp_ord.get('price') is not None:
                                        existing.total_price = float(fp_ord['price'])
                                    if (not existing.customer_name or tr_is('Покупатель', existing.customer_name) or tr_is('Покупатель FunPay', existing.customer_name)) and fp_ord.get('customer_name'):
                                            existing.customer_name = fp_ord['customer_name']
                                    await reread_status(db, existing)
                                    set_status(existing, merged_funpay_status(existing.status, fp_ord.get('status')))
                                    if fp_ord.get('status') == 'refunded':
                                        note_supplier_refund(existing)
                                    synced_orders_count += 1
                    except Exception as e:
                        logger.warning(f'Failed to sync orders for FunPay account #{account.id}: {e}')
                    synced_lots_count = 0
                    try:
                        fp_lots = await connector.fetch_my_lots()
                        if fp_lots:
                            lot_ids = [str(lot.get('lot_id')) for lot in fp_lots if lot.get('lot_id')]
                            existing_lots_map = {}
                            if lot_ids:
                                stmt_p = select(Product).where(Product.funpay_lot_id.in_(lot_ids))
                                res_p = await db.execute(stmt_p)
                                for p in res_p.scalars().all():
                                    existing_lots_map[p.funpay_lot_id] = p
                            for lot in fp_lots:
                                lot_id_str = str(lot.get('lot_id') or '')
                                if not lot_id_str:
                                    continue
                                else:
                                    existing_p = existing_lots_map.get(lot_id_str)
                                    if not existing_p:
                                        new_prod = Product(name=lot.get('title', tr('Лот FunPay')), description=lot.get('description', ''), category=lot.get('category', tr('Разное')), price=lot.get('price', 0.0), currency=currency, is_active=lot.get('is_active', True), auto_delivery=lot.get('auto_delivery', False), funpay_lot_id=lot_id_str, funpay_node_id=str(lot.get('node_id') or ''))
                                        db.add(new_prod)
                                        existing_lots_map[lot_id_str] = new_prod
                                        synced_lots_count += 1
                                    else:
                                        existing_p.name = lot.get('title') or existing_p.name
                                        existing_p.price = lot.get('price', existing_p.price)
                                        if not existing_p.own_stock:
                                            existing_p.category = lot.get('category') or existing_p.category
                                            existing_p.auto_delivery = lot.get('auto_delivery', existing_p.auto_delivery)
                                        if lot.get('node_id'):
                                            existing_p.funpay_node_id = str(lot['node_id'])
                                        synced_lots_count += 1
                    except Exception as e:
                        logger.warning(f'Failed to sync lots for FunPay account #{account.id}: {e}')
                    await db.commit()
                    await db.refresh(account)
                    return {'status': 'ok', 'username': username, 'seller_id': user_id, 'balance': balance, 'currency': currency, 'active_orders_count': profile.get('active_orders_count', 0), 'synced_orders_count': synced_orders_count, 'synced_lots_count': synced_lots_count}
    @classmethod
    async def _sync_ggsel_account(cls, db: AsyncSession, account: MarketplaceAccount, quick_mode: bool=False) -> Dict[str, Any]:
        # ***<module>.AccountSyncService._sync_ggsel_account: Failure: Different control flow
        api_key = decrypt_secret(account.credentials_encrypted)
        if not api_key:
            account.status_message = tr('Ошибка: пустой API ключ GGsel')
            await db.commit()
            return {'status': 'error', 'message': tr('Пустой API ключ GGsel')}
        else:
            proxy_url = None
            if account.proxy_id:
                proxy = await db.get(Proxy, account.proxy_id)
                if proxy:
                    pw = decrypt_secret(proxy.password_encrypted) if proxy.password_encrypted else ''
                    auth = f'{proxy.username}:{pw}@' if proxy.username and pw else ''
                    proxy_url = f'{proxy.protocol}://{auth}{proxy.host}:{proxy.port}'
            client = GGselClient(api_key=api_key, proxy=proxy_url, seller_id=account.seller_id)
            try:
                seller_ident = await client.resolve_seller_identity(account.seller_id)
                if seller_ident:
                    if seller_ident.get('seller_id'):
                        account.seller_id = str(seller_ident['seller_id'])
                        client.seller_id = int(seller_ident['seller_id'])
                    if seller_ident.get('username'):
                        account.name = f"GGsel: {seller_ident['username']}"
                    if seller_ident.get('balance') is not None:
                        account.balance = round(float(seller_ident['balance']), 2)
                    if seller_ident.get('currency'):
                        account.currency = seller_ident['currency']
                    if seller_ident.get('avatar_url'):
                        account.avatar_url = seller_ident['avatar_url']
                    account.status_message = tr('Активен • {value}', value=seller_ident.get('username') or '#' + str(account.seller_id))
            except Exception as id_err:
                logger.debug(f'GGsel resolve_seller_identity note: {id_err}')
            test_res = await client.test_connection()
            if not test_res.get('success'):
                account.status_message = tr('Ошибка: {value}', value=test_res.get('message', tr('Не удалось связаться с GGsel API')))
                account.last_sync_at = datetime.now(timezone.utc)
                await db.commit()
                return {'status': 'error', 'message': account.status_message}
            else:
                prof = test_res.get('profile')
                if prof:
                    username = prof.get('username')
                    if username:
                        account.name = f'GGsel: {username}'
                    if prof.get('avatar_url'):
                        account.avatar_url = prof['avatar_url']
                    if prof.get('seller_id'):
                        account.seller_id = str(prof['seller_id'])
                    if prof.get('balance') is not None:
                        account.balance = round(float(prof['balance']), 2)
                    if prof.get('currency'):
                        account.currency = prof['currency']
                    account.status_message = tr('Активен • {value}', value=username or tr('Синхронизирован'))
                else:
                    if not account.status_message or tr_in('Ошибка', account.status_message):
                        account.status_message = tr('Активен • GGsel API')
                account.last_sync_at = datetime.now(timezone.utc)
                if quick_mode:
                    await db.commit()
                    await db.refresh(account)
                    spawn(cls._background_deep_sync(account.id), name=f'account-deep-sync-{account.id}')
                    return {'status': 'ok', 'message': tr('GGsel синхронизирован ({name})', name=account.name), 'username': account.name.replace('GGsel: ', '').replace('GGsel: #', ''), 'seller_id': account.seller_id, 'balance': account.balance, 'currency': account.currency, 'synced_offers_count': 0, 'synced_orders_count': 0}
                else:
                    synced_offers_count = 0
                    try:
                        offers = await client.list_offers()
                        if offers:
                            offer_ids = [str(off.get('id') or off.get('offer_id') or '') for off in offers if off.get('id') or off.get('offer_id')]
                            existing_offers_map = {}
                            if offer_ids:
                                stmt_p = select(Product).where(Product.ggsel_offer_id.in_(offer_ids))
                                res_p = await db.execute(stmt_p)
                                for p in res_p.scalars().all():
                                    existing_offers_map[p.ggsel_offer_id] = p
                            for off in offers:
                                off_id = str(off.get('id') or off.get('offer_id') or '')
                                if not off_id:
                                    continue
                                else:
                                    existing_p = existing_offers_map.get(off_id)
                                    cat_data = off.get('category')
                                    if isinstance(cat_data, dict):
                                        cat = cat_data.get('title') or tr('GGsel Товары')
                                    else:
                                        cat = str(cat_data or tr('GGsel Товары'))
                                    name = off.get('title_ru') or off.get('title_en') or off.get('name') or off.get('title') or f'GGsel Offer #{off_id}'
                                    price = float(off.get('price') or 0.0)
                                    is_active = off.get('status') == 'active' or off.get('state') == 'active' or off.get('is_active', True)
                                    if not existing_p:
                                        new_prod = Product(name=name, category=cat, price=price, currency='RUB', is_active=is_active, auto_delivery=True, ggsel_offer_id=off_id)
                                        db.add(new_prod)
                                        existing_offers_map[off_id] = new_prod
                                        synced_offers_count += 1
                                        continue
                                    else:
                                        existing_p.name = name
                                        existing_p.price = price
                                        if not existing_p.own_stock or not existing_p.hidden_by_stock:
                                            existing_p.is_active = is_active
                                        synced_offers_count += 1
                    except Exception as e:
                        logger.warning(f'Failed to sync GGsel offers for account #{account.id}: {e}')
                    synced_orders_count = 0
                    try:
                        from app.services.order_sync_watcher import OrderSyncWatcher
                        n_cnt, f_cnt = await OrderSyncWatcher._sync_ggsel_orders(db, account)
                        synced_orders_count = n_cnt
                    except Exception as e:
                        logger.warning(f'Failed to sync GGsel orders for account #{account.id}: {e}')
                    await db.commit()
                    await db.refresh(account)
                    return {'status': 'ok', 'message': tr('GGsel синхронизирован ({name})', name=account.name), 'username': account.name.replace('GGsel: ', '').replace('GGsel: #', ''), 'seller_id': account.seller_id, 'balance': account.balance, 'currency': account.currency, 'synced_offers_count': synced_offers_count, 'synced_orders_count': synced_orders_count}
    @classmethod
    async def _sync_digiseller_account(cls, db: AsyncSession, account: MarketplaceAccount) -> Dict[str, Any]:
        api_key = decrypt_secret(account.credentials_encrypted)
        raw_sid = str(account.seller_id or '').strip()
        seller_id = int(raw_sid) if raw_sid.isdigit() else 0
        if not api_key or not seller_id:
            account.status_message = tr('Ошибка: укажите Seller ID и API ключ Digiseller')
            await db.commit()
            return {'status': 'error', 'message': tr('Не указан Seller ID или API ключ Digiseller')}
        else:
            proxy_url = None
            if account.proxy_id:
                proxy = await db.get(Proxy, account.proxy_id)
                if proxy:
                    pw = decrypt_secret(proxy.password_encrypted) if proxy.password_encrypted else ''
                    auth = f'{proxy.username}:{pw}@' if proxy.username and pw else ''
                    proxy_url = f'{proxy.protocol}://{auth}{proxy.host}:{proxy.port}'
            client = DigisellerClient(seller_id=seller_id, api_key=api_key, proxy=proxy_url)
            test_res = await client.test_connection()
            if not test_res.get('success'):
                account.status_message = tr('Ошибка: {value}', value=test_res.get('message', tr('Не удалось связаться с Digiseller API')))
                account.last_sync_at = datetime.now(timezone.utc)
                await db.commit()
                return {'status': 'error', 'message': account.status_message}
            else:
                account.status_message = tr('Активен • Digiseller API')
                account.last_sync_at = datetime.now(timezone.utc)
                bal = await client.fetch_balance()
                if bal:
                    account.balance, account.currency = digiseller_balance(bal)
                if not account.name or account.name == 'Digiseller Магазин':
                    account.name = f'Plati/Digiseller #{seller_id}'
                await db.commit()
                await db.refresh(account)
                return {'status': 'ok', 'message': tr('Digiseller API синхронизирован')}
    _deep_sync_running: set[int] = set()
    @classmethod
    async def _background_deep_sync(cls, account_id: int):
        # irreducible cflow, using cdg fallback
        # ***<module>.AccountSyncService._background_deep_sync: Failure: Different control flow
        if account_id in cls._deep_sync_running:
            logger.info(f'Background deep sync for account #{account_id} is already running, skipped')
            return
        else:
            cls._deep_sync_running.add(account_id)
            await cls._run_deep_sync(account_id)
            try:
                pass
            finally:
                cls._deep_sync_running.discard(account_id)
    @classmethod
    async def _run_deep_sync(cls, account_id: int):
        # irreducible cflow, using cdg fallback
        # ***<module>.AccountSyncService._run_deep_sync: Failure: Compilation Error
        async with async_session_factory() as db:
            account = await db.get(MarketplaceAccount, account_id)
            if not account or not account.is_active:
                return
                if account.marketplace == 'funpay':
                    await cls._sync_funpay_account(db, account, quick_mode=False)
                else:
                    if account.marketplace == 'ggsel':
                        await cls._sync_ggsel_account(db, account, quick_mode=False)
                    else:
                        if account.marketplace == 'digiseller':
                            await cls._sync_digiseller_account(db, account)
                logger.info(f'Background deep sync completed successfully for account #{account_id} ({account.marketplace})')
            except Exception as e:
                    logger.warning(f'Background deep sync failed for account #{account_id}: {e}', exc_info=True)
    @classmethod
    async def sync_all_active_accounts(cls) -> List[Dict[str, Any]]:
        results = []
        async with async_session_factory() as db:
            stmt = select(MarketplaceAccount).where(MarketplaceAccount.is_active == True)
            res = await db.execute(stmt)
            accounts = res.scalars().all()
            for acc in accounts:
                try:
                    res_sync = await cls.sync_account(db, acc.id)
                    results.append({'account_id': acc.id, 'result': res_sync})
                except Exception as e:
                    logger.error(f'Error syncing account #{acc.id}: {e}')
                    results.append({'account_id': acc.id, 'error': str(e)})
                else:
                    pass
        return results