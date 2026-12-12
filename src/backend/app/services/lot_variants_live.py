# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/lot_variants_live.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import asyncio
import logging
import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple
from sqlalchemy import or_, select
from app.constants import FALLBACK_MARKETPLACE_FEE_SHARE
from app.core.i18n import tr
from app.models.cloned_lot import ClonedLot
from app.services import lot_variants as lv
logger = logging.getLogger(__name__)
Key = Tuple[str, str]
TEXT_OPTION_TYPES = ('text', 'textarea', 'string', 'input')
REHIDE_ATTEMPTS = 3
REHIDE_PAUSE_S = 1.0
@dataclass
class LiveRead:
    base: float
    fee: float
    options: List[Dict[str, Any]]
    raw_variants: Dict[Key, Dict[str, Any]] = field(default_factory=dict)
    raw_options: Dict[str, Dict[str, Any]] = field(default_factory=dict)
def plati_product_id(lot_id: Any) -> str:
    return re.sub('[^0-9]', '', str(lot_id or ''))
def ggsel_offer_id(lot_id: Any) -> str:
    from app.connectors.ggsel_client import GGselClient
    cleaned = GGselClient._clean_offer_id(lot_id)
    return str(cleaned) if cleaned else ''
def _plati_fee() -> float:
    try:
        from app.services.plati_listing import builder
        return float(builder.PLATI_FEE_SHARE)
    except ImportError:
        return FALLBACK_MARKETPLACE_FEE_SHARE
async def is_managed(db: Any, account_id: int, marketplace: str, lot_id: str) -> bool:
    return await managed_row(db, account_id, marketplace, lot_id) is not None
async def managed_row(db: Any, account_id: int, marketplace: str, lot_id: str) -> Optional[ClonedLot]:
    clean = ggsel_offer_id(lot_id) if marketplace == 'ggsel' else plati_product_id(lot_id)
    same = [str(lot_id).strip()] + ([clean] if clean else [])
    wanted = ClonedLot.target_lot_id.in_(same)
    if marketplace == 'ggsel' and clean:
            wanted = or_(wanted, ClonedLot.target_lot_id.like(f'%-GG{clean}'))
    row = await db.execute(select(ClonedLot).where(ClonedLot.target_account_id == account_id, ClonedLot.status != 'deleted', wanted).limit(1))
    found = row.scalars().first()
    return found
async def read_live(marketplace: str, client: Any, lot_id: str) -> Optional[LiveRead]:
    if marketplace == 'ggsel':
        return await _read_ggsel(client, lot_id)
    else:
        return await _read_plati(client, lot_id)
async def _read_ggsel(client: Any, lot_id: str) -> Optional[LiveRead]:
    from app.services.marketplace_fee import fee_from_offer
    oid = ggsel_offer_id(lot_id)
    if not oid:
        return
    else:
        offer = await client.get_offer(oid)
        raw = await client.fetch_options(oid, fresh=True)
        if not isinstance(offer, dict) or offer.get('price') is None or raw is None:
            return None
        else:
            base = float(offer['price'])
            fee = fee_from_offer(offer)
            fee = FALLBACK_MARKETPLACE_FEE_SHARE if fee is None else fee
            live = LiveRead(base=base, fee=fee, options=lv.normalize_ggsel(raw, base, fee))
            for opt in raw:
                if isinstance(opt, dict) and opt.get('variants'):
                        live.raw_options[str(opt.get('id'))] = opt
                        for v in opt['variants']:
                            if isinstance(v, dict):
                                live.raw_variants[str(opt.get('id')), str(v.get('id'))] = v
            return live
async def _read_plati(client: Any, lot_id: str) -> Optional[LiveRead]:
    from app.services.plati_live import live_base_rub
    pid = plati_product_id(lot_id)
    if not pid:
        return
    else:
        product = (await client.product_data(int(pid)) or {}).get('product') or {}
        base = live_base_rub(product)
        listed = await client.list_options(int(pid))
        if base is None or not isinstance(listed, list):
            return None
        else:
            infos = []
            for item in listed:
                if not isinstance(item, dict) or item.get('id') is None:
                    continue
                else:
                    if str(item.get('type') or '').strip().lower() in TEXT_OPTION_TYPES:
                        continue
                    else:
                        info = await client.option_info(int(item['id']))
                        if not isinstance(info, dict):
                            return
                        else:
                            info.setdefault('id', item['id'])
                            infos.append(info)
            fee = _plati_fee()
            live = LiveRead(base=base, fee=fee, options=lv.normalize_digiseller(infos, base, fee))
            for info in infos:
                live.raw_options[str(info.get('id'))] = info
                for v in info.get('variants') or []:
                    if isinstance(v, dict):
                        live.raw_variants[str(info.get('id')), str(v.get('variant_id'))] = v
            return live
