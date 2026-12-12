# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/api/v1/webhooks.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import hashlib
import hmac
import json
import logging
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Optional
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.background import spawn
from app.core.config import settings
from app.core.i18n import owner_lang, tr, use_lang
from app.core.local_request import is_local_request
from app.db.session import async_session_factory, get_db
from app.models.cloned_lot import ClonedLot
from app.models.marketplace_account import MarketplaceAccount
from app.models.order import Order
from app.services.chat_attachments import localize_attachments
from app.services.chat_sync_service import ChatSyncService
from app.services.ggsel_webhook_orders import find_ggsel_order, ggsel_inv, note_ggsel_webhook_for_order, order_account
logger = logging.getLogger(__name__)
MSK = timezone(timedelta(hours=3))
def product_currency(product: Any) -> str:
    return str(getattr(product, 'currency', None) or 'RUB')
router = APIRouter(prefix='/webhooks', tags=['Webhooks'])
async def _verify_webhook_secret(request: Request, body_bytes: bytes=b'', path_token: Optional[str]=None) -> None:
    expected = (settings.WEBHOOK_SHARED_SECRET or '').strip()
    if not expected:
        if settings.ENVIRONMENT != 'development' or not is_local_request(request):
            logger.error('Webhook rejected: WEBHOOK_SHARED_SECRET is not configured in non-development environment')
            raise HTTPException(status_code=503, detail='Webhook delivery endpoint is temporarily unavailable (unconfigured secret)')
        else:
            return None
    else:
        provided_secret = path_token or request.headers.get('X-Webhook-Secret') or request.headers.get('x-webhook-secret') or request.query_params.get('secret') or request.query_params.get('token')
        if provided_secret and hmac.compare_digest(provided_secret.strip(), expected):
            return
        else:
            provided_sig = request.headers.get('X-Hub-Signature-256') or request.headers.get('X-Signature') or request.headers.get('x-signature')
            if provided_sig:
                sig_val = provided_sig.strip()
                if sig_val.lower().startswith('sha256='):
                    sig_val = sig_val[7:]
                computed_sig = hmac.new(expected.encode('utf-8'), body_bytes, hashlib.sha256).hexdigest()
                if hmac.compare_digest(sig_val.lower(), computed_sig.lower()):
                    return
            raise HTTPException(status_code=403, detail='Invalid webhook secret or HMAC signature')
@router.post('/digiseller/delivery')
async def digiseller_external_goods_callback(request: Request) -> Response:
    logger.warning('[Webhooks] Retired /digiseller/delivery hit from %s (ignored)', request.client.host if request.client else '?')
    return Response(content='<response><retval>-410</retval><desc>Endpoint retired</desc></response>', media_type='application/xml', status_code=410)
@router.post('/ggsel/delivery')
async def ggsel_webhook_callback(request: Request) -> Response:
    logger.warning('[Webhooks] Retired /ggsel/delivery hit from %s (ignored)', request.client.host if request.client else '?')
    return Response(content='{\"detail\":\"Endpoint retired\"}', media_type='application/json', status_code=410)
async def _resync_ggsel_debate(order_id: int, account_id: int) -> None:
    # irreducible cflow, using cdg fallback
    # ***<module>._resync_ggsel_debate: Failure: Different control flow
    async with async_session_factory() as db:
        order = await db.get(Order, order_id)
        account = await db.get(MarketplaceAccount, account_id)
        if not order or not account or (not account.is_active):
            return
            new_count = await ChatSyncService.resync_ggsel_invoice(db, order, account)
            if new_count:
                logger.info(f'[Webhooks] GGsel debate #{order.external_order_id}: {new_count} new message(s) from the API')
                ChatSyncService.note_ggsel_webhook(account.id)
async def _nudge_ggsel_debate_resync(db: AsyncSession, clean_inv: str) -> None:
    order = await find_ggsel_order(db, clean_inv)
    if not order:
        ids = (await db.execute(select(MarketplaceAccount.id).where(MarketplaceAccount.marketplace == 'ggsel', MarketplaceAccount.is_active == True))).scalars().all()
        hurried = ChatSyncService.hurry_ggsel_poll(ids)
        logger.info(f'[Webhooks] GGsel debate webhook for unknown order #{clean_inv}: chat poll brought forward={hurried}')
        return
    else:
        account = await order_account(db, order)
        if not account:
            return
        else:
            spawn(_resync_ggsel_debate(order.id, account.id), name=f'ggsel-debate-resync-{clean_inv}')
