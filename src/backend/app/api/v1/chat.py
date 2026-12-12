# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/api/v1/chat.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

# ***<module>: Failure: Different bytecode
import asyncio
import logging
import os
import re
import uuid
from pathlib import Path
from typing import Annotated, Any, Dict, List, Optional
from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from sqlalchemy import and_, desc, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import noload, selectinload
from app.api.v1.chat_conversation_filters import conversation_conditions, count_router
from app.api.v1.chat_messages_page import messages_page as _messages_page
from app.core.config import settings
from app.core.i18n import tr
from app.db.session import get_db
from app.models.chat import ChatConversation, ChatMessage, ChatQuickReply
from app.models.order import Order
from app.schemas.chat import GEMINI_KEY_MASK, AiSuggestRequest, AiSuggestResponse, ChatConversationDetail, ChatConversationOut, ChatConversationStatusUpdate, ChatMessageCreate, ChatMessageOut, ChatQuickReplyCreate, ChatQuickReplyOut, ChatQuickReplyUpdate, ChatSettingsOut, ChatSettingsUpdate, OtpChallengeCreateRequest, OtpChallengeResponse, OtpExecuteSpendRequest
from app.services.chat_dispatch import take_failure
from app.services.chat_sync_service import ChatSyncService
from app.services.gemini_chat_service import GeminiChatService
from app.services.order_cover import fresh_covers
from app.services.order_part import fill_order_parts
from app.services.otp_security_service import OtpSecurityService
logger = logging.getLogger(__name__)
router = APIRouter(prefix='/chat', tags=['chat'])
router.include_router(count_router)
@router.get('/unread-count')
async def get_unread_count(db: AsyncSession=Depends(get_db)):
    total = await ChatSyncService.get_total_unread_count(db)
    return {'total_unread': total}
async def _enrich_conversation_metadata(db: AsyncSession, conv: ChatConversation, read_only: bool=False, deep_enrich: bool=False) -> None:
    # irreducible cflow, using cdg fallback
    # ***<module>._enrich_conversation_metadata: Failure: Compilation Error
    if conv.marketplace == 'ggsel':
        conv_id_val = None
        m = re.search('(\\d+)', conv.external_chat_id or '')
        if m:
            conv_id_val = m.group(1)
        if not conv_id_val and conv.order and conv.order.external_order_id:
                    m = re.search('(\\d+)', conv.order.external_order_id)
                    if m:
                        conv_id_val = m.group(1)
        if not conv_id_val and getattr(conv, 'orders', None):
                for ord_item in conv.orders:
                    if ord_item.external_order_id:
                        m = re.search('(\\d+)', ord_item.external_order_id)
                        if m:
                            conv_id_val = m.group(1)
                            break
        if not conv_id_val and deep_enrich:
                try:
                    stmt_msg = select(ChatMessage.external_message_id).where(ChatMessage.conversation_id == conv.id, ChatMessage.external_message_id.ilike('gg_%')).order_by(ChatMessage.created_at.desc()).limit(1)
                    res_msg = await db.execute(stmt_msg)
                    ext_m = res_msg.scalar_one_or_none()
                    if ext_m:
                        m = re.search('gg_(\\d+)_', ext_m)
                        if m:
                            conv_id_val = m.group(1)
                except Exception as err:
                    logger.debug(f'[Chat] Could not resolve external conversation ID: {err}')
        conv.external_conversation_id = conv_id_val
        if conv_id_val and '@' in (conv.external_chat_id or ''):
                conv.external_chat_id = f'gg-{conv_id_val}'
                if not read_only:
                    db.add(conv)
    if conv.order:
        if conv.order.marketplace == 'ggsel' and (not getattr(conv.order, 'external_product_id', None)):
                p_name = conv.order.product_name or ''
                p_match = re.search('#(\\d{6,})', p_name) or re.search('(\\d{7,})', p_name)
                if p_match:
                    conv.order.external_product_id = p_match.group(1)
                    if not read_only:
                        db.add(conv.order)
                        await db.commit()
        if deep_enrich and (not conv.order.product_image_url or (conv.order.marketplace == 'ggsel' and (not getattr(conv.order, 'external_product_id', None)))):
                        from app.models.cloned_lot import ClonedLot
                        conds = [ClonedLot.game_name == conv.order.product_name, ClonedLot.source_lot_title == conv.order.product_name]
                        if conv.order.product_name:
                            conds.append(ClonedLot.game_name.ilike(f'%{conv.order.product_name[:25]}%'))
                            conds.append(ClonedLot.source_lot_title.ilike(f'%{conv.order.product_name[:25]}%'))
                        if conv.order.external_order_id:
                            conds.append(ClonedLot.target_lot_id == conv.order.external_order_id)
                            conds.append(ClonedLot.target_lot_id == conv.order.external_order_id.replace('gg-', ''))
                        cl = await db.execute(select(ClonedLot).where(or_(*conds)).limit(1))
                        cl_lot = cl.scalar_one_or_none()
                        if cl_lot:
                            order_changed = False
                            if not conv.order.product_image_url and cl_lot.image_url:
                                    conv.order.product_image_url = cl_lot.image_url
                                    order_changed = True
                            if conv.order.marketplace == 'ggsel' and (not getattr(conv.order, 'external_product_id', None)):
                                    t_id = str(cl_lot.target_lot_id or '')
                                    m = re.search('(\\d{6,})', t_id)
                                    if m:
                                        conv.order.external_product_id = m.group(1)
                                        order_changed = True
                            if not order_changed or not read_only:
                                    db.add(conv.order)
                                    await db.commit()
                        except Exception as err:
                                logger.warning(f'[Chat] Error resolving product image for conv #{conv.id}: {err}', exc_info=True)
