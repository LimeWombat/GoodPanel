# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/ggsel_chat_poll.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from __future__ import annotations
import logging
import time
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Set, Tuple, Type
from sqlalchemy import func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.bounded_cache import set_bounded
from app.core.ggsel_pace import GGselRateLimited
from app.models.chat import ChatConversation, ChatMessage
from app.models.marketplace_account import MarketplaceAccount
from app.models.order import Order
from app.services import ggsel_chat_alerts
from app.services.ggsel_chat_poll_fallback import FALLBACK_COOLDOWN_SECONDS
from app.services.ggsel_chat_poll_fallback import clean_invoice, enrich_order_from_cloned_lot, fallback_poll_active_orders, resolve_linked_order
from app.services.ggsel_chat_poll_fallback import reset_fallback_state
logger = logging.getLogger(__name__)
POLL_NO_WEBHOOK_SECONDS = 30.0
POLL_WITH_WEBHOOK_SECONDS = 120.0
WEBHOOK_ACTIVE_WINDOW_SECONDS = 86400.0
CHAT_LIST_PAGE_SIZE = 100
CHAT_LIST_MAX_PAGES = 5
def effective_poll_interval(last_webhook_at: Optional[float], now: Optional[float]=None) -> float:
    if last_webhook_at is None:
        return POLL_NO_WEBHOOK_SECONDS
    else:
        current = time.time() if now is None else now
        if current - float(last_webhook_at) < WEBHOOK_ACTIVE_WINDOW_SECONDS:
            return POLL_WITH_WEBHOOK_SECONDS
        else:
            return POLL_NO_WEBHOOK_SECONDS
def note_debate_unread(store: Dict[int, Dict[str, int]], conv_id: int, invoice: str, cnt_new: Any) -> int:
    per_debate = store.get(conv_id) or {}
    count = max(0, int(cnt_new or 0))
    if count:
        per_debate[invoice] = count
    else:
        per_debate.pop(invoice, None)
    total = sum(per_debate.values())
    if total == 0:
        store.pop(conv_id, None)
        return 0
    else:
        set_bounded(store, conv_id, per_debate, 2000)
        return total
def _opt_int(value: Any) -> Optional[int]:
    if value is None or value == '':
        return None
    else:
        try:
            return int(value)
        except (TypeError, ValueError):
            return None
async def _fetch_unread_chats(client: Any, seller_id: Any) -> Tuple[Optional[List[Dict[str, Any]]], bool]:
    # ***<module>._fetch_unread_chats: Failure: Different bytecode
    all_rows = []
    seen_ids = set()
    truncated = False
    for page in range(1, CHAT_LIST_MAX_PAGES + 1):
        batch = await client.fetch_debates_chats(seller_id, page_size=CHAT_LIST_PAGE_SIZE, page=page, filter_new=1)
        if batch is None:
            return (None if page == 1 else all_rows, page > 1)
        else:
            added_this_page = 0
            for row in batch:
                inv = clean_invoice(row.get('id_i'))
                if inv and inv not in seen_ids:
                        seen_ids.add(inv)
                        all_rows.append(row)
                        added_this_page += 1
            if len(batch) < CHAT_LIST_PAGE_SIZE:
                return (all_rows, truncated)
            else:
                if added_this_page == 0:
                    truncated = True
                    return (all_rows, truncated)
                else:
                    if page == CHAT_LIST_MAX_PAGES:
                        truncated = True
    return (all_rows, truncated)
async def _align_read_conv(service_cls: Any, db: AsyncSession, conv: ChatConversation, ws_manager: Any, event_name: str) -> None:
    await service_cls._mark_buyer_messages_read(db, conv.id)
    conv.unread_count = 0
    conv.read_at = datetime.now(timezone.utc)
    if conv.status == 'waiting_reply':
        conv.status = 'open'
    await db.commit()
    try:
        total_unread = await service_cls.get_total_unread_count(db)
        await ws_manager.broadcast('chat:read', {'conversation_id': conv.id})
        await ws_manager.broadcast('chat:unread_badge', {'total_unread': total_unread})
    except Exception as ws_err:
        logger.debug(f'[ChatSync] WS broadcast on {event_name}: {ws_err}')
