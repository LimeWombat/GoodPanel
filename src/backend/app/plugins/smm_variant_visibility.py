# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/plugins/smm_variant_visibility.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

# ***<module>: Failure: Different bytecode
from __future__ import annotations
import json
import logging
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Set, Tuple
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.i18n import tr
from app.models.marketplace_account import MarketplaceAccount
from app.models.product import Product
from app.plugins.smm_lot_options import MarketplaceOptionsError
from app.plugins.smm_lot_options import find_ggsel_option, ggsel_variant_name, needs_marketplace_sync, plan_variant_sync, plati_option_info, plati_variant_name, plati_variant_payload
from app.plugins.smm_lot_options import read_lot_options
from app.plugins.smm_options import OptionServiceRule, has_option_services, hidden_variants_of, norm_text, parse_rules
from app.plugins.smm_panels import is_ascii_positive_digits
from app.services.lot_variants import truthy
from app.services.lot_variants_live import ggsel_offer_id, plati_product_id
logger = logging.getLogger(__name__)
@dataclass
class VisibilitySyncResult:
    hide_whole_lot: bool = False
    whole_lot_reason: str = ''
    hidden_names: List[str] = field(default_factory=list)
    shown_names: List[str] = field(default_factory=list)
    transient_error: bool = False
async def _active_accounts(db: AsyncSession, marketplace: str) -> List[MarketplaceAccount]:
    rows = await db.execute(select(MarketplaceAccount).where(MarketplaceAccount.marketplace == marketplace, MarketplaceAccount.is_active.is_(True)))
    return list(rows.scalars().all())
async def _save_hidden_marks(db: AsyncSession, product: Product, add_ids: Set[str], drop_ids: Set[str]) -> None:
    if not add_ids and (not drop_ids):
        return
    else:
        from app.plugins import catalog
        await db.refresh(product, ['plugin_config'])
        cfg = catalog.product_settings(product)
        updated = [vid for vid in hidden_variants_of(cfg) if vid not in drop_ids]
        for vid in sorted(add_ids):
            if vid not in updated:
                updated.append(vid)
        if updated:
            cfg['hidden_by_smm_variants'] = updated
        else:
            if not has_option_services(cfg):
                cfg.pop('hidden_by_smm_variants', None)
                cfg.pop('option_id', None)
                cfg.pop('option_name', None)
            else:
                cfg['hidden_by_smm_variants'] = []
        product.plugin_config = json.dumps(cfg, ensure_ascii=False)
        await db.commit()
async def _sync_ggsel(db: AsyncSession, product: Product, cfg: Dict[str, Any], rules: List[OptionServiceRule], broken: Dict[str, Tuple[OptionServiceRule, str]], healthy_keys: Set[str], unknown_keys: Set[str], restore_only: bool, other_market: bool) -> VisibilitySyncResult:
    # ***<module>._sync_ggsel: Failure: Different control flow
    from app.services import review_sync
    res, oid = (VisibilitySyncResult(), ggsel_offer_id(product.ggsel_offer_id))
    if not oid:
        return res
    else:
        saw_offer = False
        for acc in await _active_accounts(db, 'ggsel'):
            try:
                client = await review_sync.ggsel_client(acc, db)
                raw_opts = await client.fetch_options(oid)
            except Exception as e:
                logger.warning(f'[AutoSMM] GGSel fetch_options #{oid} failed: {e}', exc_info=True)
                raw_opts = None
            if not raw_opts:
                continue
            else:
                opt = find_ggsel_option(raw_opts, cfg)
                if opt is None:
                    saw_offer = True
                    continue
                else:
                    live_vs = [v for v in opt.get('variants') or [] if not isinstance(v, dict) or v.get('id') is not None and v.get('status') != 'archived']
                    plan = plan_variant_sync(rules, live_vs, broken, healthy_keys, unknown_keys, set(hidden_variants_of(cfg)), id_field='id', name_fn=ggsel_variant_name, is_visible_fn=lambda v: str(v.get('status') or 'active') == 'active', restore_only=restore_only, other_market=other_market)
                    if plan.hide_whole_lot:
                        return VisibilitySyncResult(hide_whole_lot=True, whole_lot_reason=plan.whole_lot_reason)
                    else:
                        if not plan.to_hide and (not plan.to_show):
                            await _save_hidden_marks(db, product, set(), plan.stale)
                            return res
                        else:
                            was_active = False
                            if not product.hidden_by_stock:
                                try:
                                    offer = await client.get_offer(oid)
                                    was_active = isinstance(offer, dict) and offer.get('status') == 'active'
                                except Exception as e:
                                    logger.warning(f'[AutoSMM] GGSel get_offer #{oid} failed: {e}', exc_info=True)
                            any_ok = False
                            try:
                                if plan.to_hide:
                                    hide_ids = [int(v) for v in plan.to_hide if is_ascii_positive_digits(v)]
                                    if hide_ids:
                                        any_ok = bool(await client.set_variants_visibility(oid, opt['id'], hide_ids, 'hidden')) or any_ok
                                if plan.to_show:
                                    show_ids = [int(v) for v in plan.to_show if is_ascii_positive_digits(v)]
                                    if show_ids:
                                        any_ok = bool(await client.set_variants_visibility(oid, opt['id'], show_ids, 'active')) or any_ok
                            except Exception as e:
                                logger.warning(f'[AutoSMM] GGSel set_variants_visibility #{oid} failed: {e}', exc_info=True)
                            if was_active and any_ok and hasattr(client, '_keep_active_after_edit'):
                                        client._keep_active_after_edit(oid)
                            try:
                                after_raw = await client.fetch_options(oid, fresh=True)
                            except Exception as e:
                                logger.warning(f'[AutoSMM] GGSel confirm fetch_options #{oid} failed: {e}', exc_info=True)
                                after_raw = None
                            after_opt = find_ggsel_option(after_raw or [], cfg) if after_raw else None
                            after_st = {str(v['id']): str(v.get('status') or 'active') if isinstance(v, dict) and v.get('id') is not None else v for v in (after_opt or {}).get('variants') or []}
                            conf_hide = {vid for vid in plan.to_hide if after_st.get(vid) == 'hidden'}
                            conf_show = {vid for vid in plan.to_show if after_st.get(vid) == 'active'}
                            await _save_hidden_marks(db, product, conf_hide, conf_show | plan.stale)
                            res.hidden_names.extend((ggsel_variant_name(plan.by_id[vid]) for vid in sorted(conf_hide)))
                            res.shown_names.extend((ggsel_variant_name(plan.by_id[vid]) for vid in sorted(conf_show)))
                            if len(conf_hide) < len(plan.to_hide):
                                res.hide_whole_lot = True
                                res.transient_error = True
                                res.whole_lot_reason = tr('площадка не подтвердила скрытие проблемного варианта — скрываем весь лот')
                            if len(conf_show) < len(plan.to_show):
                                res.transient_error = True
                            return res
        if broken and (not restore_only):
            res.hide_whole_lot = True
            res.transient_error = True
            if saw_offer:
                res.whole_lot_reason = tr('не найдена опция лота для скрытия проблемных вариантов')
                return res
            else:
                res.whole_lot_reason = tr('не удалось прочитать опции лота на GGSel — скрываем весь лот')
                return res
        else:
            if restore_only and hidden_variants_of(cfg):
                    res.transient_error = True
            return res
