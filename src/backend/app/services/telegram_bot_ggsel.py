# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/telegram_bot_ggsel.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import logging
from typing import Any, Optional
from app.core.i18n import tr
from app.db.session import async_session_factory
from app.models.marketplace_account import MarketplaceAccount
from app.services import quick_actions
logger = logging.getLogger(__name__)
async def activate_vetted(client: Any, account: Optional[MarketplaceAccount], offer_id: str) -> bool:
    if account is None:
        return False
    else:
        async with async_session_factory() as db:
            verdicts = await quick_actions.vet_offers(db, client, account.id, [str(offer_id)], apply_prices=True)
            await quick_actions.switch_offers(db, client, verdicts, activate=True, new_status='published')
        if verdicts and verdicts[0].done:
            return True
        else:
            reasons = '; '.join(verdicts[0].reasons[:3]) if verdicts else tr('нет вердикта')
            logger.info(f'[TelegramBot] GGSel offer {offer_id} not switched on: {reasons}')
            from app.services.telegram_notifier import TelegramNotifier
            try:
                await TelegramNotifier.send_message(tr('GGSel оффер {offer_id} не включён: {reasons}', offer_id=offer_id, reasons=reasons))
            except Exception as e:
                logger.warning(f'[TelegramBot] refusal notice failed: {e}', exc_info=True)
                return False
            return False