# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/plugins/smm_watch.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from __future__ import annotations
global _pruned_at
import html
import logging
import time
from typing import TYPE_CHECKING, Any, Dict, List, Optional, Set, Tuple
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.connectors.smm_panel import SmmPanelRefused, SmmPanelUnknown
from app.core.i18n import tr
from app.models.plugin_event import PluginEvent
from app.models.product import Product
from app.plugins.smm_options import OptionServiceRule, has_option_services, hidden_variants_of, parse_rules, unavailable_rule_of
from app.plugins.smm_panels import Panel, SettingError, _positive_int, number, panels_of
from app.plugins.smm_variant_visibility import VisibilitySyncResult, sync_variants
if TYPE_CHECKING:
    from app.plugins.smm import SmmPlugin
logger = logging.getLogger(__name__)
BALANCE_TTL = 600.0
BALANCE_LOW_TTL = 120.0
BALANCE_FAIL_TTL = 60.0
HOLD_PRUNE_EVERY = 600.0
_pruned_at = float('-inf')
_service_index_cache: Dict[str, Tuple[List[Dict[str, Any]], Dict[str, Dict[str, Any]]]] = {}
def _index_services(cache_key: str, svcs: List[Dict[str, Any]]) -> Dict[str, Dict[str, Any]]:
    hit = _service_index_cache.get(cache_key)
    if hit is not None and hit[0] is svcs:
        return hit[1]
    else:
        indexed = {s['service']: s for s in svcs}
        if len(_service_index_cache) > 64:
            _service_index_cache.clear()
        _service_index_cache[cache_key] = (svcs, indexed)
        return indexed
async def panel_balance(plugin: 'SmmPlugin', panel: Panel, settings: Dict[str, Any]) -> Optional[Tuple[float, str]]:
    cache = plugin._balance_cache
    key, now = (panel.cache_key(), time.monotonic())
    hit = cache.get(key)
    if hit is not None and now - hit[0] < hit[2]:
        return hit[1]
    else:
        value = None
        try:
            got = await plugin.client_of(settings, panel).balance()
            value = (float(got['balance']), str(got['currency']))
        except (SmmPanelRefused, SmmPanelUnknown, ValueError) as e:
            logger.warning(f'[AutoSMM] balance of panel {panel.id} not read: {e}')
        ttl = BALANCE_FAIL_TTL if value is None else BALANCE_LOW_TTL if value[0] < panel.min_balance else BALANCE_TTL
        plugin.forget_balances(now)
        cache[key] = (now, value, ttl)
        return value
async def _why_not(plugin: 'SmmPlugin', product: Product, settings: Dict[str, Any], panel: Panel, cfg: Dict[str, Any]) -> str:
    from app.constants import FALLBACK_MARKETPLACE_FEE_SHARE
    from app.services.fx_rate_service import get_usd_rub_for_cost
    balance = await panel_balance(plugin, panel, settings)
    if balance is not None and panel.min_balance > 0 and (balance[0] < panel.min_balance):
        return tr('баланс панели {id} {balance} ниже минимума {minimum}', id=panel.id, balance=f'{balance[0]:g} {balance[1]}', minimum=f'{panel.min_balance:g}')
    else:
        service_id = str(cfg.get('service_id') or '').strip()
        if not service_id:
            return ''
        else:
            try:
                services = await plugin.client_of(settings, panel).services()
            except (SmmPanelRefused, SmmPanelUnknown):
                return ''
            service = _index_services(panel.cache_key(), services).get(service_id)
            if service is None:
                return tr('услуга {service} пропала из панели {id}', service=service_id, id=panel.id)
            else:
                try:
                    per_unit = int(number(cfg.get('quantity_per_unit'), 1.0))
                    min_margin = number(settings.get('min_margin_rub'))
                except ValueError:
                    return ''
                if service['max'] and per_unit > service['max']:
                    return tr('количество {qty} на лот вне пределов услуги {service} ({min}–{max})', qty=per_unit, service=service_id, min=service['min'], max=service['max'] or '∞')
                else:
                    price = float(product.price or 0.0)
                    currency = str(balance[1] if balance else '').strip().upper()
                    if price <= 0 or currency not in ['USD', 'RUB']:
                        return ''
                    else:
                        rate = 1.0 if currency == 'RUB' else await get_usd_rub_for_cost()
                        cost = round(float(service['rate']) * per_unit / 1000.0 * rate, 2)
                        net = price * (1 - FALLBACK_MARKETPLACE_FEE_SHARE)
                        if net - cost < min_margin:
                            return tr('услуга {service} подорожала: себестоимость лота {cost} ₽ при цене {price} ₽ — маржа ниже минимальной', service=service_id, cost=f'{cost:g}', price=f'{price:g}')
                        else:
                            return ''
