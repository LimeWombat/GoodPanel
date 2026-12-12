# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/plugins/smm_commands.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from __future__ import annotations
from datetime import datetime, timedelta, timezone
from typing import TYPE_CHECKING, Any, Dict, Mapping, Optional, Tuple
from sqlalchemy import func, or_, update
from sqlalchemy.ext.asyncio import AsyncSession
from app.connectors.smm_panel import SmmPanelRefused, SmmPanelUnknown
from app.core.i18n import tr
from app.models.smm_order import SmmOrder, SmmOrderState
from app.plugins import smm_messages as M
from app.plugins.low_balance import manual_result
from app.plugins.messages import command_is_off, say
from app.plugins.seller import MessageContext, Outcome, PluginResult
from app.plugins.smm_panels import DEFAULT_ALLOWED_DOMAINS, DEFAULT_PANEL, _domain_allowed, _link_from_chat, number, panels_of
if TYPE_CHECKING:
    from app.plugins.smm import SmmPlugin
REFILL_COOLDOWN_HOURS = 24
REFILL_MAX_PER_ORDER = 5
CMD_CHECK, CMD_REFILL = (f'!{chr(1095)}{chr(1077)}{chr(1082)}', f'!{chr(1088)}{chr(1077)}{chr(1092)}{chr(1080)}{chr(1083)}{chr(1083)}')
def _reply(text: str) -> PluginResult:
    return PluginResult(Outcome.REPLY, message=text)
def check_reply(settings: Mapping[str, Any], row: Optional[SmmOrder]) -> PluginResult:
    if row is None:
        return _reply(say(settings, M.MSG_CHECK_NO_ORDER))
    else:
        if row.state == SmmOrderState.WAITING_LINK.value:
            return _reply(say(settings, M.MSG_CHECK_WAITING_LINK))
        else:
            if row.state == SmmOrderState.SUBMITTING.value:
                return _reply(say(settings, M.MSG_CHECK_SUBMITTING))
            else:
                if row.state == SmmOrderState.UNKNOWN.value:
                    return _reply(say(settings, M.MSG_CHECK_UNKNOWN))
                else:
                    if row.state == SmmOrderState.REFUSED.value:
                        return _reply(say(settings, M.MSG_CHECK_REFUSED))
                    else:
                        if row.status == 'completed':
                            return _reply(say(settings, M.MSG_CHECK_COMPLETED))
                        else:
                            if row.status == 'partial':
                                return _reply(say(settings, M.MSG_CHECK_PARTIAL, remains=row.remains or 0))
                            else:
                                if row.status == 'canceled':
                                    if row.settled == 'refunded':
                                        return _reply(say(settings, M.MSG_CHECK_CANCELED_REFUNDED))
                                    else:
                                        return _reply(say(settings, M.MSG_CHECK_CANCELED))
                                else:
                                    words = {'pending': M.MSG_CHECK_PENDING, 'in_progress': M.MSG_CHECK_RUNNING}
                                    text = say(settings, words.get(row.status or '', M.MSG_CHECK_ACCEPTED))
                                    if text and row.remains:
                                            remains = say(settings, M.MSG_CHECK_REMAINS, remains=row.remains)
                                            if remains:
                                                text = f'{text} {remains}'
                                    return _reply(text)
def help_reply(settings: Mapping[str, Any]) -> PluginResult:
    return _reply(say(settings, M.MSG_HELP))