async def _process_debate_message_webhook(request: Request, db: AsyncSession, marketplace: str='ggsel', path_token: Optional[str]=None) -> Dict[str, Any]:
    # ***<module>._process_debate_message_webhook: Failure: Different control flow
    body_bytes = await request.body()
    data = {}
    content_type = request.headers.get('content-type', '').lower()
    if 'application/json' in content_type and body_bytes:
            try:
                parsed_json = json.loads(body_bytes.decode('utf-8'))
                if isinstance(parsed_json, dict):
                    data = parsed_json
            except Exception as err:
                logger.warning(f'[Webhooks] Failed to parse JSON debate message: {err}')
    if not data and body_bytes:
            try:
                form = await request.form()
                data = dict(form)
            except Exception:
                pass
    for k, v in request.query_params.items():
        if k not in data:
            data[k] = v
    provided_token = path_token or request.headers.get('X-Webhook-Secret') or request.headers.get('x-webhook-secret') or request.query_params.get('secret') or request.query_params.get('token')
    expected = (settings.WEBHOOK_SHARED_SECRET or '').strip()
    if provided_token and (not expected or not hmac.compare_digest(provided_token.strip(), expected)):
        raise HTTPException(status_code=403, detail='Invalid webhook secret or HMAC signature')
    else:
        raw_inv = data.get('InvoiceId') or data.get('invoice_id') or data.get('id_i') or data.get('order_id') or request.query_params.get('InvoiceId') or request.query_params.get('invoice_id') or request.query_params.get('id_i')
        if not raw_inv:
            raise HTTPException(status_code=400, detail='Missing required field: id_i or invoice_id')
        else:
            clean_inv = ggsel_inv(raw_inv)
            if not clean_inv:
                raise HTTPException(status_code=400, detail='Invalid invoice id')
            else:
                if marketplace == 'ggsel':
                    logger.info(f'[Webhooks] GGsel debate webhook for #{clean_inv}')
                if not provided_token:
                    auth_passed = False
                    try:
                        await _verify_webhook_secret(request, body_bytes, path_token=path_token)
                        auth_passed = True
                    except HTTPException:
                        body_token = data.get('token') or data.get('secret')
                        if body_token and expected and hmac.compare_digest(str(body_token).strip(), expected):
                                    auth_passed = True
                    if not auth_passed:
                        await _nudge_ggsel_debate_resync(db, clean_inv)
                        return {'status': 'accepted', 'retval': 0, 'verified': False}
                if marketplace == 'ggsel':
                    await note_ggsel_webhook_for_order(db, clean_inv)
                content = data.get('Message') or data.get('message') or data.get('content') or data.get('text') or request.query_params.get('Message') or request.query_params.get('message') or ''
                content = str(content).strip()
                attachments = None
                img_url = data.get('ImagePath') or data.get('image_path') or data.get('url') or data.get('image_url') or data.get('img') or request.query_params.get('ImagePath')
                preview_url = data.get('preview') or data.get('preview_url') or img_url
                if (data.get('is_img') == 1 or img_url) and img_url:
                        attachments = await localize_attachments([{'url': str(img_url), 'preview': str(preview_url)}])
                if not content and attachments:
                        with use_lang(owner_lang()):
                            content = tr('[Изображение]')
                if not content and (not attachments):
                    raise HTTPException(status_code=400, detail='Empty message content and attachments')
                else:
                    raw_msg_id = data.get('DebateId') or data.get('debate_id') or data.get('id') or data.get('id_msg') or data.get('MessageId') or data.get('message_id') or request.query_params.get('DebateId') or request.query_params.get('MessageId')
                    ext_msg_id = f'gg_{clean_inv}_{raw_msg_id}' if raw_msg_id else None
                    buyer_param = data.get('buyer')
                    owner_param = str(data.get('OwnerId') or data.get('owner_id') or data.get('sender') or '').strip().lower()
                    is_buyer = True
                    if buyer_param is not None:
                        try:
                            is_buyer = int(buyer_param) == 1
                        except (ValueError, TypeError):
                            is_buyer = str(buyer_param).lower() in ['1', 'true', 'buyer']
                        else:
                            pass
                    else:
                        if owner_param in ['seller', '1', 'operator', 'support']:
                            is_buyer = False
                        else:
                            if owner_param in ['0', 'buyer', '']:
                                is_buyer = True
                    sender_type = 'buyer' if is_buyer else 'seller'
                    buyer_email = data.get('email') or data.get('buyer_email') or data.get('customer_name') or data.get('buyer_name') or ''
                    buyer_email = str(buyer_email).strip().lower()
                    if not buyer_email or '@' not in buyer_email:
                        buyer_email = f'user_{clean_inv}@{marketplace}'
                    raw_date = data.get('MessageDate') or data.get('message_date') or data.get('date') or data.get('date_written') or data.get('created_at') or request.query_params.get('MessageDate')
                    msg_time = datetime.now(timezone.utc)
                    if raw_date:
                        if isinstance(raw_date, str):
                            raw_str = raw_date.strip()
                            parsed = False
                            naive_zone = MSK if marketplace == 'digiseller' else timezone.utc
                            for fmt in ['%d/%m/%Y', '%d.%m.%Y', '%Y-%m-%d %H:%M:%S', '%Y-%m-%dT%H:%M:%S']:
                                try:
                                    msg_time = datetime.strptime(raw_str, fmt).replace(tzinfo=naive_zone).astimezone(timezone.utc)
                                    parsed = True
                                except Exception:
                                    pass
                                else:
                                    break
                            if not parsed:
                                try:
                                    from app.services.chat_sync_service import _parse_iso_date
                                    msg_time = _parse_iso_date(raw_str)
                                except Exception:
                                    msg_time = datetime.now(timezone.utc)
                                else:
                                    pass
                        else:
                            if isinstance(raw_date, datetime):
                                msg_time = raw_date.replace(tzinfo=timezone.utc) if raw_date.tzinfo is None else raw_date
                    order_stmt = select(Order).where(Order.marketplace.in_(['ggsel', 'digiseller']), or_(Order.external_order_id == f'gg-{clean_inv}', Order.external_order_id == clean_inv, Order.external_order_id == f'#{clean_inv}', func.lower(Order.external_order_id) == f'gg-{clean_inv}'.lower()))
                    order_res = await db.execute(order_stmt)
                    order = order_res.scalars().first()
                    acc_stmt = select(MarketplaceAccount).where(MarketplaceAccount.marketplace == marketplace, MarketplaceAccount.is_active == True)
                    if order and order.marketplace_account_id:
                            acc_stmt = acc_stmt.order_by((MarketplaceAccount.id == order.marketplace_account_id).desc(), MarketplaceAccount.id)
                    acc_res = await db.execute(acc_stmt)
                    account = acc_res.scalars().first()
                    product_id_param = data.get('product') or data.get('id_goods') or data.get('product_id')
                    if order and order.customer_name and ('@' in str(order.customer_name)):
                                buyer_email = str(order.customer_name).strip().lower()
                    with use_lang(owner_lang()):
                        you = tr('Вы')
                    sender_name = buyer_email if sender_type == 'buyer' else you
                    if order and (not order.product_image_url) and product_id_param:
                                try:
                                    cl_stmt = select(ClonedLot).where(or_(ClonedLot.target_lot_id == str(product_id_param), ClonedLot.target_lot_id == f'gg-{product_id_param}')).limit(1)
                                    cl_res = await db.execute(cl_stmt)
                                    cl_item = cl_res.scalar_one_or_none()
                                    if cl_item and cl_item.image_url:
                                            order.product_image_url = cl_item.image_url
                                            db.add(order)
                                            await db.flush()
                                except Exception as cl_err:
                                    logger.debug(f'[Webhooks] Note finding ClonedLot for debate #{clean_inv}: {cl_err}')
                    conv, msg, is_new = await ChatSyncService.ingest_incoming_message(db=db, marketplace=marketplace, external_chat_id=f'gg-{clean_inv}', buyer_id=buyer_email, buyer_name=buyer_email, content=content, external_message_id=ext_msg_id, order_id=order.id if order else None, marketplace_account_id=account.id if account else None, attachments=attachments, created_at=msg_time, sender_type=sender_type, sender_name=sender_name, is_read=False if sender_type == 'buyer' else True, auto_commit=True)
                    if marketplace == 'ggsel':
                        from app.services.ggsel_chat_alerts import alert_webhook_message
                        alert_webhook_message(buyer_email, ext_msg_id, content, clean_inv, is_new, sender_type, msg_time, account, order)
                    logger.info(f'[Webhooks] Ingested {marketplace} debate message for #{clean_inv} (conv_id={conv.id}, msg_id={msg.id}, is_new={is_new}, sender={sender_type})')
                    return {'status': 'success', 'retval': 0, 'conversation_id': conv.id, 'message_id': msg.id, 'is_new': is_new}
