# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/plati_live.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import asyncio
import json
import logging
import time
from dataclasses import dataclass
from typing import Any, Dict, List, Optional
from app.core.i18n import tr
from app.models.cloned_lot import ClonedLot
logger = logging.getLogger(__name__)
PRICE_TOL = 0.5
TASK_WAIT_SECONDS = 60
POLL_PAUSES = (3, 4, 6, 9, 13, 18, 25)
EDIT_RESERVE = 300
def hold_prices(item: Optional[Dict[str, Any]], loss: Any, report: Dict[str, Any], tag: str) -> Optional[Dict[str, Any]]:
    if item is None or loss or (not edit_low_budget()):
        return item
    else:
        report['unverified'].append(tr('{tag}: цена не отправлена', tag=tag) + ' (' + tr('дневной лимит правок Plati бережём') + ')')
def edit_low_budget() -> bool:
    from app.connectors.digiseller_rate import _limiter
    return _limiter.remaining('POST', '/product/edit/prices') <= EDIT_RESERVE
@dataclass
class LiveVariant:
    delta: float
    visible: bool
def live_base_rub(product: Dict[str, Any]) -> Optional[float]:
    initial = ((product.get('prices') or {}).get('initial') or {}).get('RUB')
    if initial is not None:
        return float(initial)
    else:
        if str(product.get('currency') or '').upper() in ['RUB', 'RUR'] and product.get('price') is not None:
            return float(product['price'])
        else:
            return None
def live_variants(product: Dict[str, Any], rates: Optional[Dict[int, float]]=None) -> Dict[int, LiveVariant]:
    out = {}
    for opt in product.get('options') or []:
        if not isinstance(opt, dict) or opt.get('type') not in ('radio', 'checkbox'):
            continue
        else:
            for v in opt.get('variants') or []:
                if v.get('value') is None:
                    continue
                else:
                    vid = int(v['value'])
                    delta = (rates or {}).get(vid, float(v.get('modify_value') or 0.0))
                    out[vid] = LiveVariant(delta=delta, visible=str(v.get('visible', 1)) == '1')
    for vid, delta in (rates or {}).items():
        out.setdefault(vid, LiveVariant(delta=delta, visible=False))
    return out
def safe_to_show(plan: Any, fee: float) -> List[int]:
    from app.services.pricing_formula import net_ok
    return [p.variant_id for p in plan.points if p.variant_id in plan.show and net_ok(p.current, p.cost, fee)]
async def seller_rates(client: Any, lot: ClonedLot) -> Dict[int, float]:
    out = {}
    for g in json.loads(lot.custom_options or '[]'):
        if not (isinstance(g, dict) and g.get('type') in ('radio_button', 'check_box') and g.get('plati_option_id')):
            continue
        else:
            info = await client.option_info(int(g['plati_option_id'])) or {}
            for v in info.get('variants') or []:
                if v.get('variant_id') is None or v.get('rate') is None:
                    continue
                else:
                    sign = (-1) if str(v.get('type') or '').lower() == 'priceminus' else 1
                    out[int(v['variant_id'])] = sign * float(v['rate'])
    return out
async def apply_prices(client: Any, item: Dict[str, Any], lot: Optional[ClonedLot]=None) -> bool:
    from app.services import plati_card_cache
    plati_card_cache.forget(int(item['product_id']))
    task = await client.start_price_update([item])
    if not task:
        return False
    else:
        deadline = time.monotonic() + TASK_WAIT_SECONDS
        for pause in POLL_PAUSES:
            if time.monotonic() >= deadline:
                break
            else:
                await asyncio.sleep(min(pause, max(deadline - time.monotonic(), 0)))
                status = await client.price_task_status(task) or {}
                if int(status.get('ErrorCount') or 0):
                    logger.warning(f"[PlatiLive] price task {task}: {status.get('ErrorsDescriptions')}")
                    client.last_error = str(status.get('ErrorsDescriptions') or '')
                    return False
                else:
                    if int(status.get('Status') or 0) == 3:
                        break
        product = (await client.product_data(int(item['product_id'])) or {}).get('product') or {}
        base = live_base_rub(product)
        if base is None or abs(base - float(item['price'])) > PRICE_TOL:
            return False
        else:
            live = live_variants(product, await seller_rates(client, lot) if item.get('variants') and lot else None)
            for v in item.get('variants') or []:
                want = v['rate'] * ((-1) if v['type'] == 'PriceMinus' else 1)
                got = live.get(int(v['variant_id']))
                if got is None or abs(got.delta - want) > PRICE_TOL:
                    return False
            return True
async def set_variant_visible(client: Any, radio: Dict[str, Any], variant_id: int, visible: bool) -> bool:
    option_id = radio.get('plati_option_id')
    if not option_id:
        return False
    else:
        info = await client.option_info(int(option_id)) or {}
        current = next((v for v in info.get('variants') or [] if int(v.get('variant_id') or 0) == variant_id), None)
        if current is None:
            return False
        else:
            payload = {'name': current.get('name'), 'type': current.get('type'), 'rate': current.get('rate'), 'default': bool(current.get('is_default')), 'visible': visible, 'order': current.get('order')}
            return bool(await client.update_variant(int(option_id), variant_id, payload))