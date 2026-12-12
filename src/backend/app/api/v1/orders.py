# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/api/v1/orders.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import asyncio
import logging
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel
from sqlalchemy import ColumnElement, delete, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload
from app.api.deps import get_current_active_user
from app.core.config import settings
from app.core.i18n import owner_lang, tr, tr_is, use_lang
from app.core.local_request import is_local_request
from app.db.session import get_db
from app.models.order import Order, OrderStatus
from app.models.user import User
from app.plugins import smm_manual_close
from app.schemas.order import ManualDeliveryRequest, OrderCreate, OrderOut, OrderStatusUpdate
from app.services import order_part as _order_part
from app.services.delivery_engine import DeliveryEngine
from app.services.order_cover import fresh_covers
from app.services.order_reviews import fill_reviews
router = APIRouter(prefix='/orders', tags=['orders'])
logger = logging.getLogger(__name__)
DELETE_GUARD = timedelta(hours=6)
_DELETE_ANY_AGE = (OrderStatus.REFUNDED.value,)
def _too_fresh_to_delete(order: Order) -> bool:
    if order.status in _DELETE_ANY_AGE or order.created_at is None:
        return False
    else:
        created = order.created_at if order.created_at.tzinfo else order.created_at.replace(tzinfo=timezone.utc)
        return datetime.now(timezone.utc) - created < DELETE_GUARD
_REDELIVER_STATUSES = (OrderStatus.PENDING.value, OrderStatus.PAID.value, OrderStatus.WAITING_BUYER_INPUT.value)
_PAID_OUT_STATUSES = (OrderStatus.SUPPLIER_PROCESSING.value, OrderStatus.DELIVERED.value, OrderStatus.COMPLETED.value)
def _already_paid_out(order: Order) -> bool:
    return bool(order.status in _PAID_OUT_STATUSES or order.delivery_payload_delivered or order.supplier_order_id or order.delivered_item_id)
@router.get('', response_model=List[OrderOut])
@router.get('/', response_model=List[OrderOut])
async def list_orders(marketplace: Optional[str]=None, status_filter: Optional[str]=Query(None, alias='status'), part: Optional[str]=Query(None, pattern='^(all|own|supplier)$'), limit: int=Query(5000, ge=1, le=50000), offset: int=0, db: AsyncSession=Depends(get_db)):
    query = select(Order).options(selectinload(Order.product)).order_by(Order.created_at.desc(), Order.id.desc()).offset(offset).limit(limit)
    if marketplace:
        query = query.where(Order.marketplace == marketplace)
    if status_filter:
        query = query.where(Order.status == status_filter)
    orders = (await db.execute(query)).scalars().all()
    index = await _order_part.load_supplier_lot_index(db)
    wanted = _order_part.parse_part(part)
    kept = [(o, p) for o, p in ((o, _order_part.part_of_order(index, o)) for o in orders) if wanted is None or p == wanted]
    covers = await fresh_covers(db, [o for o, _ in kept])
    outs = []
    for o, o_part in kept:
        out = OrderOut.model_validate(o)
        out.part, out.plugin_id = (o_part, _order_part.plugin_id_of_order(index, o))
        out.product_image_url = covers.get(o.id, out.product_image_url)
        out.product_name = (o.product.name if o.product else o.product_name) or tr('Товар FunPay')
        outs.append(out)
    await fill_reviews(db, outs)
    return outs
@router.post('/simulate', response_model=OrderOut)
async def simulate_purchase(order_in: OrderCreate, request: Request, db: AsyncSession=Depends(get_db)):
    if settings.ENVIRONMENT != 'development' or not is_local_request(request):
        raise HTTPException(status_code=404, detail='Not Found')
    else:
        order, payload = await DeliveryEngine.process_order(db=db, external_order_id=order_in.external_order_id or f'SIM-{uuid.uuid4().hex[:8].upper()}', marketplace=order_in.marketplace, product_id=order_in.product_id, customer_id=order_in.customer_id or 'cust_test_123', customer_name=order_in.customer_name or 'Buyer_Test', total_price=order_in.total_price, currency=order_in.currency, marketplace_account_id=order_in.marketplace_account_id)
        product_name = order.product.name if order.product else None
        out = OrderOut.model_validate(order)
        out.product_name = product_name
        return out