@router.get('/conversations', response_model=List[ChatConversationOut])
async def list_conversations(marketplace: Optional[str]=Query(None, description='Filter by marketplace (funpay, ggsel, digiseller, telegram)'), marketplace_account_id: Optional[int]=Query(None, description='Filter by seller account ID'), unread_only: bool=Query(False, description='Show only unread conversations'), status: Optional[str]=Query(None, description='Filter by status (open, waiting_reply, closed)'), search: Optional[str]=Query(50, ge=1, le=200), limit: int=Query(0, ge=0), offset: int=Depends(get_db)):
    # ***<module>.list_conversations: Failure detected at line number 47 and instruction offset 130: Different bytecode
    stmt = select(ChatConversation).options(selectinload(ChatConversation.order))
    conditions = conversation_conditions(marketplace=marketplace, marketplace_account_id=marketplace_account_id, unread_only=unread_only, status=status, search=search)
    clean_search = search.strip() if search else None
    if conditions:
        stmt = stmt.where(and_(*conditions))
    stmt = stmt.order_by(desc(ChatConversation.is_pinned), desc(func.coalesce(ChatConversation.last_message_at, ChatConversation.created_at)), desc(ChatConversation.id)).offset(offset).limit(limit)
    res = await db.execute(stmt)
    convs = res.scalars().all()
    orders_map = await ChatSyncService.batch_get_conversations_orders(db, list(convs))
    waiting_map = await ChatSyncService.batch_get_waiting_since(db, list(convs), orders_map)
    for conv in convs:
        conv.waiting_since = waiting_map.get(conv.id)
        conv_orders = orders_map.get(conv.id, [])
        conv.orders = []
        if not conv.order and conv_orders:
                conv.order = conv_orders[0]
        await _enrich_conversation_metadata(db, conv, read_only=True, deep_enrich=False)
        if clean_search:
            s_lower = clean_search.lower()
            if (not conv.last_message_text or s_lower not in conv.last_message_text.lower()) and s_lower not in conv.buyer_name.lower():
                    snippet_stmt = select(ChatMessage.content).where(and_(ChatMessage.conversation_id == conv.id, ChatMessage.content.ilike(f'%{clean_search}%'))).order_by(ChatMessage.created_at.desc()).limit(1)
                    snip_res = await db.execute(snippet_stmt)
                    match_text = snip_res.scalar_one_or_none()
                    if match_text:
                        conv.matched_snippet = match_text.strip()[:150]
    await fill_order_parts(db, [c.order for c in convs if c.order])
    return convs
@router.get('/conversations/{conversation_id}', response_model=ChatConversationDetail)
async def get_conversation_detail(conversation_id: int, messages_limit: Annotated[int, Query(ge=0, le=300, description='Last messages to attach (0: none)')]=50, db: AsyncSession=Depends(get_db)):
    stmt = select(ChatConversation).options(selectinload(ChatConversation.order), noload(ChatConversation.messages)).where(ChatConversation.id == conversation_id)
    res = await db.execute(stmt)
    conv = res.scalar_one_or_none()
    if not conv:
        raise HTTPException(status_code=404, detail=tr('Диалог не найден'))
    else:
        conv_orders = await ChatSyncService.get_conversation_orders(db, conv)
        conv.orders = conv_orders
        if not conv.order and conv_orders:
                conv.order = conv_orders[0]
        await _enrich_conversation_metadata(db, conv, read_only=False, deep_enrich=True)
        conv.waiting_since = (await ChatSyncService.batch_get_waiting_since(db, [conv], {conv.id: list(conv_orders)})).get(conv.id)
        await fill_order_parts(db, [conv.order, *conv_orders])
        out = ChatConversationDetail.model_validate(conv)
        if messages_limit:
            page = await _messages_page(db, conversation_id, None, messages_limit, None)
            out.messages = [ChatMessageOut.model_validate(m) for m in page]
        covers = await fresh_covers(db, list(conv_orders) + ([conv.order] if conv.order else []))
        for shown in ([out.order] if out.order else []) + list(out.orders):
            shown.product_image_url = covers.get(shown.id, shown.product_image_url)
        return out
