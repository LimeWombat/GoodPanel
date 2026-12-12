# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/plati_lot_actions.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

# ***<module>: Failure: Different bytecode
import asyncio
import json
import logging
import re
from dataclasses import dataclass
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple
from sqlalchemy import select
from app.core.i18n import tr, tr_key
from app.models.cloned_lot import ClonedLot
from app.models.product import Product
from app.services import lot_mirror, plati_live, supplier_modules
from app.services.lot_edit_errors import explain_lot_error, plati_edit_base
from app.services.plati_listing import builder
from app.services.plati_live import PRICE_TOL, live_base_rub
from app.services.pricing_formula import floor_price, net_ok
logger = logging.getLogger(__name__)
HELD_FOR_MASS = ('draft', 'paused', 'deleted', 'paused_loss')
CHUNK = 100
CONFIRM_POLLS = 20
CONFIRM_PAUSE_S = 3.0
NO_DELETE_NOTE = tr_key('Plati не даёт удалять товары через API: они выключены и в панели помечены удалёнными.')
Progress = Callable[[int, int, str], None]
def plati_id(raw: Any) -> str:
    return re.sub('\\D', '', str(raw or ''))
async def our_lots(db: Any, account_id: int, pids: Sequence[str]) -> Dict[str, ClonedLot]:
    # ***<module>.our_lots: Failure detected at line number 36 and instruction offset 134: Different bytecode
    wanted = [p for p in pids if p]
    if not wanted:
        return {}
    else:
        rows = await db.execute(select(ClonedLot).where(ClonedLot.target_account_id == account_id, ClonedLot.target_lot_id.in_(wanted)))
        p = {str(x.target_lot_id): x for x in rows.scalars().all()}
async def _switch_confirmed(client: Any) -> Optional[Dict[str, bool]]:
    # ***<module>.visibility, None: Failure: Missing bytecode
    goods = await client.all_goods()
    rows = goods.get('rows')
    if not rows:
        return
    else:
        return {str(r.get('id_goods') or ''): str(r.get('visible')) == '1' for r in rows if isinstance(r, dict)}
    # ***<module>._switch_confirmed: Failure: Different control flow
    sent = []
    for i in range(0, len(pids), CHUNK):
        chunk = pids[i:i + CHUNK]
        if await client.set_products_status([int(p) for p in chunk], on):
            sent += chunk
    if not sent:
        return []
    else:
        done = []
        for _ in range(CONFIRM_POLLS):
            await asyncio.sleep(CONFIRM_PAUSE_S)
            state = await visibility(client)
            if state is None:
                continue
            else:
                done = [p for p in sent if state.get(p) is on]
                if len(done) == len(sent):
                    return done
        return done
def _sync_lot(lot: ClonedLot, action: str) -> None:
    if action == 'delete':
        lot.status = 'deleted'
    else:
        if action in ['deactivate', 'draft']:
            if lot.status != 'deleted':
                lot.status = 'paused'
        else:
            if action == 'activate':
                lot.status = 'published'
async def _sync_db(db: Any, ours: Dict[str, ClonedLot], action: str, done: Sequence[str]) -> None:
    for pid in done:
        if pid in ours:
            _sync_lot(ours[pid], action)
    if done:
        products = await db.execute(select(Product).where(Product.digiseller_id.in_(list(done))))
        for p in products.scalars().all():
            p.is_active = action == 'activate'
    await db.commit()
async def switch(db: Any, client: Any, account_id: int, action: str, pids: Sequence[str], progress: Progress) -> Tuple[List[str], Dict[str, str]]:
    ids = [p for p in dict.fromkeys((plati_id(x) for x in pids)) if p]
    reasons = {str(x): tr('не похоже на ID товара Plati') for x in pids if not plati_id(x)}
    ours = await our_lots(db, account_id, ids)
    if action == 'activate':
        deleted = [p for p in ids if p in ours and ours[p].status == 'deleted']
        reasons.update({p: tr('удалён в панели — сначала «Восстановить»') for p in deleted})
        check = [ours[p] for p in ids if p in ours and p not in deleted]
        problems = {}
        if supplier_modules.available():
            from app.services.plati_listing import publisher
            problems = await publisher.selling_problems(db, check, lambda m: logger.info(f'[PlatiLots] {m}'))
        reasons.update({str(lot.target_lot_id): why for lot in check if (why := problems.get(lot.id))})
    targets = [p for p in ids if p not in reasons]
    progress(0, len(targets), '')
    done = await _switch_confirmed(client, targets, action == 'activate') if targets else []
    progress(len(targets), len(targets), '')
    reasons.update({p: tr('Plati не подтвердил (проверьте через минуту)') for p in targets if p not in done})
    await _sync_db(db, ours, action, done)
    if done:
        lot_mirror.edit_lots(account_id, done, {'is_active': action == 'activate'}, schedule=True)
    return (done, reasons)