@router.post('/{order_id}/confirm-manual', response_model=OrderOut)
async def confirm_manual_delivery(order_id: int, request: Optional[ManualDeliveryRequest]=None, db: AsyncSession=Depends(get_db)):
    order = await db.get(Order, order_id)
    if not order:
        raise HTTPException(status_code=404, detail=tr('Заказ не найден — обновите страницу.'))
    else:
        if order.status == OrderStatus.RESERVING.value:
            raise HTTPException(status_code=409, detail=tr('Заказ сейчас выдаётся автоматически — подождите минуту'))
        else:
            if order.status == OrderStatus.SUPPLIER_PROCESSING.value:
                raise HTTPException(status_code=409, detail=tr('Поставщик ещё выдаёт этот заказ — дождитесь его ответа, панель сама закроет заказ'))
            else:
                if order.status == OrderStatus.REFUNDED.value:
                    raise HTTPException(status_code=409, detail=tr('Деньги по заказу возвращены покупателю — выдавать не нужно'))
                else:
                    text = (request.custom_payload or '').strip() if request else ''
                    with use_lang(owner_lang()):
                        default_msg = tr('Выдано продавцом вручную')
                    delivered_msg = text or default_msg
                    if text:
                        sent = False
                        try:
                            from app.services import marketplace_delivery
                            sent = await marketplace_delivery.engine()._deliver_to_marketplace(db, order, text)
                        except Exception as e:
                            logger.warning(f'Failed to deliver the manual payload to marketplace chat for order #{order.id}: {e}', exc_info=True)
                        if not sent:
                            order.status = OrderStatus.REQUIRES_MANUAL.value
                            order.requires_manual = True
                            order.error_message = tr('Площадка не приняла текст выдачи — отправьте его покупателю в чате сами')
                            await db.commit()
                            raise HTTPException(status_code=502, detail=tr('Площадка не приняла текст выдачи — отправьте его покупателю в чате сами'))
                    order.status = OrderStatus.COMPLETED.value
                    order.requires_manual = False
                    order.error_message = None
                    order.delivery_payload_delivered, order.delivered_by_hand = (delivered_msg, True)
                    await smm_manual_close.close_by_hand(db, order.id)
                    await db.commit()
                    await db.refresh(order)
                    await _broadcast_delivered(order, delivered_msg)
                    await _order_part.fill_order_parts(db, [order])
                    return OrderOut.model_validate(order)
@router.patch('/{order_id}/status', response_model=OrderOut)
async def set_order_status(order_id: int, payload: OrderStatusUpdate, db: AsyncSession=Depends(get_db)):
    order = await db.get(Order, order_id)
    if not order:
        raise HTTPException(status_code=404, detail=tr('Заказ не найден — обновите страницу.'))
    else:
        new_status = payload.status.value
        if OrderStatus.RESERVING.value in (new_status, order.status):
            raise HTTPException(status_code=409, detail=tr('Заказ сейчас выдаётся — дождитесь конца выдачи'))
        else:
            if new_status in _REDELIVER_STATUSES and _already_paid_out(order):
                raise HTTPException(status_code=409, detail=tr('Товар по заказу уже выдан или куплен у поставщика: в этом статусе панель выдала бы его заново'))
            else:
                order.status = new_status
                order.requires_manual = new_status == OrderStatus.REQUIRES_MANUAL.value
                if new_status in [OrderStatus.DELIVERED.value, OrderStatus.COMPLETED.value, OrderStatus.REFUNDED.value]:
                    order.error_message = None
                    await smm_manual_close.close_by_hand(db, order.id)
                await db.commit()
                await db.refresh(order)
                await _order_part.fill_order_parts(db, [order])
                logger.info(f'[Orders] Order #{order.id} status set to \'{new_status}\' manually (buyer not notified)')
                return OrderOut.model_validate(order)
