# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/nova_balance_plati.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

global last_balance
import json
import logging
import time
from typing import Any, Dict, List, Optional, Tuple
from app.services import business_rules
from app.services.nova_balance_variants import MARK
logger = logging.getLogger(__name__)
RETRY_S = 1800
last_balance: Optional[float] = None
_retry_at: Dict[int, float] = {}
def _cost(v: Dict[str, Any]) -> Optional[float]:
    try:
        usd = float(v.get('wholesale_usd') or 0)
    except (TypeError, ValueError):
        return None
    return usd if usd > 0 else None
def _groups(lot: Any) -> List[Any]:
    # ***<module>._groups: Failure detected at line number 28 and instruction offset 36: Different bytecode
    try:
        groups = json.loads(getattr(lot, 'custom_options', None) or '[]')
    except (TypeError, ValueError):
        return []
    if isinstance(groups, list):
        return []
    else:
        return groups
def _radio(groups: List[Any]) -> Optional[Dict[str, Any]]:
    # ***<module>._radio: Failure: Compilation Error
    for g in groups:
        if isinstance(g, dict) and g.get('type') == 'radio_button' and any((isinstance(v, dict) and _cost(v) for v in g.get('variants') or [])) and (not <Code311 code object _variants at 0x11e50a9c0, file app/services/nova_balance_plati.py>, line 54.variants(g)):
                    return g
def _variants(lot: Any) -> List[Dict[str, Any]]:
    radio = _radio(_groups(lot)) or {}
    return [v for v in radio.get('variants') or [] if isinstance(v, dict)]
