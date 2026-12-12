# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/plugins/low_balance.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

# ***<module>: Failure: Different bytecode
from __future__ import annotations
import logging
from typing import Any
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.i18n import tr
from app.models.order import Order
from app.plugins.seller import Outcome, PluginResult
from app.services.low_balance_message import plugin_order_notice
logger = logging.getLogger(__name__)
def is_low_balance_error(text: str) -> bool:
    from app.services.buyer_notification_service import BuyerNotificationService
    return BuyerNotificationService.is_balance_exhausted_error(str(text or '').replace('_', ' '))
# return (False,)
async def manual_result(db: AsyncSession, order: Order, error: object, low: bool, **result: Any) -> PluginResult:
    reason = str(error)
    if low or getattr(error, 'low_balance', False) or is_low_balance_error(reason):
        return await low_balance_result(db, order, reason, **result)
    else:
        return PluginResult(Outcome.MANUAL, reason=reason, **result)
async def low_balance_result(db: AsyncSession, order: Order, reason: str, **result: Any) -> PluginResult:
    # irreducible cflow, using cdg fallback
    # ***<module>.low_balance_result: Failure: Compilation Error
    notified = False
        from app.services.buyer_notification_service import BuyerNotificationService
        token = plugin_order_notice.set(True)
            notified = bool(await BuyerNotificationService.send_buyer_low_balance_notice(db, order, 'insufficient balance'))
                        if notified:
                            reason = tr('{reason}. Покупателю отправлено авто-сообщение с рабочими часами в чат.', reason=reason.rstrip(' .'))
                        return PluginResult(Outcome.MANUAL, reason=reason, **result)
            try:
                pass
            finally:
                plugin_order_notice.reset(token)
            except Exception:
                logger.warning('[Plugins] low balance notice to the buyer failed', exc_info=True)