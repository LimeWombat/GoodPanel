# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/plugins/steam_rent.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from __future__ import annotations
import time
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession
from app.connectors.steam_rent_auth import server_time_offset
from app.core.i18n import tr
from app.models.order import Order, OrderStatus
from app.models.product import Product
from app.models.rent import RentAccount, RentExtension, RentSession, RentSessionStatus
from app.plugins import steam_rent_texts as T
from app.plugins.messages import say
from app.plugins.seller import MessageContext, OrderContext, Outcome, PluginResult, SellerPlugin
from app.plugins.steam_guard_totp import generate_steam_guard_code
from app.plugins.steam_rent_manifest import MANIFEST
from app.plugins.steam_rent_periods import CMD_CODE, CMD_EXTEND, CMD_STOCK, CMD_TIME, flag, parse_hours
from app.plugins.steam_rent_texts import left_text
from app.services import steam_rent_store as store
MSK = timezone(timedelta(hours=3))
DEFAULT_MAX_CODES_PER_RENT = 15
def number(value: Any, default: float=0.0) -> float:
    try:
        if str(value or '').strip():
            return float(str(value).replace(',', '.'))
        else:
            return default
    except ValueError:
        return default
def msk(ts: datetime) -> str:
    return store.aware(ts).astimezone(MSK).strftime('%d.%m %H:%M')
def _hours_from_options(options: List[Dict[str, Any]]) -> Optional[int]:
    for opt in options or []:
        for key in ['value', 'user_data', 'variant']:
            hours = parse_hours(str(opt.get(key) or ''))
            if hours:
                return hours
