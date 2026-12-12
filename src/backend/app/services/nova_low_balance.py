# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/nova_low_balance.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import html
import logging
import math
from typing import Any, Awaitable, Callable, Dict, Iterable, Optional
from app.core.i18n import tr
from app.services import business_rules, nova_balance_variants
logger = logging.getLogger(__name__)
def lot_max_cost_usd(lot: object) -> Optional[float]:
    costs = nova_balance_variants.for_sale_costs(lot)
    base = getattr(lot, 'wholesale_cost_usd', None)
    if isinstance(base, (int, float)) and base > 0:
            costs.append(float(base))
    return max(costs) if costs else None
def usd_balance(answer: Dict[str, Any]) -> Optional[float]:
    value = answer.get('balance')
    if not answer.get('ok') or not isinstance(value, (int, float)) or answer.get('currency', 'USD') != 'USD':
        return None
    else:
        return float(value)
def short(balance: float, limit: float) -> bool:
    return 0 < balance < limit and business_rules.nova_balance_hide()
def too_costly(lot: object, balance: Optional[float]) -> bool:
    if balance is None:
        return False
    else:
        cost = lot_max_cost_usd(lot)
        return cost is not None and cost > balance
def pause_summary(names: Iterable[str], balance: float, currency: str) -> str:
    items = [html.escape(str(n)) for n in names]
    shown = '\n'.join((f'• {n}' for n in items[:15]))
    more = tr('\n…и ещё {count}', count=len(items) - 15) if len(items) > 15 else ''
    return tr('⏸️ <b>Баланс Nova {balance:.2f} {currency}: скрыто лотов — {count}</b>\nЗакупка у Nova дороже баланса. Лоты включатся сами после пополнения, если товар есть у Nova.\n\n{shown}{more}', balance=balance, currency=html.escape(str(currency)), count=len(items), shown=shown, more=more)
def resume_summary(names: Iterable[str], balance: Optional[float], currency: str) -> str:
    items = [html.escape(str(n)) for n in names]
    shown = '\n'.join((f'• {n}' for n in items[:15]))
    more = tr('\n…и ещё {count}', count=len(items) - 15) if len(items) > 15 else ''
    return tr('▶️ <b>Включено лотов Nova — {count}</b> (баланс {balance})\n\n{shown}{more}', balance=f'{balance:.2f} {html.escape(str(currency))}' if balance is not None else '?', count=len(items), shown=shown, more=more)
async def hide(db: Any, lot: Any, set_marketplace_status: Callable[..., Awaitable[bool]]) -> bool:
    if not await set_marketplace_status(db, lot, active=False):
        return False
    else:
        lot.status = 'paused_out_of_stock'
        return True
async def pause(db: Any, lot: Any, set_marketplace_status: Callable[..., Awaitable[bool]], stats: Dict[str, Any]) -> None:
    if not await hide(db, lot, set_marketplace_status):
        if not lot.target_lot_id or not lot.target_account_id:
            logger.debug(f'[NovaWatchdog] Lot #{lot.id} costs more than the Nova balance, no marketplace lot to hide')
            return
        else:
            logger.warning(f'[NovaWatchdog] Lot #{lot.id} costs more than the Nova balance, hide failed: retry next pass')
            return
    else:
        await db.commit()
        stats['paused_low_balance'] = stats.get('paused_low_balance', 0) + 1
        stats.setdefault('low_balance_names', []).append(lot.game_name or f'#{lot.id}')
        logger.warning(f'[NovaWatchdog] Lot #{lot.id} ({lot.game_name}) costs more than the Nova balance: paused')
async def hide_if_costly(db: Any, lot: Any, balance: Optional[float], set_marketplace_status: Callable[..., Awaitable[bool]], stats: Dict[str, Any]) -> bool:
    if balance is None:
        return False
    else:
        if not business_rules.nova_balance_hide():
            await nova_balance_variants.handled(db, lot, math.inf, stats)
            return False
        else:
            verdict = await nova_balance_variants.handled(db, lot, balance, stats)
            if verdict == nova_balance_variants.KEEP:
                return False
            else:
                if verdict != nova_balance_variants.FORCE and (not too_costly(lot, balance)):
                    return False
                else:
                    await db.refresh(lot, ['status'])
                    if lot.status in ['published', 'active']:
                        await pause(db, lot, set_marketplace_status, stats)
                    return True
def resumed(lot: Any, stats: Dict[str, Any]) -> None:
    stats.setdefault('balance_resumed_names', []).append(lot.game_name or f'#{lot.id}')
async def report(stats: Dict[str, Any], balance: Optional[float], currency: str, db: Any=None) -> None:
    from app.services import nova_balance_plati
    from app.services.telegram_notifier import TOPIC_IMPORTANT, TelegramNotifier
    if db is not None:
        await nova_balance_plati.run(db, balance, stats)
    if balance is None:
        logger.warning('[NovaWatchdog] Nova balance unknown this pass: no hidden lot is switched back on')
    paused = stats.pop('low_balance_names', [])
    back = stats.pop('balance_resumed_names', [])
    if paused and balance is not None:
            await TelegramNotifier.send_message(pause_summary(paused, balance, currency), topic=TOPIC_IMPORTANT, kind='low_balance_pause')
    if back:
        await TelegramNotifier.send_message(resume_summary(back, balance, currency), topic=TOPIC_IMPORTANT, kind='low_balance_resume')
    for key, shown in [('balance_variants_hidden', False), ('balance_variants_shown', True)]:
        by_lot = stats.pop(key, {})
        if by_lot and balance is not None:
                text = nova_balance_variants.variants_summary(by_lot, balance, currency, shown=shown)
                await TelegramNotifier.send_message(text, topic=TOPIC_IMPORTANT, kind=f'low_balance_{key}')