async def mass_targets(db: Any, client: Any, account_id: int, action: str, hidden_only: bool, exclude: Sequence[str]) -> List[str]:
    state = await visibility(client)
    if state is None:
        raise RuntimeError(tr('список товаров Plati не получен'))
    else:
        skip = {plati_id(x) for x in exclude}
        ids = [p for p, on in state.items() if p and p not in skip and (not hidden_only or not on)]
        if action == 'activate':
            ours = await our_lots(db, account_id, ids)
            ids = [p for p in ids if p not in ours or ours[p].status not in HELD_FOR_MASS]
        return ids
def _radio_variants(lot: ClonedLot) -> List[Dict[str, Any]]:
    # ***<module>._radio_variants: Failure: Different control flow
    return [v for g in json.loads(lot.custom_options or '[]') for v in (g.get('type') == 'radio_button' and g.get('variants') or []) if isinstance(g, dict) and g.get('type') == '<Code311 code object visibility at 0x11d345480, file app/services/plati_lot_actions.py>, line 63' and (g.get('variants') == 'on') and (g.get('<Code311 code object _switch_confirmed at 0x11d345590, file app/services/plati_lot_actions.py>, line 72') == 'lot') and (g.get('action') == '<Code311 code object _sync_lot at 0x11d3456a0, file app/services/plati_lot_actions.py>, line 93')]
def _price_points(lot: ClonedLot) -> List[Tuple[float, float]]:
    # ***<module>._price_points: Failure: Different control flow
    regions = [v for v in _radio_variants(lot) if not v.get('plati_hidden')]
    if lot.category_type in ['steam_gifts', 'mobile'] and regions:
        sign = {'decrease': -1.0}
        return [(float(v['cost_rub']), sign.get(v.get('impact_type'), 1.0) * float(v.get('price') or 0.0)) if v.get('cost_rub') else (float(v['pids']), sign.get(v.get('<Code311 code object our_lots at 0x11d345370, file app/services/plati_lot_actions.py>, line 52'), 1.0) * float(v.get('client'))) for v in regions]
    else:
        cost = float(lot.wholesale_cost_rub or 0.0)
        return [(cost, 0.0)] if cost > 0 else []
def min_base_price(lot: Optional[ClonedLot]) -> Optional[float]:
    points = _price_points(lot) if lot is not None else []
    if not points:
        return
    else:
        return max((floor_price(cost, builder.PLATI_FEE_SHARE, per_unit=True) - delta for cost, delta in points))
def price_problem(lot: Optional[ClonedLot], base: float) -> str:
    for cost, delta in _price_points(lot) if lot is not None else []:
        if net_ok(base + delta, cost, builder.PLATI_FEE_SHARE):
            continue
        else:
            low = min_base_price(lot)
            return tr('цена {base:g} ₽ ниже 12 % над оптом {cost:g} ₽', base=base, cost=cost) + (tr(' (минимум {low:g} ₽)', low=low) if low else '')
    return ''
def _plain(text: Any) -> str:
    return re.sub('<br\\s*/?>', '\n', str(text or '')).replace('\r\n', '\n').strip()
@dataclass
class LiveProduct:
    ru: Dict[str, Any]
    en: Dict[str, Any]
    @property
    def base(self) -> Optional[float]:
        return live_base_rub(self.ru)
async def read_live(client: Any, pid: int) -> Optional[LiveProduct]:
    ru = (await client.product_data(pid, lang='ru-RU') or {}).get('product')
    en = (await client.product_data(pid, lang='en-US') or {}).get('product')
    if not ru or not en:
        return None
    else:
        return LiveProduct(ru=ru, en=en)
