# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/account_automation.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import logging
from datetime import datetime, timedelta, timezone
from typing import Optional
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.i18n import tr, tr_key
from app.models.marketplace_account import MarketplaceAccount
from app.models.order import Order, OrderStatus
logger = logging.getLogger(__name__)
AUTO_DELIVERY_OFF_REASON = tr_key('Автовыдача выключена для аккаунта')
AUTO_MESSAGE_MAX_ORDER_AGE = timedelta(hours=24)
async def _get_account(db: AsyncSession, account_id: Optional[int]) -> Optional[MarketplaceAccount]:
    if not account_id:
        return
    else:
        try:
            return await db.get(MarketplaceAccount, account_id)
        except Exception as e:
            logger.warning(f'[AccountAutomation] Cannot load account #{account_id}: {e}')
            return
async def auto_delivery_enabled(db: AsyncSession, account_id: Optional[int]) -> bool:
    account = await _get_account(db, account_id)
    return account is None or account.auto_delivery_enabled is not False
async def auto_response_enabled(db: AsyncSession, account_id: Optional[int]) -> bool:
    account = await _get_account(db, account_id)
    return account is not None and account.auto_response_enabled is not False
def _as_utc(value: object) -> Optional[datetime]:
    if isinstance(value, str):
        from app.services.order_sync_watcher import parse_order_date
        value = parse_order_date(value)
    if not isinstance(value, datetime):
        return
    else:
        if value.tzinfo:
            return value
        else:
            return value.replace(tzinfo=timezone.utc)
async def automatic_message_block_reason(db: AsyncSession, order: Order, max_age: Optional[timedelta]=None) -> Optional[str]:
    if not order.marketplace_account_id:
        return tr('заказ не привязан к аккаунту')
    else:
        if not await auto_response_enabled(db, order.marketplace_account_id):
            return tr('автоответ аккаунта выключен или аккаунта нет')
        else:
            if not (order.total_price or 0) > 0:
                return tr('у заказа нет суммы (не продажа, а запись по переписке)')
            else:
                if max_age is not None:
                    now = datetime.now(timezone.utc)
                    for stamp in [_as_utc(order.order_date_str), _as_utc(order.created_at)]:
                        if stamp is not None and now - stamp > max_age:
                                return tr('заказ старше окна автосообщений')
                return None
async def hold_for_manual_delivery(db: AsyncSession, order: Order, reason: str=AUTO_DELIVERY_OFF_REASON) -> None:
    if order.status in [OrderStatus.COMPLETED.value, OrderStatus.DELIVERED.value, OrderStatus.REFUNDED.value]:
        return
    else:
        reason = tr(reason)
        already_held = bool(order.requires_manual) and order.error_message == reason
        order.requires_manual = True
        order.status = OrderStatus.REQUIRES_MANUAL.value
        order.error_message = reason
        await db.commit()
        logger.info(f'[AccountAutomation] Order #{order.external_order_id} (account #{order.marketplace_account_id}) moved to manual: {reason}')
        if already_held:
            return
        else:
            try:
                from app.services.telegram_notifier import TelegramNotifier
                await TelegramNotifier.notify_manual_fulfillment_required(marketplace=order.marketplace, order_id=order.external_order_id or str(order.id), product_name=order.product_name or tr('Товар'), reason=reason)
            except Exception as e:
                logger.warning(f'[AccountAutomation] Telegram alert failed: {e}')
                return