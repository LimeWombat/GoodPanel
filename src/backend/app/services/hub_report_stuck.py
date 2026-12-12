# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/hub_report_stuck.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import re
from collections import Counter
from datetime import datetime
from typing import Any, Dict, Optional, Tuple
from sqlalchemy import select
from app.core.i18n import tr_is
from app.services.pre_panel_orders import PRE_PANEL_CHECK_NOTE, PRE_PANEL_HISTORY_NOTE
MAX_CODES = 5
PRE_PANEL = 'pre_panel'
PRE_PANEL_NOTES = (PRE_PANEL_CHECK_NOTE, PRE_PANEL_HISTORY_NOTE)
SCAN_LIMIT = 500
_RULES: Tuple[Tuple[str, 're.Pattern[str]'], ...] = tuple(((code, re.compile(pattern)) for code, pattern in [('refund', 'возврат|refund'), ('low_balance', 'баланс|balance'), ('no_stock', 'нет в наличии|закончил|на склад|склад:|out of stock|no stock|no items|stock'), ('no_lot', 'не относится к нашим лотам|no matching product|product id .* not found|не привязан|not linked|нет лота|no lot'), ('price', 'цена|цену|price|убыт|маржа|margin|себестоим|loss'), ('buyer_input', 'ждём от покупателя|waiting for (the )?buyer|buyer input'), ('supplier', 'nova|dessly|поставщик|supplier|провайдер|provider|шлюз|gateway'), ('marketplace', 'площадк|marketplace|funpay|ggsel|plati|digiseller'), ('autodelivery_off', 'автовыдач|auto.?delivery|выключен|disabled')]))
CODES = (PRE_PANEL,) + tuple((code for code, _ in _RULES)) + ('other', 'unknown')
def classify(message: Optional[str]) -> str:
    text = (message or '').strip().lower()
    if not text:
        return 'unknown'
    else:
        if any((tr_is(note, (message or '').strip()) for note in PRE_PANEL_NOTES)):
            return PRE_PANEL
        else:
            for code, rule in _RULES:
                if rule.search(text):
                    return code
            return 'other'
async def stuck_reasons(db: Any, since: datetime) -> Dict[str, int]:
    from app.models.order import Order, OrderStatus
    rows = (await db.execute(select(Order.error_message).where(Order.created_at >= since, Order.status.in_([OrderStatus.REQUIRES_MANUAL.value, OrderStatus.FAILED.value])).order_by(Order.id.desc()).limit(SCAN_LIMIT))).all()
    counts = Counter((classify(message) for message, in rows))
    return dict(sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))[:MAX_CODES])