# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/ggsel_chat_poll_fallback.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from __future__ import annotations
import logging
import re
import time
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Set, Tuple, Type
from sqlalchemy import and_, case, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.bounded_cache import set_bounded, set_ttl_timestamp
from app.core.ggsel_pace import GGselRateLimited
from app.models.chat import ChatConversation, ChatMessage
from app.models.cloned_lot import ClonedLot
from app.models.marketplace_account import MarketplaceAccount
from app.models.order import Order, OrderStatus
from app.services import ggsel_chat_alerts
from app.services.chat_attachments import IMAGE_PLACEHOLDER, localize_attachments
from app.services.lot_delivery_guard import OPEN_ORDER_STATUSES
logger = logging.getLogger(__name__)
FALLBACK_COOLDOWN_SECONDS = 60.0
FALLBACK_CLOSED_COOLDOWN_SECONDS = 600.0
FALLBACK_MAX_READS_PER_PASS = 3
RECENT_ORDER_WINDOW_HOURS = 24
OPEN_ORDER_WINDOW_HOURS = 72
_OPEN_ORDER_STATUSES = frozenset(OPEN_ORDER_STATUSES)
_fallback_last_at: Dict[int, float] = {}
_invoice_last_read: Dict[Tuple[int, str], float] = {}
def reset_fallback_state() -> None:
    _fallback_last_at.clear()
    _invoice_last_read.clear()
_INVOICE_NOISE = re.compile('gg[-_]|#', re.IGNORECASE)
def clean_invoice(raw: Any) -> str:
    return _INVOICE_NOISE.sub('', str(raw or '')).strip()
async def resolve_linked_order(service_cls: Any, db: AsyncSession, inv_id_str: str, product_id: Any, gg_orders: Dict[str, Optional[Order]]) -> Optional[Order]:
    linked = gg_orders.get(inv_id_str)
    if linked:
        if not getattr(linked, 'external_product_id', None) and product_id:
                linked.external_product_id = str(product_id)
                db.add(linked)
        return linked
    else:
        if inv_id_str not in gg_orders and time.monotonic() - service_cls._ggsel_missing_orders.get(inv_id_str, (-1000000000.0)) >= 600.0:
                find_stmt = select(Order).where(Order.marketplace == 'ggsel', or_(Order.external_order_id.in_([inv_id_str, f'#{inv_id_str}']), Order.external_order_id.ilike(f'gg-{inv_id_str}')))
                found = (await db.execute(find_stmt)).scalars().first()
                if found:
                    if not getattr(found, 'external_product_id', None) and product_id:
                            found.external_product_id = str(product_id)
                            db.add(found)
                    gg_orders[inv_id_str] = found
                    service_cls._ggsel_missing_orders.pop(inv_id_str, None)
                    return found
                else:
                    gg_orders[inv_id_str] = None
                    set_ttl_timestamp(service_cls._ggsel_missing_orders, inv_id_str, 600.0, 2000)
        return None
async def enrich_order_from_cloned_lot(db: AsyncSession, order: Order, product_id: Any) -> None:
    # irreducible cflow, using cdg fallback
    # ***<module>.enrich_order_from_cloned_lot: Failure: Compilation Error
    if order.product_image_url and order.external_product_id:
        return
        cl_conditions = []
        if product_id:
            cl_conditions.append(ClonedLot.target_lot_id == str(product_id))
            cl_conditions.append(ClonedLot.target_lot_id == f'gg-{product_id}')
        if order.product_name:
            cl_conditions.append(ClonedLot.game_name.ilike(f'%{order.product_name[:30]}%'))
            cl_conditions.append(ClonedLot.source_lot_title.ilike(f'%{order.product_name[:30]}%'))
        if not cl_conditions:
            return
            cl_item = (await db.execute(select(ClonedLot).where(or_(*cl_conditions)).limit(1))).scalar_one_or_none()
            if not cl_item:
                return
                changed = False
                if cl_item.image_url and (not order.product_image_url):
                        order.product_image_url = cl_item.image_url
                        changed = True
                if not order.external_product_id:
                    m_id = re.search('(\\d{6,})', str(cl_item.target_lot_id or ''))
                    if m_id:
                        order.external_product_id = m_id.group(1)
                        changed = True
                if changed:
                    db.add(order)
                    await db.flush()
            except Exception as err:
                    logger.debug(f'[ChatSync] Could not resolve GGsel product metadata for #{product_id}: {err}')
async def _load_convs_by_msg_order(db: AsyncSession, order_ids: List[int]) -> Dict[int, ChatConversation]:
    if not order_ids:
        return {}
    else:
        rows = (await db.execute(select(ChatMessage.order_id, ChatConversation).join(ChatConversation, ChatConversation.id == ChatMessage.conversation_id).where(ChatMessage.order_id.in_(order_ids), ChatConversation.marketplace == 'ggsel').distinct())).all()
        return {oid: conv for oid, conv in rows if oid is not None}