@router.get('/conversations/{conversation_id}/messages', response_model=List[ChatMessageOut])
async def list_messages(conversation_id: int, order_id: Optional[int]=Query(None, description='Filter messages for a specific order'), limit: int=Query(100, ge=1, le=300), before_id: Optional[int]=Query(None), db: AsyncSession=Depends(get_db)):
    return await _messages_page(db, conversation_id, order_id, limit, before_id)
def _with_failure_reason(msg: ChatMessage) -> ChatMessageOut:
    out = ChatMessageOut.model_validate(msg)
    if out.delivery_status == 'failed':
        out.failure_reason = take_failure()
    return out
@router.post('/conversations/{conversation_id}/messages', response_model=ChatMessageOut)
async def send_message(conversation_id: int, payload: ChatMessageCreate, db: AsyncSession=Depends(get_db)):
    text = (payload.content or '').strip()
    if not text and (not payload.attachments):
        raise HTTPException(status_code=400, detail=tr('Текст сообщения или вложение не могут быть пустыми'))
    else:
        try:
            msg = await ChatSyncService.send_message(db=db, conversation_id=conversation_id, content=text, attachments=payload.attachments, order_id=payload.order_id)
            return _with_failure_reason(msg)
        except ValueError as ve:
            raise HTTPException(status_code=404, detail=str(ve))
        except Exception as e:
            logger.error(f'Error sending message in conv #{conversation_id}: {e}', exc_info=True)
            raise HTTPException(status_code=500, detail=tr('Ошибка отправки сообщения: {e}', e=e))
@router.post('/conversations/{conversation_id}/messages/{message_id}/retry', response_model=ChatMessageOut)
async def retry_message(conversation_id: int, message_id: int, db: AsyncSession=Depends(get_db)):
    # irreducible cflow, using cdg fallback
    # ***<module>.retry_message: Failure: Different control flow
    return _with_failure_reason(await ChatSyncService.retry_message(db, conversation_id, message_id))
    try:
        pass
    except ValueError as ve:
        raise HTTPException(status_code=404, detail=str(ve))
    except PermissionError as pe:
        raise HTTPException(status_code=409, detail=str(pe))
@router.post('/conversations/{conversation_id}/status')
async def set_conversation_status(conversation_id: int, payload: ChatConversationStatusUpdate, db: AsyncSession=Depends(get_db)):
    conv = await ChatSyncService.set_conversation_resolved(db, conversation_id, payload.resolved)
    if not conv:
        raise HTTPException(status_code=404, detail=tr('Диалог не найден'))
    else:
        return {'success': True, 'status': conv.status}
@router.post('/conversations/{conversation_id}/read')
async def mark_read(conversation_id: int, db: AsyncSession=Depends(get_db)):
    # ***<module>.mark_read: Failure: Different control flow
    ok = await ChatSyncService.mark_conversation_as_read(db, conversation_id)
    if not ok:
        raise HTTPException(status_code=404, detail=tr('Диалог не найден'))
@router.post('/conversations/{conversation_id}/ai-suggest', response_model=AiSuggestResponse)
async def ai_suggest(conversation_id: int, req: Optional[AiSuggestRequest]=None, db: AsyncSession=Depends(get_db)):
    custom_inst = req.custom_instruction if req else None
    return await GeminiChatService.generate_suggested_reply(db=db, conversation_id=conversation_id, custom_instruction=custom_inst)
