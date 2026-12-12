# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/plugins/robux_rbxcrate_multi.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from __future__ import annotations
import json
import logging
from typing import Any, Dict, List, Optional, Tuple
from sqlalchemy.ext.asyncio import AsyncSession
from app.connectors.rbxcrate_client import RbxCrateClient, RbxCrateError, RbxCrateNotFound, RbxCrateRefused, RbxCrateTemporaryError
from app.core.i18n import tr
from app.models.order import Order
from app.plugins.low_balance import manual_result
from app.plugins.messages import say
from app.plugins.robux_rbxcrate_ledger import RECONCILE_CODES, SUPPLIER_PREFIX, format_links_message, is_part_created, parse_supplier_ref, part_ids_for_order, partial_reason, read_ledger, result_from_order, save_ledger, supplier_ref
from app.plugins.robux_rbxcrate_ledger import handle_absent_part as _handle_absent_part
from app.plugins.robux_rbxcrate_ledger import store_part as _store_part
from app.plugins.robux_rbxcrate_texts import ACTIVE, MSG_DONE
from app.plugins.seller import Outcome, PluginResult
from app.plugins.supplier_stuck import is_stuck, stuck_reason
PLUGIN_ID = 'robux_rbxcrate'
__all__ = ['RECONCILE_CODES', 'SUPPLIER_PREFIX', 'format_links_message', 'is_part_created', 'parse_supplier_ref', 'part_ids_for_order', 'poll_parts', 'read_ledger', 'result_from_order', 'save_ledger', 'submit_parts', 'supplier_ref']
logger = logging.getLogger(__name__)
async def submit_parts(db: AsyncSession, client: RbxCrateClient, order: Order, pack_id: str, target: str, quantity: int, settings: Dict[str, Any], cost_rub: float) -> PluginResult:
    # irreducible cflow, using cdg fallback
    # ***<module>.submit_parts: Failure: Compilation Error
    part_ids = part_ids_for_order(order.id, quantity)
    ref = supplier_ref(order.id, quantity)
    ledger = read_ledger(order)
    parts = dict(ledger.get('parts') or {})
    ledger = {'v': 1, 'qty': quantity, 'pack_id': pack_id, 'target': target, 'parts': parts}
    multi = quantity > 1
    for pid in part_ids:
            existing = parts.get(pid) or {}
            if is_part_created(existing):
                continue
            any_before = any((is_part_created(parts.get(p) or {}) for p in part_ids if p != pid))
            created = None
            if existing.get('status') == 'unknown':
                created = await client.get_order(pid)
                if created is None:
                    if multi:
                        parts[pid] = {'status': 'unknown', 'continued': 0, 'reissued': 0}
                        await save_ledger(db, order, ledger)
                        created = await client.create_order(order_id=pid, pack_id=pack_id, recipient=target)
                    if created['status'] in ['error', 'cancelled', 'expired', 'partially_completed']:
                        res = result_from_order(created, settings, cost_rub=cost_rub)
                        if not multi:
                            if res.uncertain and (not res.supplier_order_id):
                                    res.supplier_order_id = ref
                            return res
                        else:
                            _store_part(parts, pid, created)
                            await save_ledger(db, order, ledger, uncertain_error=res.reason)
                            return PluginResult(Outcome.MANUAL, reason=res.reason, supplier_order_id=ref, uncertain=True)
                    else:
                        _store_part(parts, pid, created)
                        if multi and pid != part_ids[(-1)]:
                                await save_ledger(db, order, ledger)
            if not multi:
                only = parts[part_ids[0]]
                msg = format_links_message(settings, [only['link']] if only.get('link') else [])
                return PluginResult(Outcome.PROCESSING, message=msg, supplier_order_id=ref, cost_rub=cost_rub)
            else:
                await save_ledger(db, order, ledger)
                links = [str(parts[pid]['link']) for pid in part_ids if parts.get(pid, {}).get('link')]
                return PluginResult(Outcome.PROCESSING, message=format_links_message(settings, links), supplier_order_id=ref, cost_rub=cost_rub)
                    except RbxCrateNotFound:
                        created = None
                        except RbxCrateError as e:
                                reason = tr('RBXCrate не принял заказ: {error}', error=str(e))
                                await save_ledger(db, order, ledger, uncertain_error=reason)
                                return PluginResult(Outcome.MANUAL, reason=reason, supplier_order_id=ref if any_before else None, uncertain=True)
                            except RbxCrateRefused as e:
                                    reason = tr('RBXCrate не принял заказ: {error}', error=str(e))
                                    await _handle_absent_part(db, order, ledger, parts, pid, any_before, reason)
                                    return await manual_result(db, order, reason, supplier_order_id=ref if any_before else None, uncertain=any_before)
                                except RbxCrateTemporaryError as e:
                                        created = await client.get_order(pid)
                                            except RbxCrateNotFound:
                                                reason = tr('RBXCrate не принял заказ: {error}', error=str(e))
                                                if multi:
                                                    await save_ledger(db, order, ledger, uncertain_error=reason)
                                                return PluginResult(Outcome.MANUAL, reason=reason, supplier_order_id=ref if any_before else None, uncertain=True)
                                                except RbxCrateError:
                                                    reason = tr('RBXCrate не принял заказ: {error}', error=str(e))
                                                    if multi:
                                                        await save_ledger(db, order, ledger, uncertain_error=reason)
                                                    return PluginResult(Outcome.MANUAL, reason=reason, supplier_order_id=ref if any_before else None, uncertain=True)
