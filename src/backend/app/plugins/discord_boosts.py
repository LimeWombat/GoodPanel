# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/plugins/discord_boosts.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from __future__ import annotations
import hashlib
import logging
from datetime import datetime, timezone
from typing import Any, ClassVar, Dict, Optional, Tuple
from sqlalchemy.ext.asyncio import AsyncSession
from app.connectors.boost_supplier_client import DEFAULT_HOLDBOOST_URL, BoostSupplierClient, BoostSupplierDown, BoostSupplierRefused, BoostSupplierUnknown, is_server_settings_error
from app.core.i18n import tr
from app.models.order import Order, OrderStatus
from app.models.product import Product
from app.plugins.buyer_wait import close_wait, mark_wait, waiting_quantity
from app.plugins.discord_boosts_guard import hold_lot, is_held, over_plan
from app.plugins.discord_boosts_helpers import extract_discord_invite, low_balance_reason
from app.plugins.discord_boosts_helpers import invite_from_ctx as _invite_from_ctx
from app.plugins.discord_boosts_helpers import parse_float as _parse_float
from app.plugins.discord_boosts_helpers import parse_int as _parse_int
from app.plugins.discord_boosts_helpers import product_cfg as _product_cfg
from app.plugins.discord_boosts_helpers import read_partial_state as _read_partial_state
from app.plugins.discord_boosts_helpers import safe_reason as _safe_reason
from app.plugins.discord_boosts_helpers import write_partial_state as _write_partial_state
from app.plugins.discord_boosts_texts import MANIFEST, MSG_ASK, MSG_BAD_INVITE, MSG_DONE, MSG_NOT_SENT, MSG_SERVER_BLOCKED, MSG_STATUS, MSG_STATUS_ERR, PLUGIN_TERMS, stock_key_for_term
from app.plugins.low_balance import is_low_balance_error, low_balance_result, manual_result
from app.plugins.margin import is_negative_margin_setting, margin_pct, min_margin_setting, net_revenue
from app.plugins.messages import say
from app.plugins.seller import MessageContext, OrderContext, Outcome, PluginResult, SellerPlugin
from app.plugins.supplier_stuck import is_stuck, stuck_reason
logger = logging.getLogger(__name__)
__all__ = ['DiscordBoostsPlugin', 'extract_discord_invite']
SUPPLIER_PREFIX = 'bst:'
DEFAULT_MIN_BALANCE_RUB = 300.0
DEFAULT_MIN_MARGIN_PCT = 10.0
DEFAULT_MONTHS = 1
MIN_BALANCE_CACHE_SECONDS = 300
AVAIL_FAIL_CACHE_SECONDS = 60
MIN_ORDER_BOOSTS = 2
MAX_BOOSTS_PER_PURCHASE = 40
PARTIAL_SETTLE_SECONDS = 1200
class DiscordBoostsPlugin(SellerPlugin):
    # ***<module>.DiscordBoostsPlugin: Failure: Different bytecode
    poll_interval_seconds: ClassVar[int] = 45
    supplier_prefix: ClassVar[str] = SUPPLIER_PREFIX
    manifest = MANIFEST
    def __init__(self) -> None:
        self._avail_cache = None
        self._hold = {}
    @staticmethod
    def _key_hash(settings: Dict[str, Any]) -> str:
        raw = str(settings.get('api_key') or '').strip()
        return hashlib.sha256(raw.encode('utf-8')).hexdigest()[:16]
    def _client(self, settings: Dict[str, Any]) -> BoostSupplierClient:
        return BoostSupplierClient(api_url=DEFAULT_HOLDBOOST_URL, api_key=str(settings.get('api_key') or '').strip())
    async def _check_margin(self, db: AsyncSession, order: Order, quantity: int, cost_rub: float, min_margin_pct: float) -> str:
        net_rub = await net_revenue(db, order, quantity)
        if (order.total_price or 0) <= 0 or net_rub <= 0:
            return tr('нулевая выручка заказа — проверьте цену лота')
        else:
            margin = margin_pct(net_rub, cost_rub)
            if margin < min_margin_pct:
                return tr('маржа {pct}% ниже минимума {min_pct}% (выручка {net} ₽, закупка {cost} ₽)', pct=round(margin, 1), min_pct=round(min_margin_pct, 1), net=round(net_rub, 2), cost=round(cost_rub, 2))
            else:
                return ''
    def _validate_order_params(self, order: Order, p_settings: Dict[str, Any], quantity: int) -> Tuple[int, int, Optional[str]]:
        boost_count = _parse_int(p_settings.get('boost_count'), 0)
        if boost_count <= 0:
            return (0, 0, tr('у товара не указано количество бустов'))
        else:
            total_boosts = boost_count * max(1, quantity)
            if total_boosts < MIN_ORDER_BOOSTS or total_boosts > MAX_BOOSTS_PER_PURCHASE:
                return (0, 0, tr('недопустимое число бустов ({count}): HoldBoost принимает от 2 до 40', count=total_boosts))
            else:
                months = _parse_int(p_settings.get('months'), DEFAULT_MONTHS)
                if months not in PLUGIN_TERMS:
                    return (0, 0, tr('неподдерживаемый срок бустов ({months}): допустимы 1, 2, 3 или 23', months=months))
                else:
                    if order.currency != 'RUB':
                        return (0, 0, tr('заказ не в рублях — нужна ручная выдача'))
                    else:
                        return (total_boosts, months, None)
    # return (None,)
    async def _submit_boost(self, db: AsyncSession, order: Order, settings: Dict[str, Any], p_settings: Dict[str, Any], quantity: int, invite: str, product: Optional[Product]) -> PluginResult:
        # irreducible cflow, using cdg fallback
        # ***<module>.DiscordBoostsPlugin._submit_boost: Failure: Compilation Error
        if order.supplier_order_id and str(order.supplier_order_id).startswith(SUPPLIER_PREFIX):
            return PluginResult(Outcome.PROCESSING, supplier_order_id=order.supplier_order_id)
        else:
            total_boosts, months, err = self._validate_order_params(order, p_settings, quantity)
            if err:
                return PluginResult(Outcome.MANUAL, reason=err)
            else:
                min_margin_pct = min_margin_setting(settings.get('min_margin_pct'), DEFAULT_MIN_MARGIN_PCT)
                unit_cost = _parse_float(p_settings.get('cost_rub'), (-1.0))
                if unit_cost <= 0:
                    return PluginResult(Outcome.MANUAL, reason=tr('у товара не указана закупка (₽ за 1 шт.) — маржу не проверить'))
                else:
                    cost_hint = unit_cost * max(1, quantity)
                    margin_err = await self._check_margin(db, order, quantity, cost_hint, min_margin_pct)
                    if margin_err:
                        return PluginResult(Outcome.MANUAL, reason=margin_err)
                    else:
                        client = self._client(settings)
            check = await client.validate_invite(invite)
            if check['settings_blocked']:
                await mark_wait(db, self.manifest.id, order.id, quantity)
                return PluginResult(Outcome.WAITING_BUYER, message=say(settings, MSG_SERVER_BLOCKED))
                if not check['valid']:
                    await mark_wait(db, self.manifest.id, order.id, quantity)
                    return PluginResult(Outcome.WAITING_BUYER, message=say(settings, MSG_BAD_INVITE))
                        try:
                            balance = await client.get_balance_if_known()
                        except (BoostSupplierRefused, BoostSupplierUnknown) as e:
                            balance = None
                            logger.warning('[HoldBoost] balance not read before the purchase of %s: %s', order.external_order_id, e)
                        if balance is not None and balance < cost_hint:
                            return await low_balance_result(db, order, low_balance_reason(balance, cost_hint))
                            created = await client.create_boost_order(invite=invite, boosts=total_boosts, months=months, idempotency_key=str(order.id))
                                supplier_id = f"{SUPPLIER_PREFIX}{created['order_id']}"
                                actual_cost = created.get('cost') or cost_hint
                                order.supplier_order_id = supplier_id
                                await db.commit()
                                if created.get('cost') and product is not None:
                                        net_rub = await net_revenue(db, order, quantity)
                                        if over_plan(float(created['cost']), cost_hint, net_rub):
                                            reason = tr('HoldBoost списал {actual} ₽ при плане {plan} ₽ и выручке {net} ₽ (заказ {order})', actual=round(float(created['cost']), 2), plan=round(cost_hint, 2), net=round(net_rub, 2), order=order.external_order_id)
                                            await hold_lot(self._hold, db, self.manifest.id, product, reason, p_settings)
                                return PluginResult(Outcome.PROCESSING, supplier_order_id=supplier_id, cost_rub=actual_cost if actual_cost and actual_cost > 0 else None)
                    except BoostSupplierRefused as e:
                            return PluginResult(Outcome.MANUAL, reason=_safe_reason(str(e), tr('инвайт отклонён HoldBoost')))
                        except BoostSupplierUnknown as e:
                                logger.warning('[HoldBoost] validate-invite skipped on temporary error for %s: %s', order.external_order_id, e)
                                except BoostSupplierRefused as e:
                                        raw_err = str(e)
                                        if is_server_settings_error(raw_err):
                                            return PluginResult(Outcome.MANUAL, reason=tr('на Discord-сервере включены заявки или проверка участников'))
                                            low = is_low_balance_error(raw_err)
                                            why = tr('мало денег на HoldBoost — пополните баланс') if low else _safe_reason(raw_err, tr('HoldBoost отклонил заказ'))
                                            return await manual_result(db, order, why, low)
                                    except BoostSupplierUnknown as e:
                                            return PluginResult(Outcome.MANUAL, reason=str(e), uncertain=True)
    async def on_order(self, db: AsyncSession, order: Order, product: Product, ctx: OrderContext) -> PluginResult:
        if order.supplier_order_id and str(order.supplier_order_id).startswith(SUPPLIER_PREFIX):
            return PluginResult(Outcome.PROCESSING, supplier_order_id=order.supplier_order_id)
        else:
            _, _, err = self._validate_order_params(order, ctx.product_settings, ctx.quantity)
            if err:
                return PluginResult(Outcome.MANUAL, reason=err)
            else:
                invite = _invite_from_ctx(ctx.options, ctx.details)
                if not invite:
                    await mark_wait(db, self.manifest.id, order.id, ctx.quantity)
                    return PluginResult(Outcome.WAITING_BUYER, message=say(ctx.settings, MSG_ASK))
                else:
                    return await self._submit_boost(db, order, ctx.settings, ctx.product_settings, ctx.quantity, invite, product)
    async def on_buyer_message(self, db: AsyncSession, ctx: MessageContext) -> Optional[PluginResult]:
        # irreducible cflow, using cdg fallback
        # ***<module>.DiscordBoostsPlugin.on_buyer_message: Failure: Compilation Error
        text = (ctx.text or '').strip()
        if text.lower() == '!статус':
            sid = str(ctx.order.supplier_order_id or '')
            if not sid.startswith(SUPPLIER_PREFIX):
                return PluginResult(Outcome.REPLY, message=say(ctx.settings, MSG_NOT_SENT))
        else:
            if ctx.order.status in [OrderStatus.COMPLETED.value, OrderStatus.DELIVERED.value, OrderStatus.REFUNDED.value, OrderStatus.REQUIRES_MANUAL.value]:
                return
            else:
                quantity = await waiting_quantity(db, self.manifest.id, ctx.order.id)
                if quantity is None and ctx.order.status != OrderStatus.WAITING_BUYER_INPUT.value:
                    return
                else:
                    invite = extract_discord_invite(text)
                    if not invite:
                        if 'http' in text.lower() or 'discord' in text.lower():
                            return PluginResult(Outcome.WAITING_BUYER, message=say(ctx.settings, MSG_BAD_INVITE))
                        else:
                            return None
                    else:
                        await close_wait(db, self.manifest.id, ctx.order.id)
                        return await self._submit_boost(db, ctx.order, ctx.settings, ctx.product_settings, quantity or 1, invite, ctx.product)
            st = await self._client(ctx.settings).get_boost_status(sid[len(SUPPLIER_PREFIX):])
                total = int(st.get('boosts_total') or 0)
                label = f"{st['status']} ({int(st.get('boosts_done') or 0)}/{total})" if total > 0 else st['status']
                return PluginResult(Outcome.REPLY, message=say(ctx.settings, MSG_STATUS, status=label))
                except (BoostSupplierRefused, BoostSupplierUnknown) as e:
                        logger.warning('[HoldBoost] !status error for %s: %s', ctx.order.external_order_id, e)
                        return PluginResult(Outcome.REPLY, message=say(ctx.settings, MSG_STATUS_ERR))
    async def check_progress(self, db: AsyncSession, order: Order, product: Product, settings: Dict[str, Any]) -> Optional[PluginResult]:
        # irreducible cflow, using cdg fallback
        # ***<module>.DiscordBoostsPlugin.check_progress: Failure: Compilation Error
        sid = str(order.supplier_order_id or '')
        if not sid.startswith(SUPPLIER_PREFIX):
            return PluginResult(Outcome.MANUAL, reason=tr('нет ID заказа поставщика бустов'))
            st = await self._client(settings).get_boost_status(sid[len(SUPPLIER_PREFIX):])
                status = st['status']
                done = int(st.get('boosts_done') or 0)
                if status == 'completed':
                    return PluginResult(Outcome.DELIVERED, message=say(settings, MSG_DONE))
                else:
                    if status == 'canceled':
                        reason = _safe_reason(str(st.get('error') or ''), tr('поставщик отменил заказ бустов'))
                        if done > 0:
                            return PluginResult(Outcome.MANUAL, reason=reason, uncertain=True)
                        else:
                            return PluginResult(Outcome.REFUND, reason=reason)
                    else:
                        if status == 'partial':
                            prev = _read_partial_state(order)
                            now_ts = datetime.now(timezone.utc).timestamp()
                            if not prev or done > int(prev.get('last_done', (-1))):
                                await _write_partial_state(db, order, now_ts, done)
                                return
                            else:
                                if now_ts - float(prev.get('partial_since') or now_ts) >= PARTIAL_SETTLE_SECONDS:
                                    return PluginResult(Outcome.MANUAL, reason=tr('поставщик выполнил заказ бустов частично'), uncertain=True)
                                else:
                                    return None
                        else:
                            if await is_stuck(db, self.manifest.id, order):
                                return PluginResult(Outcome.MANUAL, reason=stuck_reason('HoldBoost', str(status)), uncertain=True)
                except (BoostSupplierDown, BoostSupplierUnknown) as e:
                        logger.warning('[HoldBoost] status temporary error for %s: %s', order.external_order_id, e)
                        if await is_stuck(db, self.manifest.id, order):
                            return PluginResult(Outcome.MANUAL, reason=stuck_reason('HoldBoost', str(e)[:150]), uncertain=True)
                    except BoostSupplierRefused as e:
                            logger.warning('[HoldBoost] status refused for %s: %s', order.external_order_id, e)
                            return PluginResult(Outcome.MANUAL, reason=_safe_reason(str(e), tr('HoldBoost отклонил запрос статуса')))
    async def availability(self, db: AsyncSession, product: Product, settings: Dict[str, Any]) -> Optional[int]:
        if await is_held(self._hold, db, self.manifest.id, product):
            return 0
        else:
            min_balance = _parse_float(settings.get('min_balance_rub'), DEFAULT_MIN_BALANCE_RUB)
            cfg = _product_cfg(product)
            needed_boosts = _parse_int(cfg.get('boost_count'), 0)
            if min_balance <= 0 and needed_boosts <= 0:
                return
            else:
                now_ts = datetime.now(timezone.utc).timestamp()
                key_hash = self._key_hash(settings)
                cache = self._avail_cache
                cached_ok = False
                balance = 0.0
                stock = None
                if cache is not None and cache[0] == key_hash:
                        ttl = MIN_BALANCE_CACHE_SECONDS if cache[2] else AVAIL_FAIL_CACHE_SECONDS
                        if now_ts - cache[1] < ttl:
                            if not cache[2]:
                                return
                            else:
                                cached_ok = True
                                balance, stock = (cache[3], cache[4])
                need_balance = not cached_ok
                need_stock = needed_boosts > 0 and stock is None
                if need_balance or need_stock:
                    client = self._client(settings)
                    try:
                        if need_balance:
                            bal = await client.get_balance()
                            balance = _parse_float(bal.get('balance'), 0.0)
                        if need_stock:
                            stock = await client.get_stock()
                    except Exception:
                        logger.warning('[HoldBoost] availability check failed', exc_info=True)
                        self._avail_cache = (key_hash, now_ts, False, 0.0, None)
                        return
                    self._avail_cache = (key_hash, now_ts, True, balance, stock)
                if min_balance > 0 and balance < min_balance:
                    return 0
                else:
                    if needed_boosts > 0 and (stock or {}).get(stock_key_for_term(cfg.get('months')), 0) < needed_boosts:
                        return 0
                    else:
                        return None
    async def check_settings(self, settings: Dict[str, Any]) -> str:
        # irreducible cflow, using cdg fallback
        # ***<module>.DiscordBoostsPlugin.check_settings: Failure: Compilation Error
        if is_negative_margin_setting(settings.get('min_margin_pct')):
            return tr('Поле «{key}» не может быть отрицательным', key='min_margin_pct')
            await self._client(settings).get_balance()
                return ''
                except (BoostSupplierRefused, BoostSupplierUnknown, ValueError) as e:
                        return str(e)