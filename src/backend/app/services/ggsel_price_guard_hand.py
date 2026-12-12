# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/ggsel_price_guard_hand.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import logging
from typing import TYPE_CHECKING, Any, Dict, List, Optional
from app.core.i18n import tr
from app.models.cloned_lot import ClonedLot
from app.services import business_rules, supplier_modules
from app.services.fx_rate_service import get_usd_rub_for_cost
from app.services.ggsel_live_offers import all_offers
from app.services.ggsel_repricer_skip import manual_lot_ids
if TYPE_CHECKING:
    from app.services.ggsel_price_guard import GuardReport
    from app.services.quick_actions import Verdict
logger = logging.getLogger(__name__)
def _hold(v: 'Verdict', loss: Optional[str], problems: List[str]) -> None:
    v.ok = False
    if loss:
        v.reasons.append(tr('ручная цена не даёт {amount:.0%} прибыли — оффер ждёт, пока цену поднимут: {details}', amount=business_rules.stop_ratio() - 1, details=loss))
    if problems:
        v.reasons.append(tr('ручную цену нечем сверить с ценой Nova — оффер ждёт следующей проверки: {details}', details='; '.join(problems)))
async def hold_hand_priced(client: Any, lots: Dict[str, ClonedLot], verdicts: List['Verdict'], live: Optional[Dict[str, Dict[str, Any]]]=None, usd_rub: Optional[float]=None, progress: Optional[Any]=None) -> List['Verdict']:
    await _check_all(client, lots, verdicts, live, usd_rub)
    if progress:
        progress(len(verdicts), len(verdicts), '')
    return verdicts
async def _check_all(client: Any, lots: Dict[str, ClonedLot], verdicts: List['Verdict'], live: Optional[Dict[str, Dict[str, Any]]], usd_rub: Optional[float]) -> None:
    # irreducible cflow, using cdg fallback
    # ***<module>._check_all: Failure: Compilation Error
    manual = manual_lot_ids()
    held = [v for v in verdicts if v.ok and v.lot_id in manual and (str(v.offer_id) in lots)]
    if not held or not supplier_modules.available():
        return None
    else:
        from app.connectors.nova_gifts_client import NovaGiftsClient
        from app.services import ggsel_price_guard as g
        try:
            if live is None:
                live = {str(o.get('id')): o for o in await all_offers(client)}
            if usd_rub is None:
                usd_rub = await get_usd_rub_for_cost()
        except Exception as e:
            logger.warning(f'[PriceGuard] hand-priced offers not checked: {e}', exc_info=True)
            for v in held:
                _hold(v, None, [tr('не удалось проверить цену: {e}', e=e)])
        else:
            nova = g._MemoNova(NovaGiftsClient(), ttl=g._MemoNova.SHARED_TTL_SECONDS)
            for v in held:
                pass
            lot, offer = (lots[str(v.offer_id)], live.get(str(v.offer_id)))
            report = g.GuardReport()
                if offer is None:
                    _hold(v, None, [tr('оффер не найден на GGSel')])
                        continue
                    loss = await g.GGselPriceGuard.check_offer(client, nova, lot, offer, usd_rub, report)
                        if loss or report.unverified:
                            _hold(v, loss, report.unverified)
                        except Exception as e:
                                logger.warning(f'[PriceGuard] hand-priced offer {v.offer_id} check failed: {e}', exc_info=True)
                                _hold(v, None, [tr('не удалось проверить цену: {e}', e=e)])
async def notify(report: 'GuardReport') -> None:
    if not report.hidden_paused and (not report.loss_paused):
        return
    else:
        from app.services.telegram_notifier import TelegramNotifier
        lines = [tr('🛡 <b>Сторож цен GGSel</b>')]
        if report.hidden_paused:
            lines.append(tr('\nВыключено {count} офферов, скрытых в базе, но активных на GGSel:', count=len(report.hidden_paused)))
            lines += [f'• {x}' for x in report.hidden_paused[:20]]
        if report.loss_paused:
            lines.append(tr('\nВыключено {count} офферов с прибылью ниже {amount:.0%} после комиссии (статус paused_loss):', count=len(report.loss_paused), amount=business_rules.stop_ratio() - 1))
            lines += [f'• {x}' for x in report.loss_paused[:20]]
            lines.append(tr('\nЦену поправит репрайсер; оффер включится сам, как только цены дадут от 12% чистыми.'))
            if report.hand_priced:
                lines.append(tr('\nЦена задана вручную у {lots}: репрайсер её не трогает — поднимите цену, оффер включится сам на следующем проходе.', lots=', '.join(report.hand_priced)))
        try:
            await TelegramNotifier.send_message('\n'.join(lines))
        except Exception as e:
            logger.warning(f'[PriceGuard] Telegram alert failed: {e}', exc_info=True)