NOT_PURCHASED_DETAIL = tr('Товар ещё не куплен у поставщика — используйте «Купить заново»')
RESEND_MARKETPLACES = ('funpay', 'ggsel')
async def _broadcast_delivered(order: Order, delivery_message: str) -> None:
    # irreducible cflow, using cdg fallback
    try:
        from app.api.websocket import ws_manager
        await ws_manager.broadcast('order_delivered', {'order_id': order.id, 'external_order_id': order.external_order_id, 'marketplace': order.marketplace, 'product_name': order.product_name, 'price': order.total_price, 'currency': order.currency or 'RUB', 'customer': order.customer_name or tr('Покупатель'), 'delivery_message': delivery_message})
    except Exception as e:
        logger.warning(f'Failed to broadcast order_delivered websocket for order #{order.id}: {e}', exc_info=True)
@router.post('/{order_id}/redeliver')
async def redeliver_order(order_id: int, request: ManualDeliveryRequest, db: AsyncSession=Depends(get_db)):
    order = await db.get(Order, order_id)
    if not order:
        raise HTTPException(status_code=404, detail=tr('Заказ не найден — обновите страницу.'))
    else:
        if order.status == OrderStatus.REFUNDED.value:
            raise HTTPException(status_code=409, detail=tr('Деньги по заказу возвращены покупателю — выдавать не нужно'))
        else:
            if request.custom_payload:
                out = await confirm_manual_delivery(order_id, request, db)
                return {'message': tr('Товар повторно отправлен покупателю'), 'status': out.status, 'payload': request.custom_payload}
            else:
                from app.services import marketplace_delivery
                if order.status == OrderStatus.RESERVING.value:
                    raise HTTPException(status_code=409, detail=tr('Заказ сейчас обрабатывается — повторите позже'))
                else:
                    if order.marketplace not in RESEND_MARKETPLACES:
                        raise HTTPException(status_code=400, detail=tr('Повторная отправка для площадки {marketplace} не поддерживается', marketplace=order.marketplace))
                    else:
                        message = await marketplace_delivery.engine().purchased_delivery_message(db, order)
                        if not message:
                            raise HTTPException(status_code=409, detail=NOT_PURCHASED_DETAIL)
                        else:
                            success, final_msg, err = await marketplace_delivery.engine().resend_purchased(db, order)
                            if not success:
                                raise HTTPException(status_code=502, detail=err or tr('Не удалось отправить товар покупателю'))
                            else:
                                await _broadcast_delivered(order, final_msg)
                                return {'message': tr('Товар повторно отправлен покупателю'), 'status': order.status, 'payload': final_msg}
@router.get('/{order_id}/stock-quote')
async def stock_quote(order_id: int, db: AsyncSession=Depends(get_db)):
    from app.services import order_stock_issue
    order = await db.get(Order, order_id)
    if not order:
        raise HTTPException(status_code=404, detail=tr('Заказ не найден — обновите страницу.'))
    else:
        return await order_stock_issue.quote(db, order)
@router.post('/{order_id}/stock-issue')
async def stock_issue(order_id: int, db: AsyncSession=Depends(get_db)):
    from app.api.v1.marketplaces import _account_proxy_url
    from app.models.marketplace_account import MarketplaceAccount
    from app.services import order_stock_issue
    from app.services.stock_links import StockLinkError
    order = await db.get(Order, order_id)
    if not order:
        raise HTTPException(status_code=404, detail=tr('Заказ не найден — обновите страницу.'))
    else:
        account = await db.get(MarketplaceAccount, order.marketplace_account_id) if order.marketplace_account_id else None
        proxy_url = await _account_proxy_url(db, account) if account else None
        try:
            payload = await order_stock_issue.issue(db, order, proxy_url)
        except StockLinkError as e:
            raise HTTPException(status_code=409, detail=str(e)) from e
        await _broadcast_delivered(order, payload)
        return {'message': tr('Товар выдан со склада и отправлен покупателю'), 'status': order.status}
