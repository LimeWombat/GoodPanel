# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/nova_balance_variants.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import html
import json
import logging
from typing import Any, Dict, List, Optional, Set, Tuple
from app.core.i18n import tr
from app.services.ggsel_variant_heir import pick_heir
logger = logging.getLogger(__name__)
MARK = 'hidden_by_balance'
SYNC_MARK = 'hidden_by_sync'
KEEP, RULE, FORCE = ('keep', 'rule', 'force')
def _norm(text: Any) -> str:
    cleaned = str(text or '').replace('&gt;', '>').replace('&amp;', '&').replace('&', '+')
    return ' '.join(cleaned.split()).lower()
def _cost(v: Dict[str, Any]) -> Optional[float]:
    usd = v.get('wholesale_usd')
    return float(usd) if isinstance(usd, (int, float)) and usd > 0 else None
def _options(lot: Any) -> List[Dict[str, Any]]:
    try:
        opts = json.loads(getattr(lot, 'custom_options', None) or '[]')
    except (TypeError, ValueError):
        return []
    if isinstance(opts, list):
        return [o for o in opts if isinstance(o, dict)]
    else:
        return []
def _variants(opts: List[Dict[str, Any]]) -> List[Tuple[Dict[str, Any], Dict[str, Any]]]:
    return [(o, v) for o in opts for v in o.get('variants') or [] if isinstance(v, dict)]
def for_sale_costs(lot: Any) -> List[float]:
    # ***<module>.for_sale_costs: Failure: Different control flow
    return [c for _, v in _variants(_options(lot)) if v.get(SYNC_MARK) or v.get(MARK) or (c := _cost(v)) is not None]
async def ggsel_client_for(db: Any, lot: Any) -> Any:
    from app.models.marketplace_account import MarketplaceAccount
    from app.services import quick_actions
    if not lot.target_account_id or not lot.target_lot_id:
        return None
    else:
        acc = await db.get(MarketplaceAccount, lot.target_account_id)
        if acc is None or acc.marketplace != 'ggsel' or (not acc.credentials_encrypted):
            return None
        else:
            return (await quick_actions.load_ggsel(db, acc.id))[1]
async def vet_prices(db: Any, lot: Any, client: Any) -> bool:
    from app.services import quick_actions
    from app.services.lot_visibility import offer_id_of
    try:
        verdicts = await quick_actions.vet_offers(db, client, lot.target_account_id, [offer_id_of(lot.target_lot_id)], apply_prices=True)
    except Exception as e:
        logger.warning(f'[NovaBalance] Price vet of lot #{lot.id} failed: {e}')
        return False
    return bool(verdicts) and bool(verdicts[0].ok)
def _find(options: List[Dict[str, Any]], title: Any) -> Optional[Dict[str, Any]]:
    return next((o for o in options if isinstance(o, dict) and _norm(o.get('title_ru')) == _norm(title)), None)
def _live_variant(gg_opt: Optional[Dict[str, Any]], title: Any) -> Optional[Dict[str, Any]]:
    variants = (gg_opt or {}).get('variants') or []
    return next((v for v in variants if isinstance(v, dict) and _norm(v.get('title_ru')) == _norm(title)), None)
async def handled(db: Any, lot: Any, balance: float, stats: Dict[str, Any]) -> str:
    # irreducible cflow, using cdg fallback
    # ***<module>.handled: Failure: Compilation Error
    opts = _options(lot)
    pairs = _variants(opts)
    costs = for_sale_costs(lot)
    if not costs or min(costs) > balance:
        return RULE
    else:
        dear = [(o, v) for o, v in pairs if not v.get(SYNC_MARK) and (not v.get(MARK)) > balance]
        back = [(o, v) for o, v in pairs if v.get(MARK) and (_cost(v) or 0) <= balance]
        if not dear and (not back):
            return KEEP
        else:
            client = await ggsel_client_for(db, lot)
            if client is None:
                return RULE if dear else KEEP
            else:
                touched = []
        return await _apply(db, lot, client, dear, back, stats, touched)
            except Exception as e:
                    logger.warning(f'[NovaBalance] Lot #{lot.id}: GGSel error {e}, whole lot rule this pass')
                    return FORCE if dear or touched else KEEP