async def _prune_holds(plugin: 'SmmPlugin', db: AsyncSession) -> None:
    global _pruned_at
    from app.plugins import catalog
    now = time.monotonic()
    if now - _pruned_at < HOLD_PRUNE_EVERY or (not plugin._hold and (not plugin._warn_state) and (not plugin._hold_broken)):
        return None
    else:
        _pruned_at = now
        ids = list(set(plugin._hold) | set(plugin._warn_state) | set(plugin._hold_broken))
        rows = (await db.execute(select(Product).where(Product.id.in_(ids)))).scalars().all()
        alive = {p.id for p in rows if catalog.plugin_id_of(p) == plugin.manifest.id}
        for gone in [i for i in ids if i not in alive]:
            plugin._hold.pop(gone, None)
            plugin._hold_broken.pop(gone, None)
            plugin._warn_state.pop(gone, None)
async def _evaluate_rules(plugin: 'SmmPlugin', settings: Dict[str, Any], rules: List[OptionServiceRule]) -> Tuple[Dict[str, Tuple[OptionServiceRule, str]], Set[str], Set[str]]:
    configured = panels_of(settings)
    panel_ids = list(dict.fromkeys((r.panel for r in rules if r.service_id)))
    balances = {}
    services_by_panel = {}
    for pid in panel_ids:
        panel = configured.get(pid)
        if panel is None:
            continue
        else:
            bal = await panel_balance(plugin, panel, settings)
            balances[pid] = bal
            if panel.min_balance > 0 and (bal is None or bal[0] < panel.min_balance):
                    services_by_panel[pid] = None
                    continue
            try:
                svcs = await plugin.client_of(settings, panel).services()
                services_by_panel[pid] = _index_services(panel.cache_key(), svcs)
            except (SmmPanelRefused, SmmPanelUnknown):
                services_by_panel[pid] = None
            else:
                pass
    broken = {}
    healthy = set()
    unknown = set()
    for r in rules:
        if not r.service_id:
            continue
        else:
            key = r.key()
            panel = configured.get(r.panel)
            if panel is None:
                broken[key] = (r, tr('панель {id} не настроена в плагине', id=r.panel))
                continue
            else:
                bal = balances.get(r.panel)
                if panel.min_balance > 0:
                    if bal is None:
                        unknown.add(key)
                        continue
                    else:
                        if bal[0] < panel.min_balance:
                            broken[key] = (r, tr('баланс панели {id} {balance} ниже минимума {minimum}', id=panel.id, balance=f'{bal[0]:g} {bal[1]}', minimum=f'{panel.min_balance:g}'))
                            continue
                svc_map = services_by_panel.get(r.panel)
                if svc_map is None:
                    unknown.add(key)
                    continue
                else:
                    svc = svc_map.get(r.service_id)
                    if svc is None:
                        broken[key] = (r, tr('услуга {service} пропала из панели {id}', service=r.service_id, id=panel.id))
                        continue
                    else:
                        try:
                            per_unit = _positive_int(r.quantity_per_unit, 1, tr('Сколько отправить за 1 шт. лота'))
                        except SettingError as e:
                            broken[key] = (r, str(e))
                        else:
                            if svc['max'] and per_unit > svc['max']:
                                broken[key] = (r, tr('количество {qty} на лот вне пределов услуги {service} ({min}–{max})', qty=per_unit, service=r.service_id, min=svc['min'], max=svc['max'] or '∞'))
                            else:
                                healthy.add(key)
    return (broken, healthy, unknown)
async def _send_tg(text: str) -> None:
    # irreducible cflow, using cdg fallback
    try:
        from app.services.telegram_notifier import TelegramNotifier
        await TelegramNotifier.send_message(text)
    except Exception as e:
        logger.warning(f'[AutoSMM] Telegram notice failed: {e}', exc_info=True)
async def _log_variant_changes(db: AsyncSession, plugin_id: str, product: Product, res: VisibilitySyncResult) -> None:
    if res.hidden_names:
        names = ', '.join(res.hidden_names)
        text = tr('Скрыты проблемные варианты лота «{name}»: {variants}', name=product.name, variants=names)
        db.add(PluginEvent(plugin_id=plugin_id, level='warning', text=text))
        await db.commit()
        await _send_tg(tr('⏸️ AutoSMM: в лоте «{name}» скрыты проблемные варианты: {variants}. Остальные варианты остаются в продаже.', name=html.escape(product.name), variants=html.escape(names)))
    if res.shown_names:
        names = ', '.join(res.shown_names)
        text = tr('Возвращены варианты лота «{name}»: {variants}', name=product.name, variants=names)
        db.add(PluginEvent(plugin_id=plugin_id, level='info', text=text))
        await db.commit()
        await _send_tg(tr('▶️ AutoSMM: в лоте «{name}» снова доступны варианты: {variants}.', name=html.escape(product.name), variants=html.escape(names)))