def _repurchase_block_reason(order: Order) -> Optional[str]:
    if order.status == OrderStatus.REFUNDED.value:
        return tr('Деньги по заказу возвращены покупателю — выдавать не нужно')
    else:
        if order.status in (OrderStatus.COMPLETED.value, OrderStatus.DELIVERED.value):
            return tr('Заказ уже выполнен — используйте «Перевыдать»')
        else:
            if order.supplier_payload_encrypted:
                return tr('По заказу уже есть закупка у поставщика — повторная покупка запрещена. Используйте «Перевыдать» или проверьте кабинет Nova')
            else:
                if order.delivery_payload_delivered:
                    return tr('По заказу уже выдан товар — используйте «Перевыдать»')
                else:
                    if order.status == OrderStatus.RESERVING.value:
                        return tr('Заказ сейчас обрабатывается — повторите позже')
                    else:
                        return None
class RefundRequest(BaseModel):
    amount: Optional[float] = None
    expected_charge: float
    confirm: bool = False
@router.get('/{order_id}/site-details')
async def site_details(order_id: int, db: AsyncSession=Depends(get_db)):
    from app.services import site_order_details
    order = await db.get(Order, order_id)
    if not order:
        raise HTTPException(status_code=404, detail=tr('Заказ не найден — обновите страницу.'))
    else:
        return await site_order_details.details(db, order)
@router.get('/{order_id}/refund-quote')
async def refund_quote(order_id: int, amount: Optional[float]=None, db: AsyncSession=Depends(get_db)):
    from app.services import refund_service
    order = await db.get(Order, order_id)
    if not order:
        raise HTTPException(status_code=404, detail=tr('Заказ не найден — обновите страницу.'))
    else:
        try:
            return await refund_service.quote(db, order, amount)
        except refund_service.RefundError as e:
            raise HTTPException(status_code=400, detail=str(e)) from e
@router.post('/{order_id}/refund')
async def refund_order(order_id: int, req: RefundRequest, db: AsyncSession=Depends(get_db)):
    from app.services import refund_service
    if not req.confirm:
        raise HTTPException(status_code=400, detail=tr('Возврат не подтверждён'))
    else:
        order = await db.get(Order, order_id)
        if not order:
            raise HTTPException(status_code=404, detail=tr('Заказ не найден — обновите страницу.'))
        else:
            try:
                return await refund_service.refund(db, order, req.amount, req.expected_charge)
            except refund_service.RefundError as e:
                raise HTTPException(status_code=409, detail=str(e)) from e
@router.get('/{order_id}/repurchase-quote')
async def repurchase_quote(order_id: int, db: AsyncSession=Depends(get_db)):
    order = await db.get(Order, order_id)
    if not order:
        raise HTTPException(status_code=404, detail=tr('Заказ не найден — обновите страницу.'))
    else:
        from app.services.lot_resolver import resolve_cloned_lot
        block_reason = _repurchase_block_reason(order)
        wholesale_rub = None
        if not block_reason:
            cl_lot, _ = await resolve_cloned_lot(db, order)
            if cl_lot and (cl_lot.wholesale_cost_rub or 0) > 0:
                    wholesale_rub = round(float(cl_lot.wholesale_cost_rub), 2)
        from app.models.product import Product
        from app.plugins import catalog
        from app.services import plugin_dispatch
        quote = {'can_repurchase': block_reason is None, 'reason': block_reason, 'wholesale_rub': wholesale_rub}
        product = await db.get(Product, order.product_id) if order.product_id else None
        plugin_id = catalog.plugin_id_of(product) if product else None
        if plugin_id:
            if quote['can_repurchase'] and order.supplier_order_id:
                quote['can_repurchase'] = False
                quote['reason'] = tr('По заказу уже есть заказ у поставщика ({supplier_order}) — повторная покупка заблокирована, проверьте его в кабинете поставщика', supplier_order=order.supplier_order_id)
            else:
                if quote['can_repurchase'] and order.marketplace not in ['ggsel', 'funpay']:
                        quote['can_repurchase'] = False
                        quote['reason'] = tr('Покупка заново для площадки {marketplace} не поддерживается', marketplace=order.marketplace)
            plugin = catalog.get(plugin_id)
            quote['plugin_title'] = plugin.manifest.title if plugin else plugin_id
            quote['plugin_title_en'] = plugin.manifest.title_en if plugin else plugin_id
            quote['can_clear_plugin_mark'] = await plugin_dispatch.mark_clearable(db, order)
        return quote