def _for_sale(variants: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    return [v for v in variants if not v.get(MARK) and (not v.get('plati_hidden'))]
def _dear(v: Dict[str, Any], balance: float) -> bool:
    cost = _cost(v)
    return cost is not None and cost > balance
def may_show(v: Dict[str, Any]) -> bool:
    if not business_rules.nova_balance_hide():
        return True
    else:
        if last_balance is None:
            return _cost(v) is None
        else:
            return not v.get(MARK) and (not _dear(v, last_balance))
def may_revive(lot: Any) -> bool:
    if not business_rules.nova_balance_hide() or not getattr(lot, 'nova_item_id', None):
        return True
    else:
        balance = last_balance
        if balance is None:
            return False
        else:
            return not any((_dear(v, balance) for v in _for_sale(_variants(lot))))
async def client_for(db: Any, lot: Any) -> Any:
    from app.models.marketplace_account import MarketplaceAccount
    from app.services.order_sync_watcher import OrderSyncWatcher
    acc = await db.get(MarketplaceAccount, lot.target_account_id)
    if acc is None or acc.marketplace not in ('digiseller', 'plati') or (not acc.credentials_encrypted):
        return None
    else:
        return OrderSyncWatcher._plati_client(acc)
async def _lots(db: Any) -> List[Any]:
    from sqlalchemy import select
    from app.models.cloned_lot import ClonedLot
    from app.models.marketplace_account import MarketplaceAccount
    plati_ids = select(MarketplaceAccount.id).where(MarketplaceAccount.marketplace.in_(('digiseller', 'plati')))
    res = await db.execute(select(ClonedLot).where(ClonedLot.nova_item_id.isnot(None), ClonedLot.status.in_(('published', 'active', 'paused_out_of_stock')), ClonedLot.target_account_id.in_(plati_ids), ClonedLot.custom_options.like('%plati_meta%')))
    return list(res.scalars().all())
async def run(db: Any, balance: Optional[float], stats: Dict[str, Any]) -> None:
    global last_balance
    if balance is None:
        return
    else:
        last_balance = balance
        hide = business_rules.nova_balance_hide()
        try:
            lots = await _lots(db)
        except Exception as e:
            logger.warning(f'[NovaBalance] Plati products not read: {e}', exc_info=True)
            return
        for lot in lots:
            try:
                await _one(db, lot, balance if hide else float('inf'), stats)
            except Exception as e:
                logger.warning(f'[NovaBalance] Plati lot #{lot.id}: {e}', exc_info=True)
                pass
            else:
                pass
async def _one(db: Any, lot: Any, balance: float, stats: Dict[str, Any]) -> None:
    # irreducible cflow, using cdg fallback
    variants = _variants(lot)
    back = [_vid(v) for v in variants if v.get(MARK) and (not _dear(v, balance))]
    selling = _for_sale(variants)
    dear = [v for v in selling if _dear(v, balance)]
    name = lot.game_name or f'#{lot.id}'
    if back:
        await db.refresh(lot, ['custom_options'])
        _save(lot, [], back)
        await db.commit()
        stats.setdefault('balance_variants_shown', {}).setdefault(name, []).extend(_titles(variants, back))
    if not dear:
        _retry_at.pop(lot.id, None)
        return
    on_sale = lot.status in ('published', 'active')
    if len(dear) == len(selling) or any((v.get('is_default') for v in dear)):
        if on_sale:
            await _switch_off(db, lot, stats)
        return None
    if _retry_at.get(lot.id, 0.0) > time.monotonic():
        return
    client = await client_for(db, lot)
    if client is None:
        return
    try:
        hidden, ok = await _hide(client, lot, dear)
    except Exception as e:
        logger.warning(f'[NovaBalance] Plati lot #{lot.id}: {e}, whole product off this pass', exc_info=True)
        hidden, ok = ([], False)
    if hidden:
        await db.refresh(lot, ['custom_options'])
        _save(lot, hidden, [])
        await db.commit()
        stats.setdefault('balance_variants_hidden', {}).setdefault(name, []).extend(_titles(variants, hidden))
    if not ok and on_sale:
            logger.warning(f'[NovaBalance] Plati lot #{lot.id}: hiding not confirmed, whole product off this pass')
            await _switch_off(db, lot, stats, client)
    if not hidden and ok or (not ok and lot.status not in ('published', 'active')):
                _retry_at[lot.id] = time.monotonic() + RETRY_S
async def _hide(client: Any, lot: Any, dear: List[Dict[str, Any]]) -> Tuple[List[int], bool]:
    # ***<module>._hide: Failure: Compilation Error
    from app.services import plati_card_cache
    from app.services.lot_variants import truthy
    radio = _radio(_groups(lot)) or {}
    option = radio.get('plati_option_id')
    return ([], False) if not option else await client.option_info(int(option))
        return ([], False) if not info else {int(v.get('variant_id') or 0): v for v in info.get('variants') or [] if isinstance(v, dict)}
            plati_card_cache.forget(int(lot.target_lot_id))
            sent = []
            for v in dear:
                cur = live.get(int(v.get('plati_variant_id') or 0))
                if cur is None or not truthy(cur.get('visible', True)):
                    continue
                else:
                    payload = {'name': cur.get('name'), 'type': cur.get('type'), 'rate': cur.get('rate'), 'default': bool(cur.get('is_default')), 'visible': False, 'order': cur.get('order')}
                    await client.update_variant(int(option), int(cur['variant_id']), payload)
                    sent.append(v)
            return ([], True) if not sent else await client.option_info(int(option)) or {}
                seen = {int(x.get('variant_id') or 0): truthy(x.get('visible', True)) for x in again.get('variants') or []}
                done = [_vid(v) for v in sent if seen.get(_vid(v)) is False]
                return (done, len(done) == len(sent))
async def _switch_off(db: Any, lot: Any, stats: Dict[str, Any], client: Any=None) -> None:
    from app.services import nova_low_balance
    plati = client or await client_for(db, lot)
    async def status(_db: Any, _lot: Any, active: bool) -> bool:
        return bool(plati) and bool(await plati.set_products_status([int(lot.target_lot_id)], active))
    await nova_low_balance.pause(db, lot, status, stats)
def _vid(v: Dict[str, Any]) -> int:
    try:
        return int(v.get('plati_variant_id') or 0)
    except (TypeError, ValueError):
        return 0
def _titles(variants: List[Dict[str, Any]], ids: List[int]) -> List[str]:
    return [str(v.get('title_ru')) for v in variants if _vid(v) in ids]
def _save(lot: Any, hidden: List[int], shown: List[int]) -> None:
    groups = _groups(lot)
    radio = _radio(groups) or {}
    for v in radio.get('variants') or []:
        if isinstance(v, dict):
            if _vid(v) and _vid(v) in hidden:
                v[MARK] = True
            else:
                if _vid(v) and _vid(v) in shown:
                        v.pop(MARK, None)
    lot.custom_options = json.dumps(groups, ensure_ascii=False)