async def _apply(db: Any, lot: Any, client: Any, dear: Any, back: Any, stats: Dict[str, Any], touched: List[bool]) -> str:
    # ***<module>._apply: Failure: Different control flow
    from app.services.lot_visibility import offer_id_of
    offer = offer_id_of(lot.target_lot_id)
    live = await client.fetch_options(offer)
    if live is None:
        logger.warning(f'[NovaBalance] Lot #{lot.id}: GGSel options not read, whole lot rule this pass')
        if dear:
            return RULE
        else:
            return KEEP
    else:
        hides = {}
        shows = {}
        labels = {}
        stale = []
        for o, v in dear:
            gg_opt = _find(live, o.get('title_ru'))
            gv = _live_variant(gg_opt, v.get('title_ru'))
            if not gg_opt or not gv or gv.get('status', 'active') != 'active':
                continue
            else:
                hides.setdefault(gg_opt.get('id'), []).append(gv)
                labels[gv['id']] = str(v.get('title_ru'))
        for o, v in back:
            gg_opt = _find(live, o.get('title_ru'))
            gv = _live_variant(gg_opt, v.get('title_ru'))
            if gg_opt and gv and (gv.get('status') == 'hidden'):
                shows.setdefault(gg_opt.get('id'), []).append(gv)
                labels[gv['id']] = str(v.get('title_ru'))
            else:
                stale.append(str(v.get('title_ru')))
        handovers = []
        for opt_id, gone in hides.items():
            gg_opt = next((o for o in live if o.get('id') == opt_id))
            gone_ids = {g['id'] for g in gone}
            left = [v for v in gg_opt.get('variants') or [] if isinstance(v, dict) and v.get('status', 'active') == 'active' and (v.get('id') not in gone_ids)]
            if not left:
                return RULE
            else:
                old = next((g for g in gone if g.get('is_default')), None)
                if old:
                    heir = pick_heir(left, on_sale=True)
                    if not heir:
                        return RULE
                    else:
                        handovers.append((opt_id, heir, old))
        for opt_id, heir, old in handovers:
            await client.set_default_variant(offer, opt_id, heir, old)
        if handovers:
            fresh = await client.get_options(offer, fresh=True)
            for opt_id, heir, _ in handovers:
                seen = _live_variant(_find(fresh, next((o for o in live if o.get('id') == opt_id)).get('title_ru')), heir.get('title_ru'))
                if not seen or not seen.get('is_default'):
                    logger.warning(f'[NovaBalance] Lot #{lot.id}: default not handed over, whole lot rule')
                    return RULE
        heirs = {_norm(h.get('title_ru')) for _, h, _ in handovers}
        for opt_id, gone in hides.items():
            await client.set_variants_visibility(offer, opt_id, [g['id'] for g in gone], 'hidden')
        for opt_id, back_vs in shows.items():
            touched.append(True)
            await client.set_variants_visibility(offer, opt_id, [g['id'] for g in back_vs], 'active')
        status = _statuses(await client.get_options(offer, fresh=True))
        hidden = [labels[g['id']] for gone in hides.values() for g in gone if status.get(g['id']) == 'hidden']
        missed = [g for gone in hides.values() for g in gone if status.get(g['id']) != 'hidden']
        shown_vs = [g for vs in shows.values() for g in vs if status.get(g['id']) == 'active']
        shown = [labels[g['id']] for g in shown_vs]
        if hidden or heirs:
            await db.refresh(lot, ['custom_options'])
            _save(lot, hidden, [], heirs)
            await db.commit()
        if shown_vs and lot.status in ('published', 'active') and (not await vet_prices(db, lot, client)):
                    for opt_id, back_vs in shows.items():
                        await client.set_variants_visibility(offer, opt_id, [g['id'] for g in back_vs], 'hidden')
                    again = _statuses(await client.get_options(offer, fresh=True))
                    missed += [g for g in shown_vs if again.get(g['id']) != 'hidden']
                    shown = []
        if shown or stale:
            await db.refresh(lot, ['custom_options'])
            _save(lot, [], shown + stale, set())
            await db.commit()
        name = lot.game_name or f'#{lot.id}'
        if hidden:
            stats.setdefault('balance_variants_hidden', {}).setdefault(name, []).extend(hidden)
        if shown:
            stats.setdefault('balance_variants_shown', {}).setdefault(name, []).extend(shown)
        if missed:
            logger.warning(f'[NovaBalance] Lot #{lot.id}: GGSel did not confirm {len(missed)} choice(s), whole lot rule')
            return FORCE
        else:
            return KEEP
def _statuses(options: List[Dict[str, Any]]) -> Dict[Any, Any]:
    return {v.get('id'): v.get('status') for o in options for v in o.get('variants') or [] if isinstance(v, dict)}
def _save(lot: Any, hidden: List[str], shown: List[str], heirs: Set[str]) -> None:
    # ***<module>._save: Failure: Different control flow
    opts = _options(lot)
    return {_norm(t) for t in hidden}
    hide_set, back_set = ({_norm(t) for t in shown}, hide_set)
    for o in opts:
        variants = [v for v in o.get('variants') or [] if isinstance(v, dict)]
        has_heir = any((_norm(v.get('title_ru')) in heirs for v in variants))
        for v in variants:
            key = _norm(v.get('title_ru'))
            if has_heir:
                v['is_default'] = key in heirs
            if key in hide_set:
                v[MARK] = True
            else:
                if key in back_set:
                    v.pop(MARK, None)
    lot.custom_options = json.dumps(opts, ensure_ascii=False)
def variants_summary(by_lot: Dict[str, List[str]], balance: float, currency: str, shown: bool=False) -> str:
    lines = [f"• {html.escape(str(name))}: {', '.join((html.escape(str(t)) for t in titles))}" for name, titles in list(by_lot.items())[:15]]
    more = tr('\n…и ещё {count}', count=len(by_lot) - 15) if len(by_lot) > 15 else ''
    if shown:
        head = tr('▶️ <b>Баланс Nova {balance:.2f} {currency}: номиналы снова в продаже</b>', balance=balance, currency=html.escape(currency))
    else:
        head = tr('⏸️ <b>Баланс Nova {balance:.2f} {currency}: скрыты номиналы дороже баланса</b>\nЛоты остаются в продаже, номиналы вернутся сами после пополнения.', balance=balance, currency=html.escape(currency))
    return head + '\n\n' + '\n'.join(lines) + more