async def _recover_partial(db: AsyncSession, client: RbxCrateClient, order: Order, ledger: Dict[str, Any], parts: Dict[str, Dict[str, Any]], pid: str, rbx: Dict[str, Any], new_links: List[str]) -> Tuple[Optional[Dict[str, Any]], Optional[PluginResult]]:
    # irreducible cflow, using cdg fallback
    # ***<module>._recover_partial: Failure: Compilation Error
    pstate = parts[pid]
    actions = rbx.get('available_actions') or []
    if rbx['status'] == 'partially_completed' and 'reissue_link' in actions and (int(pstate.get('reissued') or 0) < 1):
        pstate['reissued'] = 1
        await save_ledger(db, order, ledger)
            rec = await client.reissue_link(pid)
                if rec['accepted']:
                    rbx = rec['order']
                    _store_part(parts, pid, rbx)
                    if rbx.get('recipient_link'):
                        new_links.append(str(rbx['recipient_link']))
                    if rbx['status'] == 'partially_completed':
                        reason = partial_reason(rbx)
                        await save_ledger(db, order, ledger, uncertain_error=reason)
                        return (None, PluginResult(Outcome.MANUAL, reason=reason, uncertain=True))
                    else:
                        return (rbx, None)
                except RbxCrateTemporaryError as e:
                        logger.warning('[RobuxRBXCrate] temporary reissue error order %s (%s): %s', order.id, pid, e)
                            return (None, None)
                    except RbxCrateError as e:
                            reason = tr('RBXCrate не перевыпустил ссылку: {error}', error=str(e))
                            await save_ledger(db, order, ledger, uncertain_error=reason)
                            return (None, PluginResult(Outcome.MANUAL, reason=reason, uncertain=True))