@router.post('/{order_id}/clear-plugin-mark')
async def clear_plugin_mark(order_id: int, db: AsyncSession=Depends(get_db)) -> Dict[str, Any]:
    # ***<module>.clear_plugin_mark: Failure: Different control flow
    from app.services import plugin_dispatch
    order = await db.get(Order, order_id)
    if not order:
        raise HTTPException(status_code=404, detail=tr('Заказ не найден — обновите страницу.'))
    else:
        if not await plugin_dispatch.clear_mark(db, order):
            raise HTTPException(status_code=409, detail=tr('Блок снимается только с заказа плагина, у которого нет заказа у поставщика'))
@router.post('/{order_id}/repurchase')
async def repurchase_order(order_id: int, request: Optional[ManualDeliveryRequest]=None, db: AsyncSession=Depends(get_db)):
    # irreducible cflow, using cdg fallback
    # ***<module>.repurchase_order: Failure: Compilation Error
    order = await db.get(Order, order_id)
    if not order:
        raise HTTPException(status_code=404, detail=tr('Заказ не найден — обновите страницу.'))
    from app.services import marketplace_delivery
    from app.services.lot_resolver import resolve_cloned_lot
    from app.services.order_sync_watcher import OrderSyncWatcher
    block_reason = _repurchase_block_reason(order)
    if block_reason:
        raise HTTPException(status_code=409, detail=block_reason)
    if order.marketplace == 'ggsel':
        from app.connectors.ggsel_client import GGselClient
        from app.core.crypto import decrypt_secret
        from app.models.marketplace_account import MarketplaceAccount
        item_id = str(order.external_product_id or '').strip()
        options = []
        prod_name = str(order.product_name or '')
        cnt_goods, unit_goods = (1.0, '')
        if order.marketplace_account_id:
            acc = await db.get(MarketplaceAccount, order.marketplace_account_id)
            raw_key = decrypt_secret(acc.credentials_encrypted) if acc and acc.credentials_encrypted else None
            clean_inv_id = str(order.external_order_id or '').replace('gg-', '').replace('gg_', '').strip()
            if acc and raw_key and clean_inv_id.isdigit():
                        try:
                            details = await GGselClient(api_key=raw_key).fetch_order_info(clean_inv_id, seller_id=acc.seller_id)
                            if details:
                                raw_opts = details.get('options') or details.get('custom_options') or details.get('params') or []
                                if isinstance(raw_opts, dict):
                                    options = list(raw_opts.values())
                                else:
                                    if isinstance(raw_opts, list):
                                        options = raw_opts
                                if not item_id:
                                    item_id = str(details.get('item_id') or details.get('id_goods') or '').strip()
                                cnt_goods = float(details.get('cnt_goods') or 1.0)
                                unit_goods = str(details.get('unit_goods') or '')
                                if not prod_name or tr_is('Товар GGsel', prod_name):
                                    prod_name = (details.get('product') or {}).get('name') or prod_name
                        except Exception as fe:
                            logger.warning(f'Error fetching GGsel order details on repurchase: {fe}')
        success = await OrderSyncWatcher._fulfill_ggsel_order(db=db, order=order, item_id=item_id, prod_name=prod_name, cnt_goods=cnt_goods, unit_goods=unit_goods, options=options, total_amount=float(order.total_price or 0.0), force=True)
        if not success:
            raise HTTPException(status_code=400, detail=tr('Покупка не выполнена: {v1}', v1=order.error_message or tr('не удалось выполнить заказ')))
        else:
            return {'message': tr('Заказ GGsel выполнен'), 'status': order.status, 'payload': order.delivery_payload_delivered}
    cl_lot, ambiguity_reason = await resolve_cloned_lot(db, order)
    if ambiguity_reason:
        raise HTTPException(status_code=409, detail=tr('Лот определён неоднозначно ({ambiguity_reason}) — выдайте вручную', ambiguity_reason=ambiguity_reason))
    invite_url = (request.invite_url if request else None) or ''
    is_steam_gift_lot = bool(cl_lot and cl_lot.nova_item_id and ('steam' in cl_lot.nova_item_id) and (cl_lot.category_type in ('steam_gifts', 'steam_gift')))
    if invite_url or is_steam_gift_lot:
        import re
        app_id = 0
        if cl_lot and cl_lot.nova_item_id:
                m = re.search('steam-(\\d+)', cl_lot.nova_item_id)
                if m:
                    app_id = int(m.group(1))
        sub_id = int(cl_lot.nova_key_id) if cl_lot and cl_lot.nova_key_id and str(cl_lot.nova_key_id).isdigit() else 0
        from app.services.lot_region import gift_region
        region = gift_region(cl_lot) if cl_lot else None
        if not region:
            raise HTTPException(status_code=409, detail=tr('Регион подарка по заказу не определён — купите и выдайте его вручную'))
        else:
            item_type = 'steam_gift'
            payload_params = {'invite_url': invite_url, 'app_id': app_id, 'sub_id': sub_id, 'region': region}
        if order.marketplace == 'funpay':
            from app.connectors.funpay import FunPayConnector
            from app.core.crypto import decrypt_secret
            from app.models.marketplace_account import MarketplaceAccount
            acc = await db.get(MarketplaceAccount, order.marketplace_account_id) if order.marketplace_account_id else None
            raw_key = decrypt_secret(acc.credentials_encrypted) if acc and acc.credentials_encrypted else None
            if not raw_key:
                raise HTTPException(status_code=400, detail=tr('Нет ключа аккаунта FunPay для получения данных заказа'))
            else:
                async with FunPayConnector(golden_key=raw_key) as connector:
                    pass
        else:
            raise HTTPException(status_code=400, detail=tr('Покупка заново для площадки {marketplace} не поддерживается', marketplace=order.marketplace))
            order_details = await connector.fetch_order_details(order.external_order_id) or {}
                    from app.models.product import Product
                    from app.plugins import catalog
                    from app.services import plugin_dispatch
                    product = await db.get(Product, order.product_id) if order.product_id else None
                    if product is not None and catalog.plugin_id_of(product):
                        done = await plugin_dispatch.handle_order(db, order, product, marketplace='funpay', quantity=int(order_details.get('quantity') or 1), details=order_details, force=True)
                        if not done:
                            raise HTTPException(status_code=400, detail=tr('Покупка не выполнена: {v1}', v1=order.error_message or tr('не удалось выполнить заказ')))
                        else:
                            return {'message': tr('Товар куплен и отправлен покупателю'), 'status': order.status, 'payload': order.delivery_payload_delivered}
                    else:
                        item_type, payload_params = await OrderSyncWatcher._resolve_funpay_order_payload(db, order, order_details)
                        if not item_type:
                            raise HTTPException(status_code=400, detail=tr('Не удалось определить товар поставщика: {v1}', v1=order.error_message or tr('нет привязки к лоту')))
                        else:
                            if not await OrderSyncWatcher._block_key_fulfillment_without_key_id(db, order, item_type, payload_params):
                                raise HTTPException(status_code=400, detail=tr('Покупка заблокирована: {v1}', v1=order.error_message or tr('нет key_id')))
            success, final_msg, err = await marketplace_delivery.engine().fulfill_order(db, order, item_type=item_type, payload_params=payload_params, force=True)
            if not success:
                raise HTTPException(status_code=400, detail=tr('Покупка не выполнена: {v1}', v1=err or order.error_message or tr('ошибка поставщика')))
            else:
                return {'message': tr('Товар куплен и отправлен покупателю'), 'status': order.status, 'payload': final_msg}
