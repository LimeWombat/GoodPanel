# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/plugins/smm.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from __future__ import annotations
import asyncio
import logging
from datetime import datetime, timezone
from typing import Any, ClassVar, Dict, Optional, Tuple
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.connectors.smm_panel import SmmPanelClient, SmmPanelDown, SmmPanelRateLimited, SmmPanelRefused, SmmPanelUnknown
from app.core.i18n import tr
from app.models.order import Order
from app.models.product import Product
from app.models.smm_order import SmmOrder, SmmOrderState
from app.plugins import smm_commands, smm_margin, smm_messages, smm_options, smm_panels, smm_settle, smm_watch
from app.plugins.low_balance import manual_result
from app.plugins.messages import say
from app.plugins.seller import MessageContext, OrderContext, Outcome, PluginManifest, PluginResult, SellerPlugin, SettingField
from app.plugins.smm_panels import DEFAULT_ALLOWED_DOMAINS, DEFAULT_PANEL, SUPPLIER_PREFIX, Panel, _domain_allowed, _link_from_options, flat_settings, format_supplier_id, number, panels_of, product_setting_fields, setting_fields
from app.services import money_journal
logger = logging.getLogger(__name__)
STUCK_AFTER_HOURS = smm_settle.STUCK_AFTER_HOURS
ERROR_ESCALATE_HOURS = smm_settle.ERROR_ESCALATE_HOURS
POLL_MIN_INTERVAL_SECONDS = smm_settle.POLL_MIN_INTERVAL_SECONDS
RETRY_PAUSE_SECONDS = 1.5
async def _pause(seconds: float) -> None:
    await asyncio.sleep(seconds)
class SmmBookkeepingError(RuntimeError):
    pass
