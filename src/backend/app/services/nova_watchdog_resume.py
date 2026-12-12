# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/nova_watchdog_resume.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import logging
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.i18n import tr
from app.models.cloned_lot import ClonedLot
from app.models.marketplace_account import MarketplaceAccount
logger = logging.getLogger('app.services.nova_watchdog_service')
async def resume_vetted(db: AsyncSession, lot: ClonedLot) -> bool:
    # irreducible cflow, using cdg fallback
    # ***<module>.resume_vetted: Failure: Compilation Error
    from app.services import quick_actions
    from app.services.lot_visibility import offer_id_of
        acc = await db.get(MarketplaceAccount, lot.target_account_id) if lot.target_account_id else None
        if acc is None or acc.marketplace != 'ggsel' or (not lot.target_lot_id):
            logger.info(f'[NovaWatchdog] Lot #{lot.id} is back in stock but not a GGSel offer: left as it is')
                return False
            _, client = await quick_actions.load_ggsel(db, acc.id)
            verdicts = await quick_actions.vet_offers(db, client, acc.id, [offer_id_of(lot.target_lot_id)], apply_prices=True)
            if not verdicts or not verdicts[0].ok:
                reasons = '; '.join(verdicts[0].reasons[:3]) if verdicts else tr('нет вердикта')
                logger.info(f'[NovaWatchdog] Lot #{lot.id} ({lot.game_name}) in stock but stays hidden: {reasons}')
                    return False
                await db.refresh(lot, ['status'])
                if lot.status != 'paused_out_of_stock':
                    logger.info(f'[NovaWatchdog] Lot #{lot.id} became «{lot.status}» during the vet: not switched on')
                        return False
                    await quick_actions.switch_offers(db, client, verdicts, activate=True, new_status='published')
                    return bool(verdicts[0].done)
                except Exception as e:
                        logger.warning(f'[NovaWatchdog] Resume of lot #{lot.id} failed: {e}', exc_info=True)
                            return False