@router.api_route('/ggsel/debate-message', methods=['GET', 'POST'])
@router.api_route('/ggsel/debate-message/{token}', methods=['GET', 'POST'])
async def ggsel_debate_message_webhook(request: Request, token: Optional[str]=None, db: AsyncSession=Depends(get_db)):
    return await _process_debate_message_webhook(request, db, marketplace='ggsel', path_token=token)
async def _plati_message_payload(request: Request) -> Dict[str, Any]:
    # irreducible cflow, using cdg fallback
    # ***<module>._plati_message_payload: Failure: Compilation Error
    data = dict(request.query_params)
    body = await request.body()
    if body:
        parsed = json.loads(body.decode('utf-8'))
        if isinstance(parsed, dict):
            data.update(parsed)
                return data
            if isinstance(parsed, list):
                data['items'] = parsed
                return data
                except (ValueError, UnicodeDecodeError):
                        data.update(dict(await request.form()))
                            except Exception:
                                    pass
async def _accept_plati_message(request: Request, trusted: bool) -> Dict[str, Any]:
    # ***<module>._accept_plati_message: Failure: Different control flow
    from app.services import plati_form
    from app.services.plati_chats import PlatiChats, notice_invoice
    if trusted:
        plati_form.note_message_webhook()
    data = await _plati_message_payload(request)
    invoice = notice_invoice(data)
    if invoice is None:
        logger.warning('[Plati message] notification without InvoiceId: %s', json.dumps(data, ensure_ascii=False, default=str)[:400])
        spawn(PlatiChats.on_orderless_notice(data if trusted else {}), name='plati-chat-orderless')
        return {'status': 'accepted', 'retval': 0}
    else:
        if trusted:
            spawn(PlatiChats.resync_invoice(invoice), name=f'plati-chat-{invoice}')
        else:
            spawn(PlatiChats.resync_untrusted_invoice(invoice), name='plati-chat-untrusted')