class SmmPlugin(SellerPlugin):
    # ***<module>.SmmPlugin: Failure: Different bytecode
    poll_interval_seconds = POLL_MIN_INTERVAL_SECONDS
    supplier_prefix = SUPPLIER_PREFIX
    reply_only_statuses = ('refunded',)
    _down_until: ClassVar[Dict[str, float]] = {}
    _balance_cache: ClassVar[Dict[str, Tuple[float, Optional[Tuple[float, str]], float]]] = {}
    _hold: ClassVar[Dict[int, str]] = {}
    _hold_broken: ClassVar[Dict[int, Any]] = {}
    _warn_state: ClassVar[Dict[int, str]] = {}
    transport: ClassVar[Any] = None
    manifest = PluginManifest(id='smm', title='AutoSMM', title_en='AutoSMM', summary='Подписчики, просмотры и лайки через вашу SMM-панель: заказ уходит в панель сам, покупатель получает отчёт.', summary_en='Followers, views and likes through your SMM panel: the order goes to the panel by itself, the buyer gets a report.', category='supply', marketplaces=('ggsel', 'digiseller'), settings=(*setting_fields(), smm_messages.MARGIN_FIELD), product_settings=SettingField('allowed_domains', 'Разрешённые домены ссылки (через запятую)', 'Allowed link domains (comma-separated)', kind='textarea', help=f'По умолчанию: {DEFAULT_ALLOWED_DOMAINS}', help_en=f'Default: {DEFAULT_ALLOWED_DOMAINS}'), commands=product_setting_fields(), commands_switchable=('!чек', '!рефилл', '!помощь'), messages=smm_messages.CMD_SWITCHABLE, available=True)
    def _client(self, settings: Dict[str, Any]) -> SmmPanelClient:
        return SmmPanelClient(str(settings.get('panel_url') or ''), str(settings.get('api_key') or ''), transport=self.transport)
    def client_of(self, settings: Dict[str, Any], panel: Panel) -> SmmPanelClient:
        return self._client(flat_settings(settings, panel.id))
    @staticmethod
    def panel_for(settings: Dict[str, Any], product_settings: Dict[str, Any]) -> Tuple[str, Optional[Panel]]:
        panel_id = str(product_settings.get('panel') or DEFAULT_PANEL).strip() or DEFAULT_PANEL
        return (panel_id, panels_of(settings).get(panel_id))
    @staticmethod
    async def _row(db: AsyncSession, order_id: int) -> Optional[SmmOrder]:
        return (await db.execute(select(SmmOrder).where(SmmOrder.order_id == order_id))).scalar_one_or_none()
    @staticmethod
    async def _service(client: SmmPanelClient, service_id: str) -> Dict[str, Any]:
        services = await client.services()
        row = next((s for s in services if s['service'] == str(service_id)), None)
        if row is None:
            raise SmmPanelRefused(tr('услуга {id} больше не найдена в панели', id=service_id))
        else:
            return row
    async def _read_panel(self, client: SmmPanelClient, service_id: str) -> Tuple[Dict[str, Any], Dict[str, Any]]:
        for attempt in [1, 2]:
            try:
                return (await self._service(client, service_id), await client.balance())
            except SmmPanelDown:
                if attempt == 2:
                    raise
                else:
                    await _pause(RETRY_PAUSE_SECONDS)
                    client.forget_failure()
            else:
                pass
        raise AssertionError('unreachable')
    pass
    async def _cost_rub(self, client: SmmPanelClient, service_id: str, quantity: int, info: Optional[Dict[str, Any]]) -> float:
        from app.services.fx_rate_service import get_usd_rub_for_cost
        svc, balance = await self._read_panel(client, service_id)
        if quantity < svc['min'] or (svc['max'] and quantity > svc['max']):
            raise SmmPanelRefused(tr('количество {qty} вне диапазона панели ({min}–{max})', qty=quantity, min=svc['min'], max=svc['max'] or '∞'))
        else:
            cost_native = float(svc['rate']) * quantity / 1000.0
            currency = str(balance['currency'] or '').strip().upper()
            sign = {'USD': '$', 'RUB': '₽'}.get(currency)
            if sign is None:
                raise SmmPanelRefused(tr('панель считает в {currency} — нужна ручная выдача', currency=balance['currency']))
            else:
                if balance['balance'] + 1e-09 < cost_native:
                    raise smm_panels.SmmLowBalance(tr('на балансе панели {balance} {sign}, а заказ стоит {cost} {sign} — пополните панель', balance=round(balance['balance'], 2), cost=round(cost_native, 2), sign=sign))
                else:
                    if info is not None:
                        info.update(total=quantity, rate=float(svc['rate']))
                    if currency == 'RUB':
                        return round(cost_native, 2)
                    else:
                        rate = await get_usd_rub_for_cost()
                        if info is not None:
                            info['fx'] = rate
                        return round(cost_native * rate, 2)
    pass
    async def _margin_ok(self, db: AsyncSession, order: Order, quantity: int, cost_rub: float, min_margin: float, info: Optional[Dict[str, Any]]) -> Tuple[str, float, float]:
        return await smm_margin.margin_ok(db, order, quantity, cost_rub, min_margin, info)
    async def _submit(self, db: AsyncSession, order: Order, client: SmmPanelClient, panel_id: str, service_id: str, quantity: int, link: str, cost_rub: float, fee_share: float, net_rub: float, rule: str, settings: Dict[str, Any]) -> PluginResult:
        # irreducible cflow, using cdg fallback
        # ***<module>.SmmPlugin._submit: Failure: Compilation Error
        limit_reason = await money_journal.begin_purchase(db, order, cost_rub, params={'_supplier': 'smm'})
        if limit_reason:
            return PluginResult(Outcome.MANUAL, reason=limit_reason)
        else:
            row = await self._row(db, order.id)
            if row is None:
                row = SmmOrder(order_id=order.id, service_id=service_id, quantity=quantity, link=link)
                db.add(row)
            row.panel, row.service_id, row.quantity, row.link, row.rule = (panel_id, service_id, quantity, link, rule)
            row.state = SmmOrderState.SUBMITTING.value
            await db.commit()
            panel_order_id = await client.add(service_id, link, quantity)
                try:
                    row.state = SmmOrderState.RUNNING.value
                    row.panel_order_id = panel_order_id
                    row.submitted_at = datetime.now(timezone.utc)
                    order.fee_share, order.net_rub = (fee_share, round(net_rub, 2))
                    order.profit_rub = round(net_rub - cost_rub, 2)
                    await db.commit()
                except Exception as e:
                    await db.rollback()
                    await db.refresh(order)
                    note = tr('заказ №{id} создан в панели {panel}, но запись о нём не сохранилась: {error}', id=panel_order_id, panel=panel_id, error=e)
                    await money_journal.finish_purchase(db, order, 'unknown', note=note)
                    raise SmmBookkeepingError(note) from e
                await money_journal.finish_purchase(db, order, 'ok')
                return PluginResult(Outcome.PROCESSING, message=smm_messages.accepted_text(settings, quantity, link), supplier_order_id=format_supplier_id(panel_id, panel_order_id), cost_rub=cost_rub)
                except SmmPanelRateLimited as e:
                        return await self._refused(db, order, row, tr('панель ограничила частоту запросов, заказ не принят — повторите чуть позже ({error})', error=e))
                    except SmmPanelRefused as e:
                            return await self._refused(db, order, row, tr('панель отказала: {error}', error=e))
                        except Exception as e:
                                await money_journal.finish_purchase(db, order, 'unknown', note=str(e))
                                raise
    @staticmethod
    async def _refused(db: AsyncSession, order: Order, row: SmmOrder, reason: str) -> PluginResult:
        row.state = SmmOrderState.REFUSED.value
        await db.commit()
        await money_journal.finish_purchase(db, order, 'failed', note=reason)
        return await manual_result(db, order, reason)
    async def on_order(self, db: AsyncSession, order: Order, product: Product, ctx: OrderContext) -> PluginResult:
        # irreducible cflow, using cdg fallback
        # ***<module>.SmmPlugin.on_order: Failure: Compilation Error
        resolved, err = smm_options.resolve_order_service(ctx.product_settings, ctx.options)
        if err or resolved is None:
            return PluginResult(Outcome.MANUAL, reason=err)
            min_margin = number(ctx.settings.get('min_margin_rub'))
                service_id = resolved.service_id
                quantity = resolved.quantity_per_unit * max(1, ctx.quantity)
                rule = resolved.partial_rule
                existing = await self._row(db, order.id)
                if existing is not None and existing.state == SmmOrderState.UNKNOWN.value:
                    existing.state = SmmOrderState.REFUSED.value
                    await db.commit()
                    return PluginResult(Outcome.MANUAL, reason=tr('прошлая отправка заказа в панель оборвалась без ответа — возможно, заказ там уже создан. Проверьте кабинет панели; если заказа нет, нажмите «Купить заново» ещё раз'))
                else:
                    redoable = (SmmOrderState.WAITING_LINK.value, SmmOrderState.REFUSED.value)
                    if existing is not None and existing.state not in redoable:
                        return PluginResult(Outcome.MANUAL, reason=tr('заказ уже отправлен в панель (№{panel}, статус «{state}») — проверьте его там', panel=existing.panel_order_id or '?', state=existing.state))
                    else:
                        if order.currency != 'RUB':
                            return PluginResult(Outcome.MANUAL, reason=tr('заказ не в рублях — нужна ручная выдача'))
                        else:
                            panel_id = resolved.panel_id
                            panel = panels_of(ctx.settings).get(panel_id)
                            if panel is None:
                                return PluginResult(Outcome.MANUAL, reason=tr('панель {id} не настроена в плагине', id=panel_id))
                            else:
                                allowed = str(ctx.settings.get('allowed_domains') or DEFAULT_ALLOWED_DOMAINS)
                                link = _link_from_options(ctx.options, skip_index=resolved.matched_option_index)
                                if link and (not _domain_allowed(link, allowed)):
                                    return PluginResult(Outcome.MANUAL, reason=tr('домен ссылки {link} не разрешён в настройках плагина', link=link))
                                else:
                                    client = self.client_of(ctx.settings, panel)
                                    cost_info = {'per_unit': resolved.quantity_per_unit}
                    cost_rub = await self._cost_rub(client, service_id, quantity, cost_info)
                        why_not, fee_share, net_rub = await self._margin_ok(db, order, ctx.quantity, cost_rub, min_margin, cost_info)
                        if why_not:
                            return PluginResult(Outcome.MANUAL, reason=why_not)
                        else:
                            if not link:
                                if existing is None:
                                    existing = SmmOrder(order_id=order.id, service_id=service_id, quantity=quantity, link='')
                                    db.add(existing)
                                existing.panel, existing.service_id, existing.quantity = (panel_id, service_id, quantity)
                                existing.link, existing.state, existing.rule = ('', SmmOrderState.WAITING_LINK.value, rule)
                                await db.commit()
                                return PluginResult(Outcome.WAITING_BUYER, message=say(ctx.settings, smm_messages.MSG_ASK_LINK, allowed=allowed))
                            else:
                                return await self._submit(db, order, client, panel_id, service_id, quantity, link, cost_rub, fee_share, net_rub, rule, ctx.settings)
                except ValueError as e:
                        return PluginResult(Outcome.MANUAL, reason=str(e))
                        except (SmmPanelRefused, SmmPanelUnknown) as e:
                                return await manual_result(db, order, e)
    async def on_buyer_message(self, db: AsyncSession, ctx: MessageContext) -> Optional[PluginResult]:
        return await smm_commands.on_buyer_message(self, db, ctx)
    def poll_blocked(self, order: Order, settings: Dict[str, Any]) -> bool:
        return smm_settle.poll_blocked(self, order, settings)
    async def on_mark_cleared(self, db: AsyncSession, order: Order) -> None:
        row = await self._row(db, order.id)
        if row is not None and row.state == SmmOrderState.SUBMITTING.value and (not row.panel_order_id):
                    row.state = SmmOrderState.UNKNOWN.value
                    await db.commit()
    async def check_progress(self, db: AsyncSession, order: Order, product: Product, settings: Dict[str, Any]) -> Optional[PluginResult]:
        return await smm_settle.check_progress(self, db, order, product, settings)
    async def availability(self, db: AsyncSession, product: Product, settings: Dict[str, Any]) -> Optional[int]:
        return await smm_watch.availability(self, db, product, settings)
    def forget_balances(self, now: float) -> None:
        for key in [k for k, (at, _value, life) in self._balance_cache.items() if now - at >= life]:
            self._balance_cache.pop(key, None)
    def hold_reason(self, product_id: int) -> str:
        return self._hold.get(product_id, '')
    async def check_settings(self, settings: Dict[str, Any]) -> str:
        panels = panels_of(settings)
        if not panels:
            return tr('Не настроена ни одна панель')
        else:
            problems = []
            for panel in panels.values():
                try:
                    await self.client_of(settings, panel).balance()
                except (SmmPanelRefused, SmmPanelUnknown, ValueError) as e:
                    problems.append(tr('Панель {id}: {error}', id=panel.id, error=e))
                else:
                    pass
            return '; '.join(problems)
    def validate_settings(self, values: Dict[str, Any]) -> str:
        return smm_panels.validate_settings(values)
    def validate_product_config(self, config: Dict[str, Any]) -> str:
        return smm_panels.validate_product_config(config, smm_settle.RULES)
    def preserve_product_config(self, existing: Dict[str, Any], merged: Dict[str, Any]) -> Dict[str, Any]:
        return smm_options.normalize_and_preserve(existing, merged)