async def _sync_plati(db: AsyncSession, product: Product, cfg: Dict[str, Any], rules: List[OptionServiceRule], broken: Dict[str, Tuple[OptionServiceRule, str]], healthy_keys: Set[str], unknown_keys: Set[str], restore_only: bool, other_market: bool) -> VisibilitySyncResult:
    # ***<module>._sync_plati: Failure: Different control flow
    from app.services import review_sync
    res, pid_s = (VisibilitySyncResult(), plati_product_id(product.digiseller_id))
    if not is_ascii_positive_digits(pid_s):
        return res
    else:
        pid = int(pid_s)
        for acc in await _active_accounts(db, 'digiseller'):
            try:
                client = review_sync.plati_client(acc)
                info = await plati_option_info(client, pid, cfg)
            except Exception as e:
                logger.warning(f'[AutoSMM] Plati option read for #{pid} failed: {e}', exc_info=True)
                info = None
            if info is None:
                continue
            else:
                opt_id = int(info.get('id', info.get('option_id') or 0))
                live_vs = [v for v in info.get('variants') or [] if isinstance(v, dict) and v.get('variant_id') is not None]
                plan = plan_variant_sync(rules, live_vs, broken, healthy_keys, unknown_keys, set(hidden_variants_of(cfg)), id_field='variant_id', name_fn=plati_variant_name, is_visible_fn=lambda v: truthy(v.get('visible', True)), restore_only=restore_only, other_market=other_market)
                if plan.hide_whole_lot:
                    return VisibilitySyncResult(hide_whole_lot=True, whole_lot_reason=plan.whole_lot_reason)
                else:
                    if not plan.to_hide and (not plan.to_show):
                        await _save_hidden_marks(db, product, set(), plan.stale)
                        return res
                    else:
                        return [(v, False) for v in plan.to_hide]
                        for vid, vis in [(v, True) for v in plan.to_show]:
                            if not is_ascii_positive_digits(vid):
                                continue
                            else:
                                try:
                                    await client.update_variant(opt_id, int(vid), plati_variant_payload(plan.by_id[vid], visible=vis))
                                except Exception as e:
                                    logger.warning(f'[AutoSMM] Plati update_variant {vid} on #{pid} failed: {e}', exc_info=True)
                                else:
                                    pass
                        try:
                            from app.services import plati_card_cache
                            plati_card_cache.forget(pid)
                        except ImportError:
                            pass
                        try:
                            again = await client.option_info(opt_id) or {}
                        except Exception as e:
                            logger.warning(f'[AutoSMM] Plati confirm option_info #{opt_id} failed: {e}', exc_info=True)
                            again = {}
                        after_vis = {str(v['variant_id']): truthy(v.get('visible', True)) if isinstance(v, dict) and v.get('variant_id') is not None else v for v in again.get('variants') or []}
                        conf_hide = {vid for vid in plan.to_hide if after_vis.get(vid) is False}
                        conf_show = {vid for vid in plan.to_show if after_vis.get(vid) is True}
                        await _save_hidden_marks(db, product, conf_hide, conf_show | plan.stale)
                        res.hidden_names.extend((plati_variant_name(plan.by_id[vid]) for vid in sorted(conf_hide)))
                        res.shown_names.extend((plati_variant_name(plan.by_id[vid]) for vid in sorted(conf_show)))
                        if len(conf_hide) < len(plan.to_hide):
                            res.hide_whole_lot = True
                            res.transient_error = True
                            res.whole_lot_reason = tr('площадка не подтвердила скрытие проблемного варианта — скрываем весь лот')
                        if len(conf_show) < len(plan.to_show):
                            res.transient_error = True
                        return res
        if broken and (not restore_only):
            res.hide_whole_lot = True
            res.transient_error = True
            res.whole_lot_reason = tr('не удалось прочитать опции лота на Plati — скрываем весь лот')
            return res
        else:
            if restore_only and hidden_variants_of(cfg):
                    res.transient_error = True
            return res