_sync_now_lock = asyncio.Lock()
@router.post('/sync-now')
async def sync_orders_now():
    from app.services.order_sync_watcher import OrderSyncWatcher
    if _sync_now_lock.locked():
        return {'status': 'running', 'result': {}}
    else:
        async with _sync_now_lock:
            res = await OrderSyncWatcher.sync_and_process_all(force=True)
        return {'status': 'ok', 'result': res}
@router.get('/{order_id}/supplier-payload')
async def get_order_supplier_payload(order_id: int, db: AsyncSession=Depends(get_db), _user: User=Depends(get_current_active_user)):
    order = await db.get(Order, order_id)
    if not order:
        raise HTTPException(status_code=404, detail=tr('Заказ не найден'))
    else:
        from app.services import marketplace_delivery
        ledger = marketplace_delivery.engine()._read_ledger(order)
        if not ledger:
            raise HTTPException(status_code=404, detail=tr('Данные поставщика отсутствуют или не расшифровываются'))
        else:
            return ledger
@router.delete('/{order_id}')
async def delete_single_order(order_id: int, db: AsyncSession=Depends(get_db)):
    order = await db.get(Order, order_id)
    if not order:
        raise HTTPException(status_code=404, detail=tr('Заказ не найден'))
    else:
        if _too_fresh_to_delete(order):
            raise HTTPException(status_code=409, detail=tr('Заказ моложе 6 часов удалить нельзя: площадка ещё показывает продажу, и панель выдала бы его заново'))
        else:
            await db.delete(order)
            await db.commit()
            return {'status': 'ok', 'message': tr('Заказ #{order_id} удален', order_id=order_id)}
