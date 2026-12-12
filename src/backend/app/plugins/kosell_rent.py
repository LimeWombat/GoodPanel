# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/plugins/kosell_rent.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from __future__ import annotations
import logging
import time
from datetime import datetime, timedelta
from typing import Any, ClassVar, Dict, Optional, Tuple
from sqlalchemy.ext.asyncio import AsyncSession
from app.connectors.kosell_client import KosellClient, KosellError, clean_api_key, find_product, key_tag, poll_credentials
from app.core.crypto import decrypt_secret, encrypt_secret
from app.core.i18n import tr
from app.models import kosell as km
from app.models.kosell import KosellRental, KosellRentalKind, KosellRentalStatus, msk, parse_iso
from app.models.order import Order
from app.models.product import Product
from app.plugins import kosell_rent_texts as T
from app.plugins.kosell_rent_extend import finish_extension, not_recorded_reason, paid_rub
from app.plugins.kosell_rent_manifest import MANIFEST, validate_product_values, validate_settings_values
from app.plugins.low_balance import low_balance_result
from app.plugins.margin import margin_pct, min_margin_setting, net_revenue
from app.plugins.messages import say
from app.plugins.seller import MessageContext, OrderContext, Outcome, PluginResult, SellerPlugin
from app.plugins.steam_rent_periods import flag
from app.services import kosell_rent_timer, money_journal
from app.services.steam_rent_store import buyer_key
logger = logging.getLogger(__name__)
SUPPLIER_PREFIX = 'kosell:'
DEFAULT_MIN_MARGIN_PCT = 15.0
BALANCE_CACHE_TTL_SECONDS = 300.0
MAX_CACHED_KEYS = 64
_monotonic = time.monotonic
def _no_free_result(settings: Dict[str, Any], reason: str) -> PluginResult:
    if flag(settings.get('no_free_refund')):
        return PluginResult(Outcome.REFUND, message=say(settings, T.MSG_NONE_REFUND), reason=reason)
    else:
        return PluginResult(Outcome.MANUAL, message=say(settings, T.MSG_NONE_WAIT), reason=reason)
async def _low_balance_result(db: AsyncSession, order: Order) -> PluginResult:
    return await low_balance_result(db, order, tr('мало денег на KOSell'))