def _default_quick_replies() -> list[dict[str, str]]:
    return [{'shortcut': '/confirm', 'title': tr('Попросить подтвердить заказ'), 'content': tr('Если всё получили, подтвердите, пожалуйста, заказ на площадке. Спасибо!')}, {'shortcut': '/review', 'title': tr('Попросить отзыв'), 'content': tr('Спасибо за покупку! Если всё понравилось, оставьте, пожалуйста, отзыв — это нам очень помогает.')}, {'shortcut': '/delivered', 'title': tr('Заказ отправлен'), 'content': tr('{buyer_name}, заказ {order_id} отправлен. Проверьте, пожалуйста, и напишите, если что-то не так.')}, {'shortcut': '/key', 'title': tr('Повторить данные заказа'), 'content': tr('Данные заказа {order_id} — выше в этом чате. Если не видите их или они не подходят, напишите — разберёмся.')}, {'shortcut': '/instruction', 'title': tr('Как активировать ключ'), 'content': tr('Как активировать: 1. Войдите в свой аккаунт (Steam, Xbox и т. п.). 2. Откройте «Активировать продукт» или «Ввести код». 3. Вставьте ключ из заказа и подтвердите.')}, {'shortcut': '/hello', 'title': tr('Приветствие'), 'content': tr('Здравствуйте, {buyer_name}! Чем могу помочь?')}]
async def ensure_default_quick_replies(db: AsyncSession):
    count = (await db.execute(select(func.count(ChatQuickReply.id)))).scalar() or 0
    if count == 0:
        for def_r in _default_quick_replies():
            db.add(ChatQuickReply(**def_r))
        await db.commit()
@router.get('/quick-replies', response_model=List[ChatQuickReplyOut])
async def list_quick_replies(db: AsyncSession=Depends(get_db)):
    res = await db.execute(select(ChatQuickReply).order_by(ChatQuickReply.title.asc()))
    return res.scalars().all()
@router.post('/upload-image')
async def upload_chat_image(file: UploadFile=File(...)):
    if not file.content_type or not file.content_type.startswith('image/'):
        raise HTTPException(status_code=400, detail=tr('Разрешена загрузка только файлов изображений (PNG, JPG, WEBP, GIF)'))
    else:
        ext = os.path.splitext(file.filename or '')[1].lower()
        if not ext or ext not in ['.png', '.jpg', '.jpeg', '.webp', '.gif']:
            ext = '.png'
        safe_filename = f'{uuid.uuid4().hex}{ext}'
        target_dir = os.path.join(settings.UPLOADS_DIR, 'chat')
        os.makedirs(target_dir, exist_ok=True)
        file_path = os.path.join(target_dir, safe_filename)
        file_bytes = await file.read()
        if len(file_bytes) > 5242880:
            raise HTTPException(status_code=400, detail=tr('Размер файла превышает максимально допустимый (5 МБ)'))
        else:
            is_png = file_bytes.startswith(b'\x89PNG\r\n\x1a\n')
            is_jpg = file_bytes.startswith(b'\xff\xd8\xff')
            is_webp = file_bytes.startswith(b'RIFF') and b'WEBP' in file_bytes[:16]
            is_gif = file_bytes.startswith(b'GIF87a') or file_bytes.startswith(b'GIF89a')
            if not is_png and (not is_jpg) and (not is_webp) and (not is_gif):
                raise HTTPException(status_code=400, detail=tr('Неверный формат изображения (поддерживаются PNG, JPEG, WEBP, GIF)'))
            else:
                await asyncio.to_thread(Path(file_path).write_bytes, file_bytes)
                return {'url': f'/static/chat/{safe_filename}', 'filename': file.filename}
@router.post('/quick-replies', response_model=ChatQuickReplyOut)
async def create_quick_reply(reply_in: ChatQuickReplyCreate, db: AsyncSession=Depends(get_db)):
    s_stmt = select(ChatQuickReply).where(ChatQuickReply.shortcut == reply_in.shortcut.strip())
    existing = (await db.execute(s_stmt)).scalar_one_or_none()
    if existing:
        raise HTTPException(status_code=400, detail=tr('Шаблон с шорткатом \'{shortcut}\' уже существует', shortcut=reply_in.shortcut))
    else:
        qr = ChatQuickReply(title=reply_in.title.strip(), shortcut=reply_in.shortcut.strip(), content=reply_in.content.strip())
        db.add(qr)
        await db.commit()
        await db.refresh(qr)
        return qr
