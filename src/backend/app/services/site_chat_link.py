# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/site_chat_link.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import logging
import re
from typing import Any, Dict, Optional
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.bounded_cache import set_bounded
from app.core.i18n import tr
from app.models.marketplace_account import MarketplaceAccount
from app.models.order import Order
logger = logging.getLogger(__name__)
GGSEL_MESSAGES_URL = 'https://seller.ggsel.com/messages'
GGSEL_CHAT_URL = GGSEL_MESSAGES_URL + '?chatId={}'
PLATI_CHAT_URL = 'https://my.digiseller.com/inside/purchases_inv_detail.asp?id_i={}&view=debate'
CHAT_ID_CACHE_MAX = 2000
_ggsel_chat_ids: Dict[int, int] = {}
def _remember_chat_id(order_num: int, chat_id: int) -> None:
    set_bounded(_ggsel_chat_ids, order_num, chat_id, CHAT_ID_CACHE_MAX)
def order_number(external_order_id: Optional[str]) -> Optional[int]:
    digits = re.sub('\\D', '', str(external_order_id or ''))
    return int(digits) if digits else None
async def _ggsel_account(db: AsyncSession, order: Order) -> Optional[MarketplaceAccount]:
    if order.marketplace_account_id:
        account = await db.get(MarketplaceAccount, order.marketplace_account_id)
        if account is not None:
            return account
    return (await db.execute(select(MarketplaceAccount).where(MarketplaceAccount.marketplace == 'ggsel', MarketplaceAccount.is_active == True))).scalars().first()
async def ggsel_chat_id(db: AsyncSession, order: Order) -> Optional[int]:
    number = order_number(order.external_order_id)
    if number is None:
        return
    else:
        if number in _ggsel_chat_ids:
            return _ggsel_chat_ids[number]
        else:
            account = await _ggsel_account(db, order)
            if account is None:
                return
            else:
                from app.services.review_sync import ggsel_client
                chat_id = (await (await ggsel_client(account)).fetch_web_order(number)).get('chat_id')
                if not chat_id:
                    return
                else:
                    _remember_chat_id(number, int(chat_id))
                    return int(chat_id)
async def site_chat_link(db: AsyncSession, order: Order) -> Dict[str, Any]:
    # irreducible cflow, using cdg fallback
    # ***<module>.site_chat_link: Failure: Compilation Error
    number = order_number(order.external_order_id)
    if order.marketplace == 'digiseller' and number is not None:
        return {'url': PLATI_CHAT_URL.format(number), 'exact': True, 'note': None}
    if order.marketplace == 'ggsel':
        chat_id = await ggsel_chat_id(db, order)
            if chat_id:
                return {'url': GGSEL_CHAT_URL.format(chat_id), 'exact': True, 'note': None}
            else:
                return {'url': GGSEL_MESSAGES_URL, 'exact': False, 'note': tr('GGSel не вернул чат этого заказа')}
        return {'url': None, 'exact': False, 'note': tr('Для этой площадки ссылки на чат нет')}
            except Exception as e:
                    logger.warning(f'[SiteChat] GGSel chat of {order.external_order_id} not resolved: {e}')
                    return {'url': GGSEL_MESSAGES_URL, 'exact': False, 'note': tr('Чат заказа не определён: {e}', e=e)}