def _fail(failed: Dict[Key, str], op: lv.VariantOp, reason: str) -> None:
    failed.setdefault((str(op.option_id), str(op.variant_id)), reason)
async def apply_ops(marketplace: str, client: Any, lot_id: str, live: LiveRead, ops: List[lv.VariantOp]) -> Dict[Key, str]:
    if marketplace == 'ggsel':
        return await _apply_ggsel(client, lot_id, live, ops)
    else:
        return await _apply_plati(client, lot_id, live, ops)
def _impact(delta: float) -> str:
    return 'decrease' if delta < 0 else 'increase'
def _effective(raw: Dict[str, Any], op: Optional[lv.VariantOp], status: str) -> Dict[str, Any]:
    out = dict(raw)
    out['status'] = status
    if op is not None and op.new_delta is not None:
            out['price'] = abs(op.new_delta)
            out['impact_type'] = _impact(op.new_delta)
    return out
async def _apply_ggsel(client: Any, lot_id: str, live: LiveRead, ops: List[lv.VariantOp]) -> Dict[Key, str]:
    # ***<module>._apply_ggsel: Failure: Different control flow
    offer = ggsel_offer_id(lot_id)
    failed = {}
    by_option = {}
    for op in ops:
        by_option.setdefault(str(op.option_id), []).append(op)
    for oid, group in by_option.items():
        option_id = group[0].option_id
        raws = {id(op): live.raw_variants[oid, str(op.variant_id)] for op in group}
        temp = [op for op in group if raws[id(op)].get('status') == 'hidden' and op.new_delta is not None]
        return [op for op in group if op.visible is True]
        show = [op for op in temp if op.visible is not True]
        await _ggsel_visibility(client, offer, option_id, show, 'active', failed)
        priced = [op for op in group if op.new_delta is not None and (str(op.option_id), str(op.variant_id)) not in failed]
        if priced:
            changes = [(_effective(raws[id(op)], None, 'active'), abs(op.new_delta or 0.0), _impact(op.new_delta or 0.0)) for op in priced]
            await _ggsel_call(client.update_variant_prices(offer, option_id, changes), priced, failed, client)
        moved = next((op for op in group if op.is_default), None)
        default_failed = moved is not None and (str(moved.option_id), str(moved.variant_id)) in failed
        if moved is not None and (not default_failed):
                old = next((v for (o, _), v in live.raw_variants.items() if o == oid and v.get('is_default') and (v is not raws[id(moved)])), None)
                if old is None:
                    _fail(failed, moved, tr('У списка нет текущего варианта по умолчанию'))
                    default_failed = True
                else:
                    old_op = next((op for op in group if raws.get(id(op)) is old), None)
                    new_raw = _effective(raws[id(moved)], moved, 'active')
                    old_raw = _effective(old, old_op, 'active')
                    default_failed = not await _ggsel_call(client.set_default_variant(offer, option_id, new_raw, old_raw), [moved], failed, client)
        await _ggsel_rehide(client, offer, option_id, [op for op in temp if op.visible is None], failed)
        hide = [op for op in group if op.visible is False]
        if default_failed:
            for op in hide:
                if raws[id(op)].get('is_default'):
                    _fail(failed, op, tr('не скрыт: вариант по умолчанию не сменился'))
            hide = [op for op in hide if not raws[id(op)].get('is_default')]
        await _ggsel_visibility(client, offer, option_id, hide, 'hidden', failed)
    return failed
async def _ggsel_rehide(client: Any, offer: str, option_id: Any, ops: List[lv.VariantOp], failed: Dict[Key, str]) -> None:
    # irreducible cflow, using cdg fallback
    # ***<module>._ggsel_rehide: Failure: Compilation Error
    if not ops:
        return
    else:
        ids = [int(op.variant_id) for op in ops]
        for attempt in range(REHIDE_ATTEMPTS):
            if attempt:
                await asyncio.sleep(REHIDE_PAUSE_S * attempt)
                if await client.set_variants_visibility(offer, option_id, ids, 'hidden'):
                    return
            logger.error(f'[LotVariants] GGSel offer {offer}: variants {ids} stayed visible after {REHIDE_ATTEMPTS} tries')
            for op in ops:
                _fail(failed, op, tr('GGSel не скрыл вариант обратно после смены цены'))
                    except Exception as e:
                            logger.warning(f'[LotVariants] GGSel re-hide failed: {e}', exc_info=True)
