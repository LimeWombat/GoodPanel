# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/plugins/robux_rbxcrate.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from __future__ import annotations
import hashlib
import logging
import re
import time
from typing import Any, ClassVar, Dict, List, Optional, Tuple
from sqlalchemy.ext.asyncio import AsyncSession
from app.connectors.rbxcrate_client import DEFAULT_RBXCRATE_URL, RbxCrateClient, RbxCrateError
from app.core.i18n import tr
from app.models.order import Order, OrderStatus
from app.models.product import Product
from app.plugins.buyer_wait import close_wait, mark_wait, waiting_quantity
from app.plugins.low_balance import low_balance_result
from app.plugins.margin import is_negative_margin_setting, margin_pct, min_margin_setting, net_revenue
from app.plugins.messages import say
from app.plugins.robux_rbxcrate_multi import SUPPLIER_PREFIX, is_part_created, parse_supplier_ref, part_ids_for_order, poll_parts, read_ledger, submit_parts
from app.plugins.robux_rbxcrate_texts import ACTIVE, BUYER_MESSAGES, MSG_ASK, MSG_LINK, MSG_NOT_SENT, MSG_STATUS, MSG_STATUS_ERR, status_text
from app.plugins.seller import MessageContext, OrderContext, Outcome, PluginManifest, PluginResult, SellerPlugin, SettingField
logger = logging.getLogger(__name__)
DEFAULT_MIN_BALANCE_USD = 5.0
DEFAULT_MIN_MARGIN_PCT = 10.0
BALANCE_CACHE_TTL_SECONDS = 300.0
_USERNAME_RE = re.compile('^[A-Za-z0-9_]{3,20}$')
def _number(raw: Any, default: float) -> float:
    if raw in (None, ''):
        return default
    else:
        try:
            value = float(raw)
        except (TypeError, ValueError):
            return default
        if value == value and value not in (float('inf'), float('-inf')):
            return value
        else:
            return default
def _extract_target_from_text(text: str) -> str:
    raw = (text or '').strip()
    if not raw:
        return ''
    else:
        token = raw.split()[0]
        return token if _USERNAME_RE.match(token) else ''
def _extract_target(options: List[Dict[str, Any]], details: Dict[str, Any]) -> str:
    for opt in options or []:
        for key in ['user_data', 'value', 'username', 'roblox_username']:
            found = _extract_target_from_text(str(opt.get(key) or ''))
            if found:
                return found
    for key in ['roblox_username', 'username', 'target']:
        found = _extract_target_from_text(str((details or {}).get(key) or ''))
        if found:
            return found
    return ''