class SteamRentPlugin(SellerPlugin):
    manifest = MANIFEST
    @staticmethod
    def _delivery_text(account: RentAccount, session: RentSession, settings: Dict[str, Any]) -> str:
        login, password = store.credentials(account)
        default = T.MSG_INSTR_AUTO if account.mafile_encrypted else T.MSG_INSTR
        instructions = str(settings.get('instructions') or '').strip() or say(settings, default)
        head = say(settings, T.MSG_HEAD, title=account.title or login)
        if account.games:
            head += f' · {account.games}'
        cmds = say(settings, T.MSG_CMDS_AUTO if account.mafile_encrypted else T.MSG_CMDS)
        return '\n'.join([head, say(settings, T.MSG_LOGIN, login=login), say(settings, T.MSG_PASSWORD, password=password), say(settings, T.MSG_TIME, hours=session.hours, end=msk(session.ends_at)), '', instructions, '', cmds])
    @staticmethod
    def _extension_text(session: RentSession, hours: int, settings: Dict[str, Any]) -> str:
        return say(settings, T.MSG_EXTENDED, hours=hours, end=msk(session.ends_at))
    async def _extend(self, db: AsyncSession, order: Order, running: RentSession, hours: int, now: datetime, settings: Dict[str, Any]) -> Optional[PluginResult]:
        # ***<module>.SteamRentPlugin._extend: Failure: Different bytecode
        old_end = running.ends_at
        res = await db.execute(update(RentSession).where(RentSession.id == running.id, RentSession.status == RentSessionStatus.ACTIVE.value, RentSession.ends_at == old_end).values(ends_at=store.aware(old_end) + timedelta(hours=hours), hours=RentSession.hours + hours + RentSession.revenue_rub + float(order.total_price or 0.0), warned_at=None, updated_at=now).execution_options(synchronize_session=False))
        if getattr(res, 'rowcount', 0) != 1:
            await db.rollback()
            return
        else:
            db.add(RentExtension(session_id=running.id, order_id=order.id, hours=hours, created_at=now))
            await db.commit()
            await db.refresh(running)
            return PluginResult(Outcome.DELIVERED, message=self._extension_text(running, hours, settings))
    async def on_order(self, db: AsyncSession, order: Order, product: Product, ctx: OrderContext) -> PluginResult:
        known = await store.session_of_order(db, order.id)
        if known is not None:
            if order.status == OrderStatus.REFUNDED.value or known.status != RentSessionStatus.ACTIVE.value or store.aware(known.ends_at) <= store.utcnow():
                return PluginResult(Outcome.MANUAL, reason=tr('аренда по этому заказу уже закончилась или заказ возвращён — доступ повторно не выдаётся'))
            else:
                ext = await store.extension_of_order(db, order.id)
                if ext is not None:
                    return PluginResult(Outcome.DELIVERED, message=self._extension_text(known, ext.hours, ctx.settings))
                else:
                    account = await db.get(RentAccount, known.account_id) if known.account_id is not None else None
                    if account is None:
                        return PluginResult(Outcome.MANUAL, reason=tr('аккаунт аренды по заказу удалён'))
                    else:
                        return PluginResult(Outcome.DELIVERED, message=self._delivery_text(account, known, ctx.settings))
        else:
            per_unit = _hours_from_options(ctx.options) or int(number(ctx.product_settings.get('hours')))
            if per_unit <= 0:
                return PluginResult(Outcome.MANUAL, reason=tr('у товара не указан срок аренды (часов за 1 шт.)'))
            else:
                hours = per_unit * max(1, ctx.quantity)
                now = store.utcnow()
                buyer = store.buyer_key(order)
                market = (ctx.marketplace or order.marketplace or '').lower()
                if flag(ctx.settings.get('allow_extend')):
                    running = await store.running_rent_of(db, product.id, market, buyer, now)
                    if running is not None:
                        extended = await self._extend(db, order, running, hours, now, ctx.settings)
                        if extended is not None:
                            return extended
                account = await store.reserve(db, product.id)
                if account is None:
                    await db.rollback()
                    if flag(ctx.settings.get('no_free_refund')):
                        return PluginResult(Outcome.REFUND, message=say(ctx.settings, T.MSG_NONE_REFUND), reason=tr('нет свободных аккаунтов для аренды'))
                    else:
                        return PluginResult(Outcome.MANUAL, message=say(ctx.settings, T.MSG_NONE_WAIT), reason=tr('нет свободных аккаунтов для аренды — выдайте, когда освободится, или верните деньги'))
                else:
                    session = RentSession(account_id=account.id, product_id=product.id, order_id=order.id, marketplace=market, buyer=buyer, starts_at=now, ends_at=now + timedelta(hours=hours), hours=hours, revenue_rub=float(order.total_price or 0.0), status=RentSessionStatus.ACTIVE.value)
                    db.add(session)
                    await db.commit()
                    pids = (await store.products_of(db, [account.id])).get(account.id) or [product.id]
                    store.sync_lots(pids)
                    return PluginResult(Outcome.DELIVERED, message=self._delivery_text(account, session, ctx.settings))
    async def _handle_guard_code(self, db: AsyncSession, ctx: MessageContext) -> PluginResult:
        if ctx.order.status == OrderStatus.REFUNDED.value:
            return PluginResult(Outcome.REPLY, message=say(ctx.settings, T.MSG_CODE_OVER))
        else:
            session = await store.session_of_order(db, ctx.order.id)
            if session is None:
                return PluginResult(Outcome.REPLY, message=say(ctx.settings, T.MSG_NO_RENT))
            else:
                now = store.utcnow()
                if session.status != RentSessionStatus.ACTIVE.value or store.aware(session.ends_at) <= now:
                    return PluginResult(Outcome.REPLY, message=say(ctx.settings, T.MSG_CODE_OVER))
                else:
                    account = await db.get(RentAccount, session.account_id) if session.account_id is not None else None
                    mafile = store.mafile_of(account) if account is not None else None
                    if mafile is None:
                        return PluginResult(Outcome.REPLY, message=say(ctx.settings, T.MSG_NO_MAFILE))
                    else:
                        offset = await server_time_offset(store.proxy_of(account) if account is not None else None)
                        code = generate_steam_guard_code(mafile['shared_secret'], int(time.time()) + offset)
                        if code == 'ERROR':
                            return PluginResult(Outcome.REPLY, message=say(ctx.settings, T.MSG_CODE_ERROR))
                        else:
                            raw_limit = ctx.settings.get('max_codes_per_rent')
                            max_codes = DEFAULT_MAX_CODES_PER_RENT if raw_limit in (None, '') else max(0, int(number(raw_limit)))
                            cond = [RentSession.id == session.id, RentSession.status == RentSessionStatus.ACTIVE.value]
                            if max_codes > 0:
                                cond.append(RentSession.guard_codes_issued < max_codes)
                            res = await db.execute(update(RentSession).where(*cond).values(guard_codes_issued=RentSession.guard_codes_issued + 1, updated_at=now).execution_options(synchronize_session=False))
                            if getattr(res, 'rowcount', 0) != 1:
                                await db.rollback()
                                await db.refresh(session)
                                if session.status != RentSessionStatus.ACTIVE.value or store.aware(session.ends_at) <= now:
                                    return PluginResult(Outcome.REPLY, message=say(ctx.settings, T.MSG_CODE_OVER))
                                else:
                                    return PluginResult(Outcome.REPLY, message=say(ctx.settings, T.MSG_CODE_LIMIT, limit=max_codes))
                            else:
                                await db.commit()
                                return PluginResult(Outcome.REPLY, message=say(ctx.settings, T.MSG_CODE, code=code))
    async def on_buyer_message(self, db: AsyncSession, ctx: MessageContext) -> Optional[PluginResult]:
        words = ctx.text.strip().lower().split()
        command = words[0] if words else ''
        if command == CMD_CODE:
            return await self._handle_guard_code(db, ctx)
        else:
            if command == CMD_STOCK:
                free = await store.free_count(db, ctx.product.id)
                return PluginResult(Outcome.REPLY, message=say(ctx.settings, T.MSG_STOCK, count=free))
            else:
                if command == CMD_EXTEND:
                    if flag(ctx.settings.get('allow_extend')):
                        msg = say(ctx.settings, T.MSG_EXTEND_HOW)
                    else:
                        msg = say(ctx.settings, T.MSG_EXTEND_OFF)
                    return PluginResult(Outcome.REPLY, message=msg)
                else:
                    if command == CMD_TIME:
                        session = await store.session_of_order(db, ctx.order.id)
                        if session is None:
                            return PluginResult(Outcome.REPLY, message=say(ctx.settings, T.MSG_NO_RENT))
                        else:
                            now = store.utcnow()
                            if session.status != RentSessionStatus.ACTIVE.value or store.aware(session.ends_at) <= now:
                                msg = say(ctx.settings, T.MSG_TIME_OVER, end=msk(session.ended_at or session.ends_at))
                            else:
                                msg = say(ctx.settings, T.MSG_TIME_LEFT, left=left_text(session.ends_at, now), end=msk(session.ends_at))
                            return PluginResult(Outcome.REPLY, message=msg)
    async def availability(self, db: AsyncSession, product: Product, settings: Dict[str, Any]) -> Optional[int]:
        return await store.free_count(db, product.id)