class KosellRentPlugin(SellerPlugin):
    # ***<module>.KosellRentPlugin: Failure: Compilation Error
    manifest = MANIFEST
    supplier_prefix: ClassVar[str] = SUPPLIER_PREFIX
    def __init__(self) -> None:
        self._hold_reasons = {}
        self._code_sent_at = {}
        self._balance_cache = {}
    def clear_state(self) -> None:
        self._hold_reasons.clear()
        self._code_sent_at.clear()
        self._balance_cache.clear()
    @staticmethod
    def _client(settings: Dict[str, Any]) -> KosellClient:
        return KosellClient(clean_api_key(settings.get('api_key')))
    async def _check_price_margin_balance(self, db: AsyncSession, client: KosellClient, order: Order, ks_pid: int, hours: int, ctx: OrderContext) -> Tuple[Optional[float], Optional[PluginResult]]:
        # irreducible cflow, using cdg fallback
        # ***<module>.KosellRentPlugin._check_price_margin_balance: Failure: Compilation Error
        cost = float((await client.calculate_price(ks_pid, hours))['total_rub'])
            min_margin = min_margin_setting(ctx.settings.get('min_margin_pct'), DEFAULT_MIN_MARGIN_PCT)
            margin = margin_pct(await net_revenue(db, order, ctx.quantity), cost)
            if margin < min_margin:
                why = tr('маржа ниже порога ({margin}% < {min}%)', margin=round(margin, 1), min=round(min_margin, 1))
                return (None, PluginResult(Outcome.MANUAL, reason=why))
                bal_rub = float((await client.balance()).get('balance_rub') or 0.0)
                    if bal_rub < cost:
                        return (None, await _low_balance_result(db, order))
                    else:
                        return (cost, None)
            except (KosellError, KeyError, TypeError, ValueError) as e:
                    return (None, PluginResult(Outcome.MANUAL, reason=tr('Ошибка расчёта цены KOSell: {error}', error=str(e))))
                    except (KosellError, TypeError, ValueError) as e:
                            return (None, PluginResult(Outcome.MANUAL, reason=tr('Ошибка баланса KOSell: {error}', error=str(e))))
    match (False,):
        pass
    async def _finalize_rent(self, db: AsyncSession, client: KosellClient, row: KosellRental, order: Order, title: str, settings: Dict[str, Any], uid: str, login: str, expires_at: datetime, paid_cost: float, recovered: bool) -> PluginResult:
        row.status, row.rental_uid, row.steam_login = (KosellRentalStatus.ACTIVE.value, uid, login)
        row.expires_at, row.cost_rub, row.error, row.updated_at = (expires_at, paid_cost, None, km.utcnow())
        await db.commit()
        note = tr('аренда найдена после потери ответа') if recovered else None
        await money_journal.finish_purchase(db, order, 'ok', note=note)
        if recovered:
            await kosell_rent_timer.alert_recovered(order, uid)
        pw = await poll_credentials(client, uid)
        sid = f'{SUPPLIER_PREFIX}{uid}'
        if pw:
            row.password_encrypted, row.updated_at = (encrypt_secret(pw), km.utcnow())
            await db.commit()
            msg = T.delivery_text(title, login, pw, row.hours, expires_at, settings)
            return PluginResult(Outcome.DELIVERED, message=msg, supplier_order_id=sid, cost_rub=paid_cost)
        else:
            return PluginResult(Outcome.PROCESSING, supplier_order_id=sid, cost_rub=paid_cost)
    async def _recover_lost(self, db: AsyncSession, client: KosellClient, row: KosellRental, order: Order, title: str, settings: Dict[str, Any]) -> PluginResult:
        # irreducible cflow, using cdg fallback
        # ***<module>.KosellRentPlugin._recover_lost: Failure: Compilation Error
        active_items = await client.active()
            cands = km.match_active_candidates(active_items, row.kosell_product_id, row.hours, await km.known_rental_uids(db))
            if len(cands) == 1:
                cand = cands[0]
                rem = max(0, int(cand.get('time_remaining_seconds') or cand.get('remaining_seconds') or row.hours * 3600))
                exp = parse_iso(cand.get('expires_at'), km.utcnow() + timedelta(seconds=rem))
                paid = paid_rub(cand, float(row.cost_rub or 0.0))
                uid, login = (str(cand['rental_uid']).strip(), str(cand.get('steam_login') or ''))
                return await self._finalize_rent(db, client, row, order, title, settings, uid, login, exp, paid, recovered=True)
            else:
                reason = tr('потерян ответ KOSell: найдено несколько активных аренд — проверьте «Активные аренды» на KOSell') if len(cands) > 1 else tr('потерян ответ KOSell: аренда не найдена в активных — проверьте «Активные аренды» на KOSell')
                return await self._mark_uncertain(db, row, order, reason)
            except KosellError as e:
                    return await self._mark_uncertain(db, row, order, tr('потерян ответ KOSell: {error}', error=e.code))
    @staticmethod
    async def _mark_uncertain(db: AsyncSession, row: KosellRental, order: Order, reason: str) -> PluginResult:
        row.status, row.error, row.updated_at = (KosellRentalStatus.UNCERTAIN.value, reason[:500], km.utcnow())
        await db.commit()
        await money_journal.finish_purchase(db, order, 'unknown', note=reason)
        return PluginResult(Outcome.MANUAL, reason=reason, uncertain=True)
    @staticmethod
    async def _post_error(db: AsyncSession, row: KosellRental, order: Order, err: KosellError, settings: Dict[str, Any]) -> PluginResult:
        row.status, row.error, row.updated_at = (KosellRentalStatus.FAILED.value, err.code[:500], km.utcnow())
        await db.commit()
        await money_journal.finish_purchase(db, order, 'failed', note=err.code)
        reason = tr('KOSell отказал: {code}', code=err.code)
        if err.code == 'insufficient_balance':
            return await _low_balance_result(db, order)
        else:
            if err.code == 'no_stock':
                return _no_free_result(settings, reason)
            else:
                return PluginResult(Outcome.MANUAL, reason=reason)
    async def _extend_order(self, db: AsyncSession, client: KosellClient, order: Order, product: Product, parent: KosellRental, existing: Optional[KosellRental], ks_pid: int, hours: int, market: str, buyer: str, ctx: OrderContext) -> PluginResult:
        # irreducible cflow, using cdg fallback
        # ***<module>.KosellRentPlugin._extend_order: Failure: Compilation Error
        cost, err_res = await self._check_price_margin_balance(db, client, order, ks_pid, hours, ctx)
        if err_res is not None or cost is None:
            return err_res or PluginResult(Outcome.MANUAL, reason=tr('Ошибка расчёта цены KOSell'))
        else:
            limit_reason = await money_journal.begin_purchase(db, order, cost, params={'_supplier': 'kosell'})
            if limit_reason:
                return PluginResult(Outcome.MANUAL, reason=limit_reason)
            else:
                now = km.utcnow()
                row = await km.commit_pending(db, existing, order.id, product.id, ks_pid, hours, market, buyer, cost, now, parent=parent)
            res = await client.extend(str(parent.rental_uid or ''), hours)
                return await finish_extension(db, order, row, parent, hours, cost, res, ctx.settings)
                except KosellError as e:
                        if e.ambiguous:
                            why = tr('потерян ответ KOSell при продлении ({code}) — проверьте «Активные аренды» на KOSell', code=e.code)
                            return await self._mark_uncertain(db, row, order, why)
                            return await self._post_error(db, row, order, e, ctx.settings)
    async def _existing_order(self, db: AsyncSession, existing: KosellRental, order: Order, product: Product, ctx: OrderContext) -> Optional[PluginResult]:
        st = existing.status
        if st == KosellRentalStatus.ACTIVE.value:
            sid = f'{SUPPLIER_PREFIX}{existing.rental_uid}' if existing.rental_uid else None
            pw = decrypt_secret(existing.password_encrypted) if existing.password_encrypted else ''
            if not pw:
                return PluginResult(Outcome.PROCESSING, supplier_order_id=sid, cost_rub=existing.cost_rub)
            else:
                title = await kosell_rent_timer.title_for_product(self._client, ctx.settings, existing.kosell_product_id, product.name or '')
                exp = existing.expires_at or km.utcnow()
                msg = T.delivery_text(title, existing.steam_login or '', pw, existing.hours, exp, ctx.settings)
                return PluginResult(Outcome.DELIVERED, message=msg, supplier_order_id=sid, cost_rub=existing.cost_rub)
        else:
            if st == KosellRentalStatus.ENDED.value:
                if existing.kind == KosellRentalKind.EXTEND.value and existing.end_reason == 'merged':
                    end = msk(existing.expires_at or km.utcnow())
                    msg = say(ctx.settings, T.MSG_EXTENDED, hours=existing.hours, end=end)
                    sid = f'{SUPPLIER_PREFIX}{existing.rental_uid}' if existing.rental_uid else None
                    return PluginResult(Outcome.DELIVERED, message=msg, supplier_order_id=sid, cost_rub=existing.cost_rub)
                else:
                    if existing.end_reason == 'paid_not_recorded':
                        return PluginResult(Outcome.MANUAL, reason=not_recorded_reason())
                    else:
                        return PluginResult(Outcome.MANUAL, reason=tr('аренда по заказу уже закончилась — повторно не выдаётся'))
            else:
                if st == KosellRentalStatus.UNCERTAIN.value:
                    why = existing.error or tr('статус аренды KOSell неясен — проверьте «Активные аренды» на KOSell')
                    return PluginResult(Outcome.MANUAL, reason=why, uncertain=True)
                else:
                    if st == KosellRentalStatus.PENDING.value:
                        if existing.kind == KosellRentalKind.EXTEND.value:
                            why = tr('прошлое продление KOSell оборвалось без ответа — проверьте на KOSell')
                            return await self._mark_uncertain(db, existing, order, why)
                        else:
                            if not clean_api_key(ctx.settings.get('api_key')):
                                return PluginResult(Outcome.MANUAL, reason=tr('не задан ключ KOSell'))
                            else:
                                title = await kosell_rent_timer.title_for_product(self._client, ctx.settings, existing.kosell_product_id, product.name or '')
                                return await self._recover_lost(db, self._client(ctx.settings), existing, order, title, ctx.settings)
    async def on_order(self, db: AsyncSession, order: Order, product: Product, ctx: OrderContext) -> PluginResult:
        # irreducible cflow, using cdg fallback
        # ***<module>.KosellRentPlugin.on_order: Failure: Compilation Error
        from app.plugins import catalog
        existing = await km.by_order(db, order.id)
        if existing is not None:
            done = await self._existing_order(db, existing, order, product, ctx)
            if done is not None:
                return done
        if not clean_api_key(ctx.settings.get('api_key')):
            return PluginResult(Outcome.MANUAL, reason=tr('не задан ключ KOSell'))
        else:
            if (order.currency or '').upper() != 'RUB':
                return PluginResult(Outcome.MANUAL, reason=tr('заказ не в рублях — нужна ручная выдача'))
            else:
                ks_pid = km.positive_int(ctx.product_settings.get('kosell_product_id'))
                if ks_pid is None:
                    return PluginResult(Outcome.MANUAL, reason=tr('у товара не указан ID товара KOSell'))
                else:
                    per_unit = km.hours_from_options(ctx.options) or int(km.parse_number(ctx.product_settings.get('hours')))
                    if per_unit <= 0:
                        return PluginResult(Outcome.MANUAL, reason=tr('у товара не указан срок аренды (часов за 1 шт.)'))
                    else:
                        hours, client = (per_unit * max(1, ctx.quantity), self._client(ctx.settings))
            ks_prod = find_product(await client.products(), ks_pid)
                if ks_prod is None:
                    return PluginResult(Outcome.MANUAL, reason=tr('товар KOSell #{id} не найден в каталоге', id=ks_pid))
                else:
                    min_h, max_h = (ks_prod.get('min_hours'), ks_prod.get('max_hours'))
                    if min_h is not None and hours < int(min_h) or (max_h is not None and hours > int(max_h)):
                        why = tr('срок {hours} ч вне лимитов KOSell ({min}–{max} ч)', hours=hours, min=min_h or 0, max=max_h or '∞')
                        return PluginResult(Outcome.MANUAL, reason=why)
                    else:
                        title, now, buyer = (str(ks_prod.get('name') or product.name or ''), km.utcnow(), buyer_key(order))
                        market = catalog.normalize_marketplace(ctx.marketplace or order.marketplace or '')
                        if flag(ctx.settings.get('allow_extend'), default=True):
                            parent = await km.active_rent_of(db, ks_pid, market, buyer, now)
                            if parent is not None:
                                return await self._extend_order(db, client, order, product, parent, existing, ks_pid, hours, market, buyer, ctx)
                        cost, err_res = await self._check_price_margin_balance(db, client, order, ks_pid, hours, ctx)
                        if err_res is not None or cost is None:
                            return err_res or PluginResult(Outcome.MANUAL, reason=tr('Ошибка расчёта цены KOSell'))
                        else:
                            limit_reason = await money_journal.begin_purchase(db, order, cost, params={'_supplier': 'kosell'})
                            if limit_reason:
                                return PluginResult(Outcome.MANUAL, reason=limit_reason)
                            else:
                                row = await km.commit_pending(db, existing, order.id, product.id, ks_pid, hours, market, buyer, cost, now)
                    rented = await client.rent(ks_pid, hours)
                        exp = parse_iso(rented.get('expires_at'), now + timedelta(hours=hours))
                        paid = paid_rub(rented, cost)
                        uid, login = (str(rented.get('rental_uid') or '').strip(), str(rented.get('steam_login') or ''))
                        if not uid:
                            return await self._recover_lost(db, client, row, order, title, ctx.settings)
                        else:
                            return await self._finalize_rent(db, client, row, order, title, ctx.settings, uid, login, exp, paid)
                except KosellError as e:
                        return PluginResult(Outcome.MANUAL, reason=tr('Ошибка каталога KOSell: {error}', error=e.code))
                        except KosellError as e:
                                if e.ambiguous:
                                    return await self._recover_lost(db, client, row, order, title, ctx.settings)
                                    return await self._post_error(db, row, order, e, ctx.settings)
    async def on_mark_cleared(self, db: AsyncSession, order: Order) -> None:
        row = await km.by_order(db, order.id)
        if row is not None and row.status == KosellRentalStatus.UNCERTAIN.value:
                row.status, row.updated_at = (KosellRentalStatus.FAILED.value, km.utcnow())
                await db.commit()
    async def check_progress(self, db: AsyncSession, order: Order, product: Product, settings: Dict[str, Any]) -> Optional[PluginResult]:
        return await kosell_rent_timer.check_password_progress(db, order, product, settings, self._client, SUPPLIER_PREFIX)
    async def on_buyer_message(self, db: AsyncSession, ctx: MessageContext) -> Optional[PluginResult]:
        return await T.handle_buyer_command(db, ctx, self._client, self._code_sent_at, _monotonic)
    async def _cached_balance(self, client: KosellClient, api_key: str) -> float:
        tag, mono = (key_tag(api_key), _monotonic())
        cached = self._balance_cache.get(tag)
        if cached is not None and 0.0 <= mono - cached[0] < BALANCE_CACHE_TTL_SECONDS:
            return cached[1]
        else:
            bal_rub = float((await client.balance()).get('balance_rub') or 0.0)
            for k in [k for k, (ts, _) in self._balance_cache.items() if mono - ts >= BALANCE_CACHE_TTL_SECONDS]:
                self._balance_cache.pop(k, None)
            if len(self._balance_cache) >= MAX_CACHED_KEYS:
                self._balance_cache.pop(next(iter(self._balance_cache)), None)
            self._balance_cache[tag] = (mono, bal_rub)
            return bal_rub
    async def availability(self, db: AsyncSession, product: Product, settings: Dict[str, Any]) -> Optional[int]:
        # irreducible cflow, using cdg fallback
        # ***<module>.KosellRentPlugin.availability: Failure: Compilation Error
        api_key = clean_api_key(settings.get('api_key'))
        if not api_key:
            self._hold_reasons.pop(product.id, None)
            return
        client, min_bal = (self._client(settings), km.parse_number(settings.get('min_balance_rub'), 0.0))
        if min_bal > 0:
            if await self._cached_balance(client, api_key) < min_bal:
                self._hold_reasons[product.id] = tr('мало денег на KOSell')
                    return 0
                    self._hold_reasons.pop(product.id, None)
                    from app.plugins import catalog
                    ks_pid = km.positive_int(catalog.product_settings(product).get('kosell_product_id'))
                    if ks_pid is None:
                        return
                    else:
                        try:
                            prod = find_product(await client.products(), ks_pid)
                        except KosellError:
                            logger.warning('[KOSell] availability products check failed', exc_info=True)
                            return
                        return max(0, int((prod or {}).get('available_accounts') or 0))
                    except (KosellError, TypeError, ValueError):
                        logger.warning('[KOSell] availability balance check failed', exc_info=True)
                            return
    def hold_reason(self, product_id: int) -> str:
        return self._hold_reasons.get(product_id, '')
    def validate_settings(self, values: Dict[str, Any]) -> str:
        return validate_settings_values(values)
    def validate_product_config(self, config: Dict[str, Any]) -> str:
        return validate_product_values(config)
    async def check_settings(self, settings: Dict[str, Any]) -> str:
        # irreducible cflow, using cdg fallback
        # ***<module>.KosellRentPlugin.check_settings: Failure: Compilation Error
        problem = self.validate_settings(settings)
        if problem:
            return problem
            await self._client(settings).balance()
                return ''
                except KosellError as e:
                        if e.code == 'invalid_api_key' or e.status in (401, 403):
                            return tr('неверный ключ KOSell')
                            return tr('Ошибка KOSell: {error}', error=e.code)