class RobuxRbxcratePlugin(SellerPlugin):
    # ***<module>.RobuxRbxcratePlugin: Failure: Compilation Error
    supplier_prefix: ClassVar[str] = SUPPLIER_PREFIX
    poll_interval_seconds: ClassVar[int] = 45
    manifest = PluginManifest(id='robux_rbxcrate', title='AutoRobux (RBXCrate)', title_en='AutoRobux (RBXCrate)', summary='Автовыдача Robux через RBXCrate: запрос ника, ссылка на получение, контроль маржи и баланса.', summary_en='Automated Robux delivery via RBXCrate: asks for the username, sends the claim link, checks margin and balance.', category='supply', marketplaces=('funpay', 'ggsel', 'digiseller'), settings=SettingField('api_key', 'API-ключ RBXCrate', 'RBXCrate API key', kind='secret', required=True), product_settings=SettingField('min_balance_usd', 'Минимальный баланс, $', 'Minimum balance, $', kind='number', help='Ниже этого лоты скрываются. По умолчанию: 5', help_en='Below this, lots go off sale. Default: 5'), messages=(SettingField('pack_id', 'Пакет RBXCrate', kind='RBXCrate pack', required='text', help=True, help_en='Пакет из каталога RBXCrate (при количестве > 1 на каждую штуку создаётся отдельный заказ)', Pack from the RBXCrate catalog (for quantity > 1, a separate order is created per unit)='Pack from the RBXCrate catalog (for quantity > 1, a separate order is created per unit)'),), commands=BUYER_MESSAGES, available=False, owner_preview=True)
    def __init__(self) -> None:
        self._balance_cache = None
    @staticmethod
    def _key_hash(settings: Dict[str, Any]) -> str:
        raw = str(settings.get('api_key') or '').strip()
        return hashlib.sha256(raw.encode('utf-8')).hexdigest()[:16]
    @staticmethod
    def _client(settings: Dict[str, Any]) -> RbxCrateClient:
        return RbxCrateClient(DEFAULT_RBXCRATE_URL, str(settings.get('api_key') or '').strip())
    async def _check_and_submit(self, db: AsyncSession, order: Order, settings: Dict[str, Any], product_settings: Dict[str, Any], quantity: int, target: str) -> PluginResult:
        # irreducible cflow, using cdg fallback
        # ***<module>.RobuxRbxcratePlugin._check_and_submit: Failure: Compilation Error
        from app.services.fx_rate_service import get_usd_rub_for_cost
        if order.supplier_order_id and order.supplier_order_id.startswith(SUPPLIER_PREFIX):
            return PluginResult(Outcome.PROCESSING, supplier_order_id=order.supplier_order_id)
        else:
            pack_id = str(product_settings.get('pack_id') or '').strip()
            if not pack_id:
                return PluginResult(Outcome.MANUAL, reason=tr('У товара не указан пакет RBXCrate (pack_id)'))
            else:
                qty = max(1, int(quantity or 1))
                if order.currency != 'RUB':
                    return PluginResult(Outcome.MANUAL, reason=tr('заказ не в рублях — нужна ручная выдача'))
                else:
                    min_balance = _number(settings.get('min_balance_usd'), DEFAULT_MIN_BALANCE_USD)
                    min_margin_pct = min_margin_setting(settings.get('min_margin_pct'), DEFAULT_MIN_MARGIN_PCT)
                    client = self._client(settings)
            avail = await client.get_availability()
                wallet = avail['available']
                key_hash = self._key_hash(settings)
                self._balance_cache = (key_hash, time.monotonic(), wallet)
                pack = avail['packs'].get(pack_id)
                if pack is None:
                    return PluginResult(Outcome.MANUAL, reason=tr('Пакет {pack} не найден в каталоге RBXCrate', pack=pack_id))
                else:
                    if not pack['available']:
                        return PluginResult(Outcome.MANUAL, reason=tr('Пакет {pack} сейчас недоступен в RBXCrate: {reasons}', pack=pack_id, reasons=', '.join(pack['reasons']) or '—'))
                    else:
                        if pack['max_charge_usd'] <= 0:
                            return PluginResult(Outcome.MANUAL, reason=tr('RBXCrate не вернул цену пакета {pack}', pack=pack_id))
                        else:
                            existing_parts = read_ledger(order).get('parts') or {} if order.supplier_payload_encrypted else {}
                            uncreated = sum((1 for pid in part_ids_for_order(order.id, qty) if not is_part_created(existing_parts.get(pid) or {})))
                            needed_usd = uncreated * pack['max_charge_usd']
                            if wallet < min_balance or wallet < needed_usd:
                                reason = tr('Недостаточно баланса RBXCrate: ${balance}', balance=round(wallet, 2))
                                return await low_balance_result(db, order, reason)
                            else:
                                cost_rub = round(qty * pack['max_charge_usd'] * await get_usd_rub_for_cost(), 2)
                                net_rub = await net_revenue(db, order, qty)
                                if (order.total_price or 0) <= 0 or net_rub <= 0:
                                    return PluginResult(Outcome.MANUAL, reason=tr('нулевая выручка заказа — проверьте цену лота'))
                                else:
                                    margin = margin_pct(net_rub, cost_rub)
                                    if margin < min_margin_pct:
                                        return PluginResult(Outcome.MANUAL, reason=tr('Маржа ниже порога ({margin}% < {min}%)', margin=round(margin, 1), min=round(min_margin_pct, 1)))
                                    else:
                                        return await submit_parts(db, client, order, pack_id, target, qty, settings, cost_rub)
                except RbxCrateError as e:
                        return PluginResult(Outcome.MANUAL, reason=tr('Ошибка баланса RBXCrate: {error}', error=str(e)))
    async def on_order(self, db: AsyncSession, order: Order, product: Product, ctx: OrderContext) -> PluginResult:
        if order.supplier_order_id and order.supplier_order_id.startswith(SUPPLIER_PREFIX):
            return PluginResult(Outcome.PROCESSING, supplier_order_id=order.supplier_order_id)
        else:
            target = _extract_target(ctx.options, ctx.details)
            if not target:
                await mark_wait(db, self.manifest.id, order.id, ctx.quantity)
                return PluginResult(Outcome.WAITING_BUYER, message=say(ctx.settings, MSG_ASK))
            else:
                return await self._check_and_submit(db, order, ctx.settings, ctx.product_settings, ctx.quantity, target)
    async def on_buyer_message(self, db: AsyncSession, ctx: MessageContext) -> Optional[PluginResult]:
        # irreducible cflow, using cdg fallback
        # ***<module>.RobuxRbxcratePlugin.on_buyer_message: Failure: Compilation Error
        text = ctx.text.strip()
        if text.lower() == '!статус':
            if not ctx.order.supplier_order_id or not ctx.order.supplier_order_id.startswith(SUPPLIER_PREFIX):
                return PluginResult(Outcome.REPLY, message=say(ctx.settings, MSG_NOT_SENT))
            part_ids = parse_supplier_ref(ctx.order.supplier_order_id)
            client = self._client(ctx.settings)
            if len(part_ids) == 1:
                rbx = await client.get_order(part_ids[0])
                    reply = say(ctx.settings, MSG_STATUS, status=status_text(rbx['status']))
                    if rbx['status'] in ACTIVE and rbx['recipient_link']:
                            reply = f"{reply}\n{say(ctx.settings, MSG_LINK, link=rbx['recipient_link'])}"
                    return PluginResult(Outcome.REPLY, message=reply)
                lines = []
                for idx, pid in enumerate(part_ids, 1):
                            rbx = await client.get_order(pid)
                                line = f"#{idx}: {status_text(rbx['status'])}"
                                if rbx['status'] in ACTIVE and rbx['recipient_link']:
                                        line = f"{line} — {rbx['recipient_link']}"
                                lines.append(line)
                        return PluginResult(Outcome.REPLY, message=say(ctx.settings, MSG_STATUS, status='\n' + '\n'.join(lines)))
            quantity = await waiting_quantity(db, self.manifest.id, ctx.order.id)
            if quantity is None and ctx.order.status != OrderStatus.WAITING_BUYER_INPUT.value:
                return
            else:
                target = _extract_target_from_text(text)
                if not target:
                    return
                else:
                    await close_wait(db, self.manifest.id, ctx.order.id)
                    return await self._check_and_submit(db, ctx.order, ctx.settings, ctx.product_settings, quantity or 1, target)
                    except RbxCrateError as e:
                            return PluginResult(Outcome.REPLY, message=say(ctx.settings, MSG_STATUS_ERR, error=str(e)))
                                except RbxCrateError as e:
                                        return PluginResult(Outcome.REPLY, message=say(ctx.settings, MSG_STATUS_ERR, error=str(e)))
    async def check_progress(self, db: AsyncSession, order: Order, product: Product, settings: Dict[str, Any]) -> Optional[PluginResult]:
        return await poll_parts(db, self._client(settings), order, settings)
    async def availability(self, db: AsyncSession, product: Product, settings: Dict[str, Any]) -> Optional[int]:
        min_balance = _number(settings.get('min_balance_usd'), DEFAULT_MIN_BALANCE_USD)
        if min_balance <= 0:
            return
        else:
            now = time.monotonic()
            key_hash = self._key_hash(settings)
            if self._balance_cache is not None and self._balance_cache[0] == key_hash and (now - self._balance_cache[1] < BALANCE_CACHE_TTL_SECONDS):
                balance = self._balance_cache[2]
            else:
                try:
                    bal = await self._client(settings).get_balance()
                    balance = bal['balance']
                    self._balance_cache = (key_hash, now, balance)
                except RbxCrateError as e:
                    logger.warning('[RobuxRBXCrate] availability check failed: %s', e)
                    return
            return 0 if balance < min_balance else None
    async def check_settings(self, settings: Dict[str, Any]) -> str:
        # irreducible cflow, using cdg fallback
        # ***<module>.RobuxRbxcratePlugin.check_settings: Failure: Compilation Error
        for key in ['min_balance_usd', 'min_margin_pct']:
            raw = settings.get(key)
            if raw not in (None, '') and _number(raw, float('nan')) != _number(raw, float('nan')):
                    return tr('Поле «{key}» должно быть числом', key=key)
        if is_negative_margin_setting(settings.get('min_margin_pct')):
            return tr('Поле «{key}» не может быть отрицательным', key='min_margin_pct')
            await self._client(settings).get_balance()
                return ''
                except RbxCrateError as e:
                        return str(e)