async def _preload_ggsel_context(db: AsyncSession, account_id: int, need_msg_stats: bool, listed_invoices: Set[str], listed_emails: Set[str]) -> Tuple[Dict[str, Optional[Order]], Dict[int, Tuple[int, Optional[datetime]]], List[ChatConversation], Dict[str, ChatConversation]]:
    orders_stmt = select(Order).where(Order.marketplace == 'ggsel', Order.marketplace_account_id == account_id).order_by(Order.created_at.desc()).limit(300)
    gg_orders = {clean_invoice(o.external_order_id): o for o in (await db.execute(orders_stmt)).scalars().all()}
    order_msg_stats = {}
    if need_msg_stats:
        order_ids = [o.id for o in gg_orders.values() if o is not None]
        if order_ids:
            stats_stmt = select(ChatMessage.order_id, func.count(ChatMessage.id), func.max(ChatMessage.created_at)).where(ChatMessage.order_id.in_(order_ids)).group_by(ChatMessage.order_id)
            order_msg_stats = {r[0]: (r[1], r[2]) for r in (await db.execute(stats_stmt)).all()}
    listed_ext = set()
    for inv in listed_invoices:
        listed_ext.update({inv, f'gg-{inv}', f'gg_{inv}', f'#{inv}'})
    wanted = [ChatConversation.unread_count > 0]
    if listed_ext:
        wanted.append(func.trim(ChatConversation.external_chat_id).in_(listed_ext))
    if listed_emails:
        wanted.append(func.lower(func.trim(ChatConversation.buyer_id)).in_(listed_emails))
    gg_convs_stmt = select(ChatConversation).where(ChatConversation.marketplace == 'ggsel', or_(ChatConversation.marketplace_account_id == account_id, ChatConversation.marketplace_account_id.is_(None)), or_(*wanted))
    all_gg_convs = list((await db.execute(gg_convs_stmt)).scalars().all())
    gg_convs_by_ext = {}
    for c in all_gg_convs:
        if c.external_chat_id:
            clean_ext = str(c.external_chat_id).strip()
            gg_convs_by_ext[clean_ext] = c
            num_only = clean_invoice(clean_ext)
            if num_only:
                gg_convs_by_ext[num_only] = c
        if c.buyer_id and '@' in c.buyer_id:
                gg_convs_by_ext[c.buyer_id.strip().lower()] = c
    return (gg_orders, order_msg_stats, all_gg_convs, gg_convs_by_ext)