def _merge_results(items: List[VisibilitySyncResult]) -> VisibilitySyncResult:
    out = VisibilitySyncResult()
    reasons = []
    for r in items:
        if r.hide_whole_lot:
            out.hide_whole_lot = True
            if r.whole_lot_reason:
                reasons.append(r.whole_lot_reason)
        if r.transient_error:
            out.transient_error = True
        out.hidden_names.extend(r.hidden_names)
        out.shown_names.extend(r.shown_names)
    out.whole_lot_reason = '; '.join(reasons)
    return out
# return {'restore_only': False, 'only_marketplace': None}
async def sync_variants(db: AsyncSession, product: Product, cfg: Dict[str, Any], broken: Dict[str, Tuple[OptionServiceRule, str]], healthy_keys: Set[str], unknown_keys: Set[str], *, restore_only: bool, only_marketplace: Optional[str]) -> VisibilitySyncResult:
    rules, hidden_marks = (parse_rules(cfg), hidden_variants_of(cfg))
    both = bool(product.ggsel_offer_id and product.digiseller_id)
    if not needs_marketplace_sync(rules, broken, healthy_keys, hidden_marks, restore_only, both_markets=both):
        return VisibilitySyncResult()
    else:
        results = []
        if product.ggsel_offer_id and only_marketplace in (None, 'ggsel'):
                results.append(await _sync_ggsel(db, product, cfg, rules, broken, healthy_keys, unknown_keys, restore_only, both))
        if product.digiseller_id and only_marketplace in (None, 'digiseller'):
                if results:
                    from app.plugins import catalog
                    cfg = catalog.product_settings(product)
                results.append(await _sync_plati(db, product, cfg, rules, broken, healthy_keys, unknown_keys, restore_only, both))
        if results:
            return _merge_results(results)
        else:
            if broken and (not restore_only):
                return VisibilitySyncResult(hide_whole_lot=True, whole_lot_reason='; '.join((f'{r.label()}: {why}' for r, why in broken.values())))
            else:
                return VisibilitySyncResult()
# return {'marketplace': None, 'incoming': None}
async def restore_smm_hidden_variants(db: AsyncSession, product: Product, *, marketplace: Optional[str], incoming: Optional[Dict[str, Any]]) -> bool:
    if incoming is not None:
        return await restore_if_option_changed(db, product, incoming)
    else:
        from app.plugins import catalog
        if catalog.plugin_id_of(product) != 'smm':
            return True
        else:
            cfg = catalog.product_settings(product)
            if not hidden_variants_of(cfg):
                return True
            else:
                if not product.ggsel_offer_id and (not product.digiseller_id):
                    return True
                else:
                    if marketplace not in (None, 'ggsel', 'digiseller'):
                        return True
                    else:
                        res = await sync_variants(db, product, cfg, {}, set(), set(), restore_only=True, only_marketplace=marketplace)
                        if res.transient_error:
                            return False
                        else:
                            if marketplace is None and hidden_variants_of(catalog.product_settings(product)):
                                return False
                            else:
                                return True
async def restore_if_option_changed(db: AsyncSession, product: Product, incoming: Dict[str, Any]) -> bool:
    from app.plugins import catalog
    if catalog.plugin_id_of(product) != 'smm' or not has_option_services(incoming):
        return True
    else:
        existing = catalog.product_settings(product)
        if not hidden_variants_of(existing):
            return True
        else:
            old_id, new_id = (str(existing.get('option_id') or '').strip(), str(incoming.get('option_id') or '').strip())
            old_name, new_name = (norm_text(existing.get('option_name')), norm_text(incoming.get('option_name')))
            id_changed = bool(old_id and new_id and (old_id != new_id))
            unbound = 'option_id' in incoming and (not new_id) and bool(old_id)
            name_changed = bool(old_name and new_name and (old_name != new_name) and (not (old_id and new_id and (old_id == new_id))))
            if not id_changed and (not name_changed) and (not unbound):
                return True
            else:
                return await restore_smm_hidden_variants(db, product)