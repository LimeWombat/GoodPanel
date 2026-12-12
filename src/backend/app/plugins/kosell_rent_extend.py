# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/plugins/kosell_rent_extend.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from __future__ import annotations
from typing import Any, Dict
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.i18n import tr
from app.models import kosell as km
from app.models.kosell import KosellRental, KosellRentalStatus, aware, msk
from app.models.order import Order
from app.plugins import kosell_rent_texts as T
from app.plugins.messages import say
from app.plugins.seller import Outcome, PluginResult
from app.services import money_journal
SUPPLIER_PREFIX = 'kosell:'
def not_recorded_reason() -> str:
    return tr('продление оплачено на KOSell, но не записано у нас — проверьте срок на KOSell, повторно не продлевайте')
async def finish_extension(db: AsyncSession, order: Order, row: KosellRental, parent: KosellRental, hours: int, cost: float, res: Dict[str, Any], settings: Dict[str, Any]) -> PluginResult:
    paid = paid_rub(res, cost)
    done_at, parent_uid, parent_exp = (km.utcnow(), parent.rental_uid, parent.expires_at)
    outcome, shifted = await km.shift_active_rent(db, parent.id, hours, done_at)
    row.status, row.ended_at, row.end_reason = (KosellRentalStatus.ENDED.value, done_at, 'merged')
    row.cost_rub, row.updated_at = (paid, done_at)
    sid = f'{SUPPLIER_PREFIX}{parent_uid}'
    if outcome == km.CONFLICT:
        row.end_reason, row.expires_at = ('paid_not_recorded', parent_exp)
        await db.commit()
        await money_journal.finish_purchase(db, order, 'ok')
        reason = not_recorded_reason()
        return PluginResult(Outcome.MANUAL, reason=reason, supplier_order_id=sid, cost_rub=paid)
    else:
        if shifted is None or shifted.expires_at is None:
            row.end_reason, row.expires_at = ('paid_rent_ended', parent_exp)
            await db.commit()
            await money_journal.finish_purchase(db, order, 'ok')
            reason = tr('продление оплачено на KOSell, но аренда уже завершилась — выдайте доступ или продлите вручную')
            return PluginResult(Outcome.MANUAL, reason=reason, supplier_order_id=sid, cost_rub=paid)
        else:
            new_exp = aware(shifted.expires_at)
            row.expires_at = new_exp
            await db.commit()
            await money_journal.finish_purchase(db, order, 'ok')
            msg = say(settings, T.MSG_EXTENDED, hours=hours, end=msk(new_exp))
            return PluginResult(Outcome.DELIVERED, message=msg, supplier_order_id=sid, cost_rub=paid)
def paid_rub(answer: Dict[str, Any], fallback: float) -> float:
    rub = answer.get('price_rub')
    if rub is not None:
        try:
            return round(float(rub), 2)
        except (TypeError, ValueError):
            return fallback
    else:
        if str(answer.get('currency') or '').upper() == 'RUB' and answer.get('price_paid') is not None:
            try:
                return float(answer['price_paid'])
            except (TypeError, ValueError):
                return fallback
        else:
            return fallback