async def sync_ggsel_debates_locked(service_cls: Any, db: AsyncSession, account: MarketplaceAccount, *, client: Any, ws_manager: Any, debate_read_failed_exc: Type[Exception], chat_list_unavailable_exc: Type[Exception], ensure_utc_fn: Any, parse_iso_fn: Any) -> int:
    # ***<module>.sync_ggsel_debates_locked: Failure: Different control flow
    client.max_retries = 0
    chats_data, list_truncated = await _fetch_unread_chats(client, account.seller_id)
    if chats_data is None:
        raise chat_list_unavailable_exc(f'GGsel: no chat list for account #{account.id}')
    else:
        new_msg_count = 0
        seen = service_cls._ggsel_seen.setdefault(account.id, {})
        reads_left = service_cls.GGSEL_MAX_DEBATE_READS
        reads_truncated = False
        need_stats = any((_opt_int(it.get('cnt_new')) == 0 for it in chats_data))
        listed_invoices = {inv for inv in (clean_invoice(it.get('id_i')) for it in chats_data) if inv}
        listed_emails = {str(it.get('email')).strip().lower() for it in chats_data if it.get('email') and '@' in str(it.get('email'))}
        gg_orders, order_msg_stats, all_gg_convs, gg_convs_by_ext = await _preload_ggsel_context(db, account.id, need_stats, listed_invoices, listed_emails)
        listed = set()
        unread_touched_convs = set()
        for item in chats_data:
            id_i = item.get('id_i')
            if not id_i:
                continue
            else:
                inv_id_str = clean_invoice(id_i)
                listed.add(inv_id_str)
                email = (item.get('email') or f'user_{inv_id_str}@ggsel').strip()
                buyer_name = email
                product_id = item.get('product')
                cnt_msg = _opt_int(item.get('cnt_msg'))
                cnt_new = _opt_int(item.get('cnt_new'))
                last_msg_raw = item.get('last_message')
                last_msg_dt = parse_iso_fn(last_msg_raw) if last_msg_raw else None
                signature = (cnt_msg, cnt_new, last_msg_raw)
                clean_email = email.lower()
                matched_conv = gg_convs_by_ext.get(f'gg-{inv_id_str}') or gg_convs_by_ext.get(inv_id_str) or (gg_convs_by_ext.get(clean_email) if '@' in clean_email else None)
                if matched_conv and cnt_new != 0:
                        unread_touched_convs.add(matched_conv.id)
                        matched_conv.unread_found_by_read = False
                if matched_conv and cnt_new == 0 and (service_cls._note_debate_unread(matched_conv.id, inv_id_str, 0) == 0) and (matched_conv.unread_count > 0 or matched_conv.status == 'waiting_reply'):
                                await _align_read_conv(service_cls, db, matched_conv, ws_manager, 'GGsel read align')
                linked_order = await resolve_linked_order(service_cls, db, inv_id_str, product_id, gg_orders)
                order_db_id = linked_order.id if linked_order else None
                if linked_order and matched_conv and (not matched_conv.order_id):
                            matched_conv.order_id = linked_order.id
                            await db.execute(update(ChatMessage).where(ChatMessage.conversation_id == matched_conv.id, ChatMessage.order_id.is_(None)).values(order_id=linked_order.id))
                if seen.get(inv_id_str) == signature:
                    continue
                else:
                    if order_db_id and order_db_id in order_msg_stats and (cnt_new == 0):
                                db_count, db_latest = order_msg_stats[order_db_id]
                                if cnt_msg is not None and cnt_msg > 0 and (db_count >= cnt_msg):
                                            seen[inv_id_str] = signature
                                            continue
                                if last_msg_dt and db_latest and (ensure_utc_fn(db_latest) >= ensure_utc_fn(last_msg_dt) - timedelta(seconds=2)):
                                            seen[inv_id_str] = signature
                                            continue
                    if reads_left <= 0:
                        reads_truncated = True
                        continue
                    else:
                        reads_left -= 1
                        if linked_order:
                            await enrich_order_from_cloned_lot(db, linked_order, product_id)
                        try:
                            with ggsel_chat_alerts.capture_alerts() as alerts:
                                fetched_new, last_conv = await service_cls._ingest_ggsel_debate_messages(db, client, account, inv_id_str, clean_email, buyer_name, order_db_id, strict=True)
                        except GGselRateLimited:
                            await db.commit()
                            raise
                        except debate_read_failed_exc as err:
                            logger.debug(f'[ChatSync] Failed to fetch debate messages for GGsel #{inv_id_str}: {err}')
                            pass
                        else:
                            seen[inv_id_str] = signature
                            new_msg_count += fetched_new
                            target_conv = last_conv or matched_conv
                            if target_conv:
                                if target_conv.unread_count > 0 and cnt_new != 0:
                                        unread_touched_convs.add(target_conv.id)
                                        target_conv.unread_found_by_read = False
                                if cnt_new is not None:
                                    prev_unread, prev_status = (target_conv.unread_count, target_conv.status)
                                    total_new = service_cls._note_debate_unread(target_conv.id, inv_id_str, cnt_new)
                                    if total_new == 0:
                                        target_conv.unread_count = 0
                                        if target_conv.status == 'waiting_reply':
                                            target_conv.status = 'open'
                                    else:
                                        target_conv.unread_count = total_new
                                        if cnt_new:
                                            target_conv.status = 'waiting_reply'
                                    if fetched_new or target_conv.unread_count != prev_unread or target_conv.status != prev_status:
                                        await db.commit()
                                    if (prev_unread > 0 or prev_status == 'waiting_reply') and target_conv.unread_count == 0:
                                            try:
                                                total_unread = await service_cls.get_total_unread_count(db)
                                                await ws_manager.broadcast('chat:read', {'conversation_id': target_conv.id})
                                                await ws_manager.broadcast('chat:unread_badge', {'total_unread': total_unread})
                                            except Exception as ws_err:
                                                logger.debug(f'[ChatSync] WS broadcast on GGsel debate align: {ws_err}')
                                            else:
                                                pass
                                else:
                                    if fetched_new:
                                        await db.commit()
                            else:
                                if fetched_new:
                                    await db.commit()
                            if alerts:
                                ggsel_chat_alerts.dispatch_alerts(buyer_name=buyer_name, messages=alerts, inv_id_str=inv_id_str, order=linked_order)
        if not list_truncated and (not reads_truncated):
                for c in all_gg_convs:
                    if c.unread_count <= 0:
                        continue
                    else:
                        if c.marketplace_account_id != account.id or c.id in unread_touched_convs or c.unread_found_by_read:
                            continue
                        else:
                            inv = clean_invoice(c.external_chat_id)
                            if inv and inv in listed:
                                    continue
                            tracked = service_cls._ggsel_debate_unread.get(c.id)
                            for k in list(tracked or ()):
                                if k not in listed:
                                    service_cls._note_debate_unread(c.id, k, 0)
                            total_left = service_cls._note_debate_unread(c.id, inv, 0) if inv else sum(service_cls._ggsel_debate_unread.get(c.id, {}).values())
                            if total_left == 0:
                                await _align_read_conv(service_cls, db, c, ws_manager, 'GGsel left filter_new=1')
        service_cls._ggsel_seen[account.id] = {k: v for k, v in seen.items() if k in listed}
        new_msg_count += await fallback_poll_active_orders(service_cls, db, account, client, listed, reads_left, debate_read_failed_exc)
        await db.commit()
        return new_msg_count