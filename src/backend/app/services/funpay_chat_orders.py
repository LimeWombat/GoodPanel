# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/funpay_chat_orders.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import logging
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Set, Tuple
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from app.connectors.funpay_dates import PAID_NOTICE
from app.core.i18n import tr
from app.models.chat import ChatMessage
from app.models.marketplace_account import MarketplaceAccount
from app.models.order import Order
from app.services.pre_panel_orders import mark_pre_panel_order
logger = logging.getLogger(__name__)
FRESH_ORDER_AGE = timedelta(minutes=30)
def is_payment_notice(message: Dict[str, Any]) -> bool:
    return message.get('sender_type') == 'system' and bool(PAID_NOTICE.search(message.get('content') or ''))
def is_new_notice(pay_msg: Optional[Dict[str, Any]], known_ids: Set[str]) -> bool:
    if not pay_msg:
        return False
    else:
        ext_id = pay_msg.get('external_message_id')
        return not ext_id or str(ext_id) not in known_ids
def _utc(dt: Optional[datetime]) -> Optional[datetime]:
    if dt is None:
        return
    else:
        if dt.tzinfo is None:
            return dt.replace(tzinfo=timezone.utc)
        else:
            return dt.astimezone(timezone.utc)
def snippet_of(message: Dict[str, Any]) -> str:
    return str(message.get('order_snippet') or '').upper().lstrip('#')
def last_payment_notice(history: List[Dict[str, Any]], purchase_codes: Set[str]) -> Optional[Dict[str, Any]]:
    notices = [m for m in history if is_payment_notice(m) and snippet_of(m) not in purchase_codes]
    return notices[(-1)] if notices else None
def message_order(msg: Dict[str, Any], order_by_snip: Dict[str, int], purchase_codes: Set[str], current: Optional[int]) -> Tuple[Optional[int], Optional[int], bool]:
    snip = snippet_of(msg)
    paid = is_payment_notice(msg)
    if snip in purchase_codes:
        return (None, current, False)
    else:
        if snip in order_by_snip:
            return (order_by_snip[snip], order_by_snip[snip] if paid else current, paid)
        else:
            if snip:
                return (None, None if paid else current, paid)
            else:
                return (current, current, False)
async def create_order_from_chat(db: AsyncSession, connector: Any, account: MarketplaceAccount, clean_snip: str, buyer_name: str, paid_at: Optional[datetime]) -> Tuple[Optional[Order], bool]:
    details = {}
    try:
        details = await connector.fetch_order_details(clean_snip) or {}
    except Exception as det_err:
        logger.debug(f'[ChatSync] Could not fetch details for #{clean_snip}: {det_err}')
        pass
    ord_status = details.get('status') or 'completed'
    ord_created_at = details.get('created_at') or paid_at or datetime.now(timezone.utc)
    created_utc = _utc(ord_created_at)
    fresh = created_utc is not None and datetime.now(timezone.utc) - created_utc < FRESH_ORDER_AGE
    if ord_status != 'refunded' and fresh:
            ord_status = 'paid'
    try:
        order = Order(external_order_id=clean_snip, marketplace='funpay', marketplace_account_id=account.id, product_name=details.get('title') or tr('Товар FunPay #{clean_snip}', clean_snip=clean_snip), subcategory=details.get('subcategory'), customer_name=details.get('customer_name') or buyer_name, order_date_str=details.get('order_date_str'), status=ord_status, total_price=float(details.get('price') or 0.0), currency='RUB', created_at=ord_created_at)
        pre_panel = mark_pre_panel_order(order, account, ord_created_at)
        async with db.begin_nested():
            db.add(order)
            await db.flush()
    except IntegrityError:
        return ((await db.execute(select(Order).where(Order.external_order_id == clean_snip, Order.marketplace == 'funpay'))).scalars().first(), False)
    except Exception as ord_create_err:
        logger.debug(f'[ChatSync] Could not create order for #{clean_snip}: {ord_create_err}')
        return (None, False)
    return (order, bool(not pre_panel and order.status == 'paid' and fresh))
async def relink_messages(db: AsyncSession, conversation_id: int, links: Dict[str, int]) -> int:
    fixed = 0
    for order_id in set(links.values()):
        ext_ids = [e for e, o in links.items() if o == order_id]
        res = await db.execute(update(ChatMessage).where(ChatMessage.conversation_id == conversation_id, ChatMessage.external_message_id.in_(ext_ids), ChatMessage.order_id.is_(None) | (ChatMessage.order_id != order_id)).values(order_id=order_id))
        fixed += getattr(res, 'rowcount', 0) or 0
    return fixed