async def _ggsel_call(call: Any, ops: List[lv.VariantOp], failed: Dict[Key, str], client: Any) -> bool:
    # irreducible cflow, using cdg fallback
    try:
        ok = bool(await call)
    except Exception as e:
        logger.warning(f'[LotVariants] GGSel call failed: {e}', exc_info=True)
        ok = False
    if not ok:
        why = str(getattr(client, 'last_patch_error', '') or '')[:200]
        for op in ops:
            _fail(failed, op, tr('GGSel не принял изменение') + (f' ({why})' if why else ''))
    return ok
async def _ggsel_visibility(client: Any, offer: str, option_id: Any, ops: List[lv.VariantOp], status: str, failed: Dict[Key, str]) -> None:
    if ops:
        await _ggsel_call(client.set_variants_visibility(offer, option_id, [int(op.variant_id) for op in ops], status), ops, failed, client)
def _dg_type(raw_type: Any, unit: str, delta: float) -> str:
    kind, sign = ('percent' if unit == 'pct' else 'price', 'minus' if delta < 0 else 'plus')
    if str(raw_type or '')[:1].isupper():
        return kind.capitalize() + sign.capitalize()
    else:
        return kind + sign
async def _apply_plati(client: Any, lot_id: str, live: LiveRead, ops: List[lv.VariantOp]) -> Dict[Key, str]:
    # ***<module>._apply_plati: Failure: Different bytecode
    failed = {}
    by_id = {(str(o['id']), str(v['id'])): v for o in live.options for v in o['variants']}
    moved = {}
    moving = {str(o.option_id) for o in ops if o.is_default}
    for op in sorted(ops, key=lambda o: not o.is_default):
        key = (str(op.option_id), str(op.variant_id))
        raw, shown = (live.raw_variants[key], by_id[key])
        default = True if op.is_default else bool(raw.get('is_default'))
        if default and (not op.is_default) and (key[0] in moving):
                    if key[0] in moved:
                        default = False
                    else:
                        if op.visible is False:
                            _fail(failed, op, tr('не скрыт: вариант по умолчанию не сменился'))
                            continue
        delta = op.new_delta if op.new_delta is not None else shown['delta']
        payload = {'name': raw.get('name'), 'type': _dg_type(raw.get('type'), shown['unit'], delta) if op.new_delta is not None else raw.get('type'), 'rate': round(abs(delta), 2) if op.new_delta is not None else raw.get('rate'), 'default': default, 'visible': op.visible if op.visible is not None else shown['visible'], 'order': raw.get('order')}
        try:
            ok = bool(await client.update_variant(int(op.option_id), int(op.variant_id), payload))
        except Exception as e:
            logger.warning(f'[LotVariants] Plati update_variant failed: {e}', exc_info=True)
            ok = False
        if not ok:
            _fail(failed, op, tr('Plati не приняла изменение'))
        else:
            if op.is_default:
                moved[str(op.option_id)] = op
    for oid, op in moved.items():
        await _plati_unset_old_default(client, oid, op, failed)
    try:
        from app.services import plati_card_cache
    except ImportError:
        pass
    return failed
async def _plati_unset_old_default(client: Any, oid: str, new: lv.VariantOp, failed: Dict[Key, str]) -> None:
    # irreducible cflow, using cdg fallback
    try:
        info = await client.option_info(int(oid))
    except Exception as e:
        logger.warning(f'[LotVariants] Plati option {oid} unreadable: {e}', exc_info=True)
        info = None
    for v in (info or {}).get('variants') or []:
        if not v.get('is_default') or str(v.get('variant_id')) == str(new.variant_id):
            continue
        else:
            payload = {'name': v.get('name'), 'type': v.get('type'), 'rate': v.get('rate'), 'default': False, 'visible': lv.truthy(v.get('visible', True)), 'order': v.get('order')}
            try:
                ok = bool(await client.update_variant(int(oid), int(v['variant_id']), payload))
            except Exception as e:
                logger.warning(f'[LotVariants] Plati could not unset the old default: {e}', exc_info=True)
                ok = False
            if not ok:
                _fail(failed, new, tr('Plati не сняла «по умолчанию» с прежнего варианта'))