async def fallback_poll_active_orders(service_cls: Any, db: AsyncSession, account: MarketplaceAccount, client: Any, already_read: Set[str], reads_left: int, debate_read_failed_exc: Type[Exception]) -> int:
    # ***<module>.fallback_poll_active_orders: Failure: Different control flow
    budget = min(reads_left, FALLBACK_MAX_READS_PER_PASS)
    if budget <= 0:
        return 0
    else:
        cache_key = account.id
        now_mono = time.monotonic()
        last_at = _fallback_last_at.get(cache_key)
        if last_at is not None and now_mono - last_at < FALLBACK_COOLDOWN_SECONDS:
            return 0
        else:
            set_bounded(_fallback_last_at, cache_key, now_mono, 200)
            now_utc = datetime.now(timezone.utc)
            open_since = now_utc - timedelta(hours=OPEN_ORDER_WINDOW_HOURS)
            recent_since = now_utc - timedelta(hours=RECENT_ORDER_WINDOW_HOURS)
            stmt = select(Order, ChatConversation).outerjoin(ChatConversation, ChatConversation.order_id == Order.id).where(Order.marketplace == 'ggsel', Order.marketplace_account_id == account.id, or_(and_(Order.status.in_(_OPEN_ORDER_STATUSES), Order.created_at >= open_since), Order.created_at >= recent_since, and_(ChatConversation.status == 'waiting_reply', Order.created_at >= open_since))).order_by(case((Order.status == OrderStatus.PENDING.value, 1), else_=0), Order.created_at.desc()).limit(100)
            rows = (await db.execute(stmt)).all()
            if not rows:
                return 0
            else:
                msg_convs = await _load_convs_by_msg_order(db, [o.id for o, c in rows if c is None])
                candidates = []
                seen_inv = set()
                for order, conv in rows:
                    conv = conv or msg_convs.get(order.id)
                    inv_id_str = clean_invoice(order.external_order_id)
                    if not inv_id_str or not inv_id_str.isdigit() or inv_id_str in already_read or (inv_id_str in seen_inv):
                        continue
                    else:
                        seen_inv.add(inv_id_str)
                        is_open = order.status in _OPEN_ORDER_STATUSES or (conv is not None and conv.status == 'waiting_reply')
                        cooldown = FALLBACK_COOLDOWN_SECONDS if is_open else FALLBACK_CLOSED_COOLDOWN_SECONDS
                        inv_last = _invoice_last_read.get((account.id, inv_id_str))
                        if inv_last is not None and now_mono - inv_last < cooldown:
                                continue
                        unpaid = order.status == OrderStatus.PENDING.value and (not (conv is not None and conv.status == 'waiting_reply'))
                        candidates.append((2 if unpaid else 0 if is_open else 1, inv_last or 0.0, inv_id_str, order, conv))
                if not candidates:
                    return 0
                else:
                    candidates.sort(key=lambda item: (item[0], item[1]))
                    added_total = 0
                    for _, _, inv_id_str, order, conv in candidates[:budget]:
                        set_bounded(_invoice_last_read, (account.id, inv_id_str), now_mono, 1000)
                        buyer_name = (conv.buyer_name if conv and conv.buyer_name else order.customer_name) or f'user_{inv_id_str}@ggsel'
                        raw_email = conv.buyer_id if conv and conv.buyer_id and ('@' in conv.buyer_id) else buyer_name
                        clean_email = raw_email.strip().lower()
                        try:
                            with ggsel_chat_alerts.capture_alerts() as alerts:
                                fetched_new, found_conv = await service_cls._ingest_ggsel_debate_messages(db, client, account, inv_id_str, clean_email, buyer_name, order.id, strict=True)
                        except GGselRateLimited:
                            await db.commit()
                            raise
                        except debate_read_failed_exc as err:
                            logger.debug(f'[ChatSync] Fallback read failed for GGsel #{inv_id_str}: {err}')
                        else:
                            added_total += fetched_new
                            if fetched_new:
                                await db.commit()
                            if found_conv is not None and fetched_new and (found_conv.unread_count > 0) and (not found_conv.unread_found_by_read):
                                            found_conv.unread_found_by_read = True
                                            await db.commit()
                            if alerts:
                                ggsel_chat_alerts.dispatch_alerts(buyer_name=buyer_name, messages=alerts, inv_id_str=inv_id_str, order=order)
                    return added_total
async def load_stored_debate_flags(db: AsyncSession, inv_id_str: str, raw_messages: List[Dict[str, Any]]) -> Dict[str, Tuple[bool, Optional[int]]]:
    ext_ids = [f"gg_{inv_id_str}_{m['id']}" for m in raw_messages if m.get('id')]
    if not ext_ids:
        return {}
    else:
        rows = (await db.execute(select(ChatMessage.external_message_id, ChatMessage.is_read, ChatMessage.order_id).where(ChatMessage.external_message_id.in_(ext_ids)))).all()
        return {r[0]: (bool(r[1]), r[2]) for r in rows if r[0]}
def should_skip_stored_debate_msg(prev: Optional[Tuple[bool, Optional[int]]], *, is_buyer: bool, is_read: bool, msg: Dict[str, Any], order_db_id: Optional[int]) -> bool:
    return prev is not None and (not (msg.get('is_img') == 1 or msg.get('url'))) and (not is_buyer or (not is_read or prev[0])) and (not order_db_id or prev[1] is not None)
async def extract_debate_content(msg: Dict[str, Any]) -> Tuple[str, Any]:
    text = (msg.get('message') or '').strip()
    attachments = None
    if msg.get('is_img') == 1 or msg.get('url'):
        img_url = msg.get('url')
        if img_url:
            attachments = await localize_attachments([{'url': img_url, 'preview': msg.get('preview') or img_url}])
    if not text and attachments:
            text = IMAGE_PLACEHOLDER
    return (text, attachments)