@router.put('/quick-replies/{reply_id}', response_model=ChatQuickReplyOut)
async def update_quick_reply(reply_id: int, reply_in: ChatQuickReplyUpdate, db: AsyncSession=Depends(get_db)):
    qr = await db.get(ChatQuickReply, reply_id)
    if not qr:
        raise HTTPException(status_code=404, detail=tr('Шаблон не найден'))
    else:
        if reply_in.shortcut is not None:
            shortcut = reply_in.shortcut.strip()
            s_stmt = select(ChatQuickReply).where(ChatQuickReply.shortcut == shortcut, ChatQuickReply.id != reply_id)
            if (await db.execute(s_stmt)).scalar_one_or_none():
                raise HTTPException(status_code=400, detail=tr('Шаблон с шорткатом \'{shortcut}\' уже существует', shortcut=shortcut))
            else:
                qr.shortcut = shortcut
        if reply_in.title is not None:
            qr.title = reply_in.title.strip()
        if reply_in.content is not None:
            qr.content = reply_in.content.strip()
        if not qr.title or not qr.shortcut or (not qr.content):
            raise HTTPException(status_code=400, detail=tr('Название, шорткат и текст шаблона не могут быть пустыми'))
        else:
            await db.commit()
            await db.refresh(qr)
            return qr
@router.delete('/quick-replies/{reply_id}')
async def delete_quick_reply(reply_id: int, db: AsyncSession=Depends(get_db)):
    qr = await db.get(ChatQuickReply, reply_id)
    if not qr:
        raise HTTPException(status_code=404, detail=tr('Шаблон не найден'))
    else:
        await db.delete(qr)
        await db.commit()
        return {'message': tr('Шаблон успешно удален')}
@router.get('/settings', response_model=ChatSettingsOut)
async def get_settings(db: AsyncSession=Depends(get_db)):
    return await GeminiChatService.get_or_create_settings(db)
@router.put('/settings', response_model=ChatSettingsOut)
async def update_settings(settings_in: ChatSettingsUpdate, db: AsyncSession=Depends(get_db)):
    settings_row = await GeminiChatService.get_or_create_settings(db)
    for field, value in settings_in.model_dump(exclude_unset=True).items():
        if field == 'gemini_api_key' and isinstance(value, str) and value.startswith(GEMINI_KEY_MASK):
                    continue
        setattr(settings_row, field, value)
    await db.commit()
    await db.refresh(settings_row)
    return settings_row
@router.get('/orders/{order_id}/site-chat')
async def order_site_chat(order_id: int, db: AsyncSession=Depends(get_db)) -> Dict[str, Any]:
    from app.services.site_chat_link import site_chat_link
    order = await db.get(Order, order_id)
    if not order:
        raise HTTPException(status_code=404, detail=tr('Заказ #{order_id} не найден', order_id=order_id))
    else:
        return await site_chat_link(db, order)
@router.post('/orders/{order_id}/spend-challenge', response_model=OtpChallengeResponse)
async def create_spend_challenge(order_id: int, req: OtpChallengeCreateRequest, db: AsyncSession=Depends(get_db)):
    order = await db.get(Order, order_id)
    if not order:
        raise HTTPException(status_code=404, detail=tr('Заказ #{order_id} не найден', order_id=order_id))
    else:
        challenge = OtpSecurityService.create_challenge(order_id=order_id, action_type=req.action_type)
        return OtpChallengeResponse(**challenge)
@router.post('/orders/{order_id}/execute-spend')
async def execute_spend_action(order_id: int, req: OtpExecuteSpendRequest, db: AsyncSession=Depends(get_db)):
    order = await db.get(Order, order_id)
    if not order:
        raise HTTPException(status_code=404, detail=tr('Заказ #{order_id} не найден', order_id=order_id))
    else:
        is_valid, err_msg = OtpSecurityService.verify_and_consume(challenge_id=req.challenge_id, input_code=req.code, confirmed_checkbox=req.confirmed_checkbox, expected_order_id=order_id)
        if not is_valid:
            raise HTTPException(status_code=400, detail=err_msg)
        else:
            action = req.action_type
            logger.info(f'[FinancialAction] Authorized execution of \'{action}\' for order #{order_id}')
            if action == 'nova_repurchase':
                from app.api.v1.orders import repurchase_order
                out = await repurchase_order(order_id, None, db)
                return {'success': True, 'message': tr('Заказ #{external_order_id}: {v1}', external_order_id=order.external_order_id, v1=out.get('message') or tr('выполнен'))}
            else:
                if action == 'resend_custom_payload':
                    if req.custom_payload:
                        order.delivery_payload_delivered = req.custom_payload
                        await db.commit()
                    return {'success': True, 'message': tr('Пользовательские данные доставки обновлены для заказа #{external_order_id}.', external_order_id=order.external_order_id)}
                else:
                    return {'success': True, 'message': tr('Действие \'{action}\' успешно подтверждено и выполнено.', action=action)}
@router.post('/sync-now')
async def sync_now(db: AsyncSession=Depends(get_db)):
    results = await ChatSyncService.sync_all_accounts(db, force=True)
    return {'success': True, 'results': results}