async def _record_warn(plugin: 'SmmPlugin', db: AsyncSession, product: Product, summary: str) -> None:
    before = plugin._warn_state.get(product.id, '')
    if summary == before:
        return
    else:
        if summary:
            plugin._warn_state[product.id] = summary
            text = tr('AutoSMM: проблемы с услугами лота «{name}» (режим предупреждения): {reason}', name=product.name, reason=summary)
            db.add(PluginEvent(plugin_id=plugin.manifest.id, level='warning', text=text))
            await db.commit()
            await _send_tg(tr('⚠️ AutoSMM: в лоте «{name}» недоступны услуги вариантов ({reason}). Лот не скрыт (правило «Только предупреждать»), заказы на эти варианты уйдут в ручную выдачу.', name=html.escape(product.name), reason=html.escape(summary)))
        else:
            plugin._warn_state.pop(product.id, None)
            text = tr('AutoSMM: все услуги вариантов лота «{name}» снова доступны', name=product.name)
            db.add(PluginEvent(plugin_id=plugin.manifest.id, level='info', text=text))
            await db.commit()
async def _option_availability(plugin: 'SmmPlugin', db: AsyncSession, product: Product, settings: Dict[str, Any], cfg: Dict[str, Any]) -> Optional[int]:
    rules = parse_rules(cfg)
    broken, healthy, unknown = await _evaluate_rules(plugin, settings, rules)
    mode = unavailable_rule_of(cfg)
    summary = '; '.join((f'{r.label()}: {why}' for r, why in broken.values()))
    held_now = product.id in plugin._hold or bool(product.hidden_by_stock)
    if mode == 'warn_only':
        plugin._hold_broken.pop(product.id, None)
        if hidden_variants_of(cfg):
            res = await sync_variants(db, product, cfg, broken, healthy, unknown, restore_only=True)
            if not broken:
                await _log_variant_changes(db, plugin.manifest.id, product, res)
        await _record(plugin, db, product, '')
        if broken:
            await _record_warn(plugin, db, product, summary)
            return
        else:
            if not unknown:
                await _record_warn(plugin, db, product, '')
            return None
    else:
        if mode == 'hide_lot':
            plugin._warn_state.pop(product.id, None)
            plugin._hold_broken.pop(product.id, None)
            if not broken and (not unknown) and hidden_variants_of(cfg):
                        res = await sync_variants(db, product, cfg, broken, healthy, unknown, restore_only=True)
                        await _log_variant_changes(db, plugin.manifest.id, product, res)
            if broken:
                return await _record(plugin, db, product, summary)
            else:
                if unknown and held_now:
                    return 0
                else:
                    return await _record(plugin, db, product, '')
        else:
            plugin._warn_state.pop(product.id, None)
            opt_ref = (str(cfg.get('option_id') or '').strip(), str(cfg.get('option_name') or '').strip())
            hold_sig = (frozenset(broken), frozenset((r.key() for r in rules)), opt_ref)
            if product.hidden_by_stock and broken and (plugin._hold_broken.get(product.id) == hold_sig) and (product.id in plugin._hold):
                return 0
            else:
                res = await sync_variants(db, product, cfg, broken, healthy, unknown)
                await _log_variant_changes(db, plugin.manifest.id, product, res)
                if res.hide_whole_lot:
                    if res.transient_error:
                        plugin._hold_broken.pop(product.id, None)
                    else:
                        plugin._hold_broken[product.id] = hold_sig
                    return await _record(plugin, db, product, res.whole_lot_reason or summary)
                else:
                    if unknown and held_now:
                        return 0
                    else:
                        plugin._hold_broken.pop(product.id, None)
                        return await _record(plugin, db, product, '')
async def availability(plugin: 'SmmPlugin', db: AsyncSession, product: Product, settings: Dict[str, Any]) -> Optional[int]:
    from app.plugins import catalog
    await _prune_holds(plugin, db)
    cfg = catalog.product_settings(product)
    if has_option_services(cfg):
        return await _option_availability(plugin, db, product, settings, cfg)
    else:
        if hidden_variants_of(cfg):
            res = await sync_variants(db, product, cfg, {}, set(), set(), restore_only=True)
            await _log_variant_changes(db, plugin.manifest.id, product, res)
        plugin._hold_broken.pop(product.id, None)
        panel_id, panel = plugin.panel_for(settings, cfg)
        if not str(cfg.get('service_id') or '').strip() and panel is not None:
            return await _record(plugin, db, product, '')
        else:
            reason = tr('панель {id} не настроена в плагине', id=panel_id) if panel is None else await _why_not(plugin, product, settings, panel, cfg)
            return await _record(plugin, db, product, reason)
async def _record(plugin: 'SmmPlugin', db: AsyncSession, product: Product, reason: str) -> Optional[int]:
    before = plugin._hold.get(product.id, '')
    if reason == before:
        return 0 if reason else None
    else:
        if reason:
            plugin._hold[product.id] = reason
            text = tr('Лоты товара «{name}» сняты с продажи: {reason}', name=product.name, reason=reason)
            level = 'warning'
        else:
            plugin._hold.pop(product.id, None)
            text = tr('Лоты товара «{name}» снова можно продавать', name=product.name)
            level = 'info'
        db.add(PluginEvent(plugin_id=plugin.manifest.id, level=level, text=text))
        await db.commit()
        return 0 if reason else None