async def poll_parts(db: AsyncSession, client: RbxCrateClient, order: Order, settings: Dict[str, Any]) -> Optional[PluginResult]:
    # irreducible cflow, using cdg fallback
    # ***<module>.poll_parts: Failure: Compilation Error
    if not order.supplier_order_id or not order.supplier_order_id.startswith(SUPPLIER_PREFIX):
        return PluginResult(Outcome.MANUAL, reason=tr('Нет ID заказа RBXCrate'))
    else:
        part_ids = parse_supplier_ref(order.supplier_order_id)
        multi = len(part_ids) > 1
        ledger = read_ledger(order)
        parts = dict(ledger.get('parts') or {})
        if not ledger:
            ledger = {'v': 1, 'qty': len(part_ids), 'parts': parts}
        else:
            ledger['parts'] = parts
        new_links = []
        dirty_recovery = False
        before_snapshot = json.dumps(parts, sort_keys=True)
        for pid in part_ids:
            pstate = parts.setdefault(pid, {'continued': 0, 'reissued': 0})
            if pstate.get('status') == 'completed':
                continue
                rbx = await client.get_order(pid)
                    _store_part(parts, pid, rbx)
                    if rbx['status'] == 'partially_completed':
                        dirty_recovery = True
                        recovered, err_result = await _recover_partial(db, client, order, ledger, parts, pid, rbx, new_links)
                        if err_result is not None:
                            return err_result
                        else:
                            if recovered is None:
                                if dirty_recovery or json.dumps(parts, sort_keys=True) != before_snapshot:
                                    await save_ledger(db, order, ledger)
                                if new_links:
                                    return PluginResult(Outcome.PROCESSING, message=format_links_message(settings, new_links), supplier_order_id=order.supplier_order_id)
                            else:
                                rbx = recovered
                    if rbx['status'] in ['error', 'cancelled', 'expired']:
                        res = result_from_order(rbx, settings)
                        uncertain = bool(res.uncertain or multi)
                        if uncertain and (multi or order.supplier_payload_encrypted):
                                await save_ledger(db, order, ledger, uncertain_error=res.reason)
                        return PluginResult(Outcome.MANUAL, reason=res.reason, uncertain=uncertain)
                    else:
                        if rbx['status'] not in ACTIVE and rbx['status'] != 'completed':
                                reason = tr('RBXCrate вернул неизвестный статус заказа: {status}', status=rbx['status'])
                                await save_ledger(db, order, ledger, uncertain_error=reason)
                                return PluginResult(Outcome.MANUAL, reason=reason, uncertain=True)
            if dirty_recovery or json.dumps(parts, sort_keys=True) != before_snapshot:
                await save_ledger(db, order, ledger)
            if all(((parts.get(pid) or {}).get('status') == 'completed' for pid in part_ids)):
                return PluginResult(Outcome.DELIVERED, message=say(settings, MSG_DONE))
            else:
                if new_links:
                    return PluginResult(Outcome.PROCESSING, message=format_links_message(settings, new_links), supplier_order_id=order.supplier_order_id)
                else:
                    if await is_stuck(db, PLUGIN_ID, order):
                        reason = stuck_reason('RBXCrate')
                        if multi or order.supplier_payload_encrypted:
                            await save_ledger(db, order, ledger, uncertain_error=reason)
                        return PluginResult(Outcome.MANUAL, reason=reason, uncertain=True)
                    except RbxCrateTemporaryError as e:
                            logger.warning('[RobuxRBXCrate] temporary poll error order %s (%s): %s', order.id, pid, e)
                            if await is_stuck(db, PLUGIN_ID, order) and (not new_links):
                                reason = stuck_reason('RBXCrate', str(e)[:150])
                                if multi or order.supplier_payload_encrypted:
                                    await save_ledger(db, order, ledger, uncertain_error=reason)
                                return PluginResult(Outcome.MANUAL, reason=reason, uncertain=True)
                                if dirty_recovery or json.dumps(parts, sort_keys=True) != before_snapshot:
                                    await save_ledger(db, order, ledger)
                                if new_links:
                                    return PluginResult(Outcome.PROCESSING, message=format_links_message(settings, new_links), supplier_order_id=order.supplier_order_id)
                        except RbxCrateNotFound:
                            reason = tr('RBXCrate не знает заказ {id}: проверьте кабинет', id=pid)
                            if multi or order.supplier_payload_encrypted:
                                await save_ledger(db, order, ledger, uncertain_error=reason)
                            return PluginResult(Outcome.MANUAL, reason=reason, uncertain=True)
                            except RbxCrateRefused as e:
                                    if multi or order.supplier_payload_encrypted:
                                        await save_ledger(db, order, ledger, uncertain_error=str(e))
                                    return PluginResult(Outcome.MANUAL, reason=str(e), uncertain=True)