@router.api_route('/plati/message/{token}', methods=['GET', 'POST'])
async def plati_message_webhook(token: str, request: Request) -> Dict[str, Any]:
    from app.services import plati_form
    if not plati_form.token_ok('message', token):
        raise HTTPException(status_code=404, detail='Not found')
    else:
        return await _accept_plati_message(request, trusted=True)
@router.api_route('/digiseller/debate-message', methods=['GET', 'POST'])
@router.api_route('/digiseller/debate-message/{token}', methods=['GET', 'POST'])
async def digiseller_debate_message_webhook(request: Request, token: Optional[str]=None):
    return await _accept_plati_message(request, trusted=False)
_plati_inflight: set[int] = set()
_plati_alerted: set[str] = set()
async def _run_plati_invoice(invoice: int) -> None:
    # irreducible cflow, using cdg fallback
    # ***<module>._run_plati_invoice: Failure: Compilation Error
    from app.services.order_sync_watcher import OrderSyncWatcher
        await OrderSyncWatcher.process_plati_invoice(invoice)
        try:
            pass
        finally:
            _plati_inflight.discard(invoice)
async def _alert_plati_once(key: str, reason: str) -> None:
    if key in _plati_alerted:
        return
    else:
        _plati_alerted.add(key)
        from app.services.telegram_notifier import TelegramNotifier
        try:
            await TelegramNotifier.notify_manual_fulfillment_required(marketplace='digiseller', order_id=key.split(':')[(-1)], product_name='Plati', reason=reason)
        except Exception as e:
            logger.warning(f'[Plati form] Telegram alert failed: {e}')
            return