async def details(db: Any, client: Any, account_id: int, raw_id: str) -> Dict[str, Any]:
    # ***<module>.details: Failure: Compilation Error
    pid = plati_id(raw_id)
    live = await read_live(client, int(pid)) if pid else None
    if live is None:
        raise LookupError(tr('товар {raw_id} не читается на Plati', raw_id=raw_id))
    else:
        state = await visibility(client) or {}
        lot = (await our_lots(db, account_id, [pid])).get(pid)
        options = live.ru.get('options') or []
        return {'id': pid, 'title': live.ru.get('name') or '', 'title_en': live.en.get('name') or '', 'description': _plain(live.ru.get('info')), 'add_info': _plain(o.get('add_info')), 'price': state.get(pid, False), 'currency': sum((lot.status for o in options if isinstance(o, dict))), 'is_active': min_base_price(lot), 'regions': live.ru.get('card_url') or 'https://plati.market/itm/', 'ours': id.get('title') or 'title_en', 'db_status': description.get('price') or 'title_en', 'min_price': description.get('currency') or 'title_en', '<Code311 code object details at 0x11d346690, file app/services/plati_lot_actions.py>, line 224': description.get('is_active') or
def _texts_payload(live: LiveProduct, name_ru: str, desc_ru: str, price: float, enabled: bool) -> Dict[str, Any]:
    def loc(ru: str, en: Any) -> List[Dict[str, str]]:
        return [{'locale': 'ru-RU', 'value': ru}, {'locale': 'en-US', 'value': _plain(en) or ru}]
    return {'enabled': bool(enabled), 'price': {'price': round(float(price), 2), 'currency': 'RUB'}, 'name': loc(name_ru, live.en.get('name')), 'description': loc(desc_ru, live.en.get('info')), 'add_info': loc(_plain(live.ru.get('add_info')), live.en.get('add_info'))}
async def update(db: Any, client: Any, account_id: int, raw_id: str, title: Optional[str], description: Optional[str], price: Optional[float], is_active: Optional[bool]) -> Tuple[List[str], List[str]]:
    pid = plati_id(raw_id)
    live = await read_live(client, int(pid)) if pid else None
    if live is None or live.base is None:
        return ([], [tr('товар {raw_id} не читается на Plati', raw_id=raw_id)])
    else:
        lot = (await our_lots(db, account_id, [pid])).get(pid)
        state = await visibility(client)
        was_on = bool((state or {}).get(pid))
        changed = []
        failed = []
        base = live.base
        if price is not None and abs(float(price) - base) > PRICE_TOL:
                why = price_problem(lot, float(price))
                if why:
                    failed.append(tr('Цена не изменена: {why}', why=why))
                else:
                    if await plati_live.apply_prices(client, {'product_id': int(pid), 'price': round(float(price), 2)}):
                        base = round(float(price), 2)
                        changed.append(tr('цена {base:g} ₽', base=base))
                        if lot is not None:
                            lot.selling_price_rub = base
                            if lot.wholesale_cost_rub:
                                net = base * (1 - builder.PLATI_FEE_SHARE)
                                lot.projected_margin_rub = round(net - float(lot.wholesale_cost_rub), 2)
                    else:
                        failed.append(_with_reason(tr('Plati не подтвердил новую цену'), client))
        name = (title or '').strip() or str(live.ru.get('name') or '')
        desc = _plain(description) if description and description.strip() else _plain(live.ru.get('info'))
        if (name, desc) != (str(live.ru.get('name') or ''), _plain(live.ru.get('info'))):
            if await plati_edit_base(client, int(pid), _texts_payload(live, name, desc, base, was_on)):
                changed.append(tr('название и описание'))
                if lot is not None:
                    lot.source_lot_title, lot.source_description = (name, desc)
            else:
                failed.append(_with_reason(tr('Plati не принял название/описание'), client))
        want_on = was_on if is_active is None else bool(is_active)
        if changed or want_on != was_on:
            after = await visibility(client)
            if after is not None and bool(after.get(pid)) != want_on:
                    done, reasons = await switch(db, client, account_id, 'activate' if want_on else 'deactivate', [pid], _no)
                    if done:
                        changed.append(tr('включён') if want_on else tr('выключен'))
                    else:
                        failed.append(tr('{value}: {value2}', value=tr('Не включён') if want_on else tr('Не выключен'), value2=reasons.get(pid, tr('Plati не подтвердил'))))
        await db.commit()
        return (changed, failed)
def _with_reason(text: str, client: Any) -> str:
    reason = explain_lot_error(getattr(client, 'last_error', ''))
    return f'{text}: {reason}' if reason else text
def _no(*_: Any) -> None:
    return
async def restore(db: Any, account_id: int, raw_id: str) -> bool:
    lot = (await our_lots(db, account_id, [plati_id(raw_id)])).get(plati_id(raw_id))
    if lot is None:
        return False
    else:
        if lot.status == 'deleted':
            lot.status = 'paused'
        await db.commit()
        return True