@router.delete('')
@router.delete('/')
async def batch_delete_orders(marketplace: Optional[str]=None, exclude_marketplace: Optional[str]=None, status_filter: Optional[str]=Query(None, alias='status'), order_ids: Optional[str]=Query(None, description='Comma-separated order IDs'), db: AsyncSession=Depends(get_db)):
    conditions = []
    if isinstance(order_ids, str) and order_ids:
            raw_ids = [int(x.strip()) for x in order_ids.split(',') if x.strip().isdigit()]
            if raw_ids:
                conditions.append(Order.id.in_(raw_ids))
    if isinstance(marketplace, str) and marketplace:
            conditions.append(Order.marketplace == marketplace)
    if isinstance(exclude_marketplace, str) and exclude_marketplace:
            conditions.append(Order.marketplace != exclude_marketplace)
    if isinstance(status_filter, str) and status_filter:
            conditions.append(Order.status == status_filter)
    if not conditions:
        raise HTTPException(status_code=400, detail=tr('Укажите критерии для удаления заказов (marketplace, exclude_marketplace, order_ids)'))
    else:
        picked = (await db.execute(select(Order).where(*conditions))).scalars().all()
        kept = [o.id for o in picked if _too_fresh_to_delete(o)]
        if kept:
            conditions.append(Order.id.not_in(kept))
        stmt = delete(Order).where(*conditions)
        res = await db.execute(stmt)
        await db.commit()
        return {'status': 'ok', 'deleted_count': res.rowcount, 'kept_fresh': len(kept)}