@router.post('/plati/form/{token}')
async def plati_form_webhook(token: str, request: Request, db: AsyncSession=Depends(get_db)) -> Response:
    from app.connectors.digiseller_client import PLATI_ORDER_PREFIX
    from app.services import plati_form
    if not plati_form.token_ok('form', token):
        raise HTTPException(status_code=404, detail='Not found')
    else:
        try:
            payload = json.loads((await request.body()).decode('utf-8') or '{}')
        except ValueError:
            raise HTTPException(status_code=400, detail='Bad JSON')
        invoice = plati_form.invoice_of(payload) if isinstance(payload, dict) else None
        if invoice is None:
            raise HTTPException(status_code=400, detail='No invoice')
        else:
            if settings.PLATI_OWN_KEY.strip():
                if not plati_form.sign2_ok(payload, settings.PLATI_OWN_KEY):
                    logger.warning('[Plati form] bad sign2 for invoice %s (id %s)', invoice, payload.get('id'))
                    with use_lang(owner_lang()):
                        reason = tr('Вызов формы Plati с неверной подписью sign2: заказ не принят через форму. Проверьте «Собственный ключ» в кабинете Digiseller и PLATI_OWN_KEY на сервере. Поллер продаж всё равно подхватит заказ.')
                    await _alert_plati_once(f'sign2:{PLATI_ORDER_PREFIX}{invoice}', reason)
                    raise HTTPException(status_code=403, detail='Bad signature')
            else:
                logger.warning('[Plati form] PLATI_OWN_KEY is not set: sign2 of invoice %s is not checked', invoice)
            ext_id = f'{PLATI_ORDER_PREFIX}{invoice}'
            order = (await db.execute(select(Order).where(Order.external_order_id == ext_id))).scalars().first()
            first_seen = plati_form.note_call(invoice)
            if plati_form.needs_processing(order) and invoice not in _plati_inflight:
                    _plati_inflight.add(invoice)
                    spawn(_run_plati_invoice(invoice), name=f'plati-form-{invoice}')
            answer = plati_form.form_answer(payload, order, first_seen=first_seen)
            logger.info('[Plati form] invoice %s status %s ready %s', invoice, order.status if order else None, 'goods' in answer)
            if order is None and 'goods' in answer:
                    with use_lang(owner_lang()):
                        reason = tr('Plati прислал заказ через форму, но за 20 минут он не появился в панели (purchase/info не ответил или счёт не оплачен). Покупателю сказано ждать выдачу в переписке.')
                    await _alert_plati_once(f'unknown:{ext_id}', reason)
            return Response(content=json.dumps(answer, ensure_ascii=False), media_type='application/json')
@router.post('/plati/precheck/{token}')
async def plati_precheck_webhook(token: str, request: Request, db: AsyncSession=Depends(get_db)) -> Response:
    from app.services import plati_form
    if not plati_form.token_ok('precheck', token):
        raise HTTPException(status_code=404, detail='Not found')
    else:
        error = ''
        try:
            payload = json.loads((await request.body()).decode('utf-8') or '{}')
            product = payload.get('product') if isinstance(payload, dict) else None
            product_id = str((product or {}).get('id') or '').strip()
            category_type = None
            if product_id:
                stmt = select(ClonedLot.category_type).join(MarketplaceAccount, MarketplaceAccount.id == ClonedLot.target_account_id).where(ClonedLot.target_lot_id == product_id, MarketplaceAccount.marketplace == 'digiseller').limit(1)
                category_type = (await db.execute(stmt)).scalars().first()
            error = plati_form.precheck_error(payload, category_type)
        except Exception as e:
            logger.warning(f'[Plati precheck] {e}', exc_info=True)
        return Response(content=json.dumps({'error': error}, ensure_ascii=False), media_type='application/json')