def _refill_wait_reply(settings: Mapping[str, Any], row: SmmOrder, now: datetime) -> Optional[PluginResult]:
    if row.refill_count >= REFILL_MAX_PER_ORDER:
        return _reply(say(settings, M.MSG_REFILL_LIMIT))
    else:
        if row.refilled_at is not None:
            at = row.refilled_at if row.refilled_at.tzinfo else row.refilled_at.replace(tzinfo=timezone.utc)
            wait = timedelta(hours=REFILL_COOLDOWN_HOURS) - (now - at)
            if wait > timedelta(0):
                return _reply(say(settings, M.MSG_REFILL_WAIT, hours=max(1, int(wait.total_seconds() // 3600) + 1)))
        return None
async def _take_slot(db: AsyncSession, row: SmmOrder, now: datetime) -> bool:
    cutoff = now - timedelta(hours=REFILL_COOLDOWN_HOURS)
    result = await db.execute(update(SmmOrder).where(SmmOrder.id == row.id, SmmOrder.refill_count < REFILL_MAX_PER_ORDER, or_(SmmOrder.refilled_at.is_(None), SmmOrder.refilled_at <= cutoff)).values(refill_count=SmmOrder.refill_count + 1, refilled_at=now).execution_options(synchronize_session=False))
    await db.commit()
    await db.refresh(row)
    return bool(getattr(result, 'rowcount', 0))
async def _give_slot_back(db: AsyncSession, row: SmmOrder, taken_at: datetime, previous: Tuple[int, Any]) -> None:
    await db.execute(update(SmmOrder).where(SmmOrder.id == row.id, SmmOrder.refilled_at == taken_at).values(refill_count=func.max(SmmOrder.refill_count - 1, 0), refilled_at=previous[1]).execution_options(synchronize_session=False))
    await db.commit()
    await db.refresh(row)
async def refill_reply(plugin: 'SmmPlugin', db: AsyncSession, ctx: MessageContext, row: Optional[SmmOrder]) -> PluginResult:
    # irreducible cflow, using cdg fallback
    # ***<module>.refill_reply: Failure: Compilation Error
    if row is None or not row.panel_order_id:
        return _reply(say(ctx.settings, M.MSG_REFILL_NOTHING))
    else:
        if row.status != 'completed':
            return _reply(say(ctx.settings, M.MSG_REFILL_NOT_DONE))
        else:
            now = datetime.now(timezone.utc)
            waiting = _refill_wait_reply(ctx.settings, row, now)
            if waiting is not None:
                return waiting
            else:
                panel = panels_of(ctx.settings).get(row.panel or DEFAULT_PANEL)
                if panel is None:
                    return _reply(say(ctx.settings, M.MSG_REFILL_NO_PANEL))
                else:
                    client = plugin.client_of(ctx.settings, panel)
        services = await client.services()
            service = next((s for s in services if s['service'] == row.service_id), None)
            if service is not None and (not service['refill']):
                return _reply(say(ctx.settings, M.MSG_REFILL_UNSUPPORTED))
            else:
                previous = (row.refill_count, row.refilled_at)
                if not await _take_slot(db, row, now):
                    return _refill_wait_reply(ctx.settings, row, now) or _reply(say(ctx.settings, M.MSG_REFILL_ALREADY))
                request_id = await client.refill_request(row.panel_order_id)
                    if request_id is None:
                        await _give_slot_back(db, row, now, previous)
                        return _reply(say(ctx.settings, M.MSG_REFILL_DECLINED))
                    else:
                        return _reply(say(ctx.settings, M.MSG_REFILL_SENT, id=request_id))
            except SmmPanelUnknown:
                return _reply(say(ctx.settings, M.MSG_REFILL_DOWN))
                except SmmPanelRefused as e:
                        return _reply(say(ctx.settings, M.MSG_REFILL_REFUSED, reason=str(e)[:200]))
                    except SmmPanelRefused as e:
                            await _give_slot_back(db, row, now, previous)
                            return _reply(say(ctx.settings, M.MSG_REFILL_REFUSED, reason=str(e)[:200]))
                        except SmmPanelUnknown:
                            await _give_slot_back(db, row, now, previous)
                            return _reply(say(ctx.settings, M.MSG_REFILL_DOWN))
async def on_buyer_message(plugin: 'SmmPlugin', db: AsyncSession, ctx: MessageContext) -> Optional[PluginResult]:
    # irreducible cflow, using cdg fallback
    # ***<module>.on_buyer_message: Failure: Compilation Error
    text = ctx.text.strip()
    row = await plugin._row(db, ctx.order.id)
    if text == CMD_CHECK and (not command_is_off(ctx.settings, CMD_CHECK, M.CMD_SWITCHABLE)):
        return check_reply(ctx.settings, row)
    else:
        if text == CMD_REFILL and (not command_is_off(ctx.settings, CMD_REFILL, M.CMD_SWITCHABLE)):
            return await refill_reply(plugin, db, ctx, row)
        else:
            if text.lower() in M.CMD_HELP:
                return help_reply(ctx.settings)
            else:
                if row is None or row.state != SmmOrderState.WAITING_LINK.value:
                    return None
                else:
                    allowed = str(ctx.settings.get('allowed_domains') or DEFAULT_ALLOWED_DOMAINS)
                    link = _link_from_chat(text, allowed)
                    if not link:
                        return
                    else:
                        if not _domain_allowed(link, allowed):
                            return PluginResult(Outcome.MANUAL, reason=tr('домен ссылки {link} не разрешён в настройках плагина', link=link))
                        else:
                            panel = panels_of(ctx.settings).get(row.panel or DEFAULT_PANEL)
                            if panel is None:
                                return PluginResult(Outcome.MANUAL, reason=tr('панель {id} не настроена в плагине', id=row.panel))
        min_margin = number(ctx.settings.get('min_margin_rub'))
            client = plugin.client_of(ctx.settings, panel)
            cost_info = {}
                cost_rub = await plugin._cost_rub(client, row.service_id, row.quantity, cost_info)
                    why_not, fee_share, net_rub = await plugin._margin_ok(db, ctx.order, row.quantity, cost_rub, min_margin, cost_info)
                    if why_not:
                        return PluginResult(Outcome.MANUAL, reason=why_not)
                    else:
                        return await plugin._submit(db, ctx.order, client, panel.id, row.service_id, row.quantity, link, cost_rub, fee_share, net_rub, row.rule or 'manual', ctx.settings)
            except ValueError as e:
                    return PluginResult(Outcome.MANUAL, reason=str(e))
                    except (SmmPanelRefused, SmmPanelUnknown) as e:
                            return await manual_result(db, ctx.order, e)