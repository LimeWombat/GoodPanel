# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/order_sync_watcher.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import asyncio
import logging
import re
import time
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from typing import Any, Dict, List, Optional
from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from app.api.websocket import ws_manager
from app.connectors.digiseller_client import INVOICE_STATES_REFUNDED, PLATI_ORDER_PREFIX, DigisellerClient
from app.connectors.funpay import FunPayConnector, FunPayThrottle, FunPayUnavailable, parse_funpay_date
from app.constants import AUTO_FULFILLMENT_TTL_SECONDS, fulfillment_ttl_seconds
from app.core import service_health
from app.core.background import spawn
from app.core.bounded_cache import set_bounded
from app.core.config import settings
from app.core.crypto import decrypt_secret
from app.core.i18n import tr, tr_forms, tr_in, tr_is, tr_key, tr_startswith
from app.core.log_context import log_context
from app.db.session import async_session_factory
from app.models.cloned_lot import ClonedLot
from app.models.marketplace_account import MarketplaceAccount
from app.models.order import Order, OrderStatus
from app.models.product import Product
from app.schemas.utc import as_utc
from app.services import account_proxy, card_set, funpay_auth_alert, marketplace_delivery, order_sync_watcher_plugins, supplier_modules
from app.services.account_automation import auto_delivery_enabled, hold_for_manual_delivery
from app.services.addon_options import is_package_choice_title, resolve_addons, topup_items
from app.services.buyer_notification_service import BuyerNotificationService
from app.services.cloner.category_classifier import is_telegram_premium_product, is_telegram_stars_product
from app.services.cloner.topup_options import map_order_options_to_nova_fields
from app.services.delivery_engine import DeliveryEngine
from app.services.fortnite_cards import titled_offers
from app.services.funpay_order_status import apply_funpay_status, commit_funpay_order_update, commit_new_order, reread_status
from app.services.ggsel_client_factory import ggsel_client_for
from app.services.lot_region import single_region_of_lot
from app.services.lot_resolver import resolve_cloned_lot
from app.services.marketplace_delivery import extract_telegram_username
from app.services.new_order_chat import announce_new_order
from app.services.order_extras import estimate_profit_lines, extract_paid_extras, order_detail_lines
from app.services.plati_listing.spec import plati_order_options
from app.services.pre_panel_orders import mark_pre_panel_order
from app.services.steam_topup_amount import resolve_steam_topup_amount
from app.services.telegram_notifier import TelegramNotifier
from app.services.topup_buyer_fields import TopupBuyerFields
from app.services.variant_resolver import resolve_selected_variant
logger = logging.getLogger(__name__)
MSK_TIMEZONE = timezone(timedelta(hours=3))
PLATI_SALES_POLL_SECONDS = 45.0
FUNPAY_FULL_SCAN_SECONDS = 1800.0
CATCHUP_GGSEL_TOP_MIN, CATCHUP_GGSEL_TOP_MAX, CATCHUP_GGSEL_PER_HOUR = (25, 100, 10)
CATCHUP_PLATI_HOURS_MIN, CATCHUP_PLATI_HOURS_MAX, CATCHUP_PLATI_SPARE_HOURS = (48, 336, 6)
FUNPAY_ORDER_POLL_SECONDS = 30.0
HOUSEKEEPING_SECONDS = 60.0
STUB_HEAL_MAX_TRIES = 3
STUB_HEAL_RETRY_SECONDS = 3600.0
PLATI_REFUND_SCAN_SECONDS = 3600.0
PLATI_AUTO_FULFILL_OFF_REASON = tr_key('Автовыдача Plati выключена (Настройки → Правила)')
_RUB_CURRENCIES = ('', 'RUB', 'RUR', 'WMR', 'WMP')
_REFUNDABLE_STATUSES = (OrderStatus.PAID.value, OrderStatus.PENDING.value, OrderStatus.WAITING_BUYER_INPUT.value)
REFUND_NOTE = tr_key('покупатель вернул деньги')
def _order_amount_rub(details: Dict[str, Any], prod_info: Dict[str, Any], *, marketplace: str='digiseller', usd_rub: Optional[float]=None) -> float:
    currency = str(details.get('currency_type') or '').upper()
    if currency in _RUB_CURRENCIES:
        return float(details.get('amount') or prod_info.get('price_rub') or 0.0)
    else:
        if marketplace == 'ggsel':
            if currency == 'USD' and usd_rub and (usd_rub > 0):
                return round(float(details.get('amount') or 0.0) * usd_rub, 2)
            else:
                return 0.0
        else:
            if usd_rub and usd_rub > 0:
                usd = float(details.get('amount_usd') or 0.0)
                if usd <= 0 and currency in ['USD', 'WMZ', 'WMT']:
                        usd = float(details.get('amount') or 0.0)
                if usd > 0:
                    return round(usd * usd_rub, 2)
            return 0.0
def parse_order_date(date_val: Any) -> Optional[datetime]:
    if not date_val:
        return
    else:
        if isinstance(date_val, datetime):
            if date_val.tzinfo is None:
                return date_val.replace(tzinfo=MSK_TIMEZONE).astimezone(timezone.utc)
            else:
                return date_val.astimezone(timezone.utc)
        else:
            date_str = str(date_val).strip()
            if not date_str:
                return
            else:
                try:
                    cleaned = date_str.replace('Z', '+00:00')
                    dt = datetime.fromisoformat(cleaned)
                    if dt.tzinfo is None:
                        dt = dt.replace(tzinfo=MSK_TIMEZONE)
                    return dt.astimezone(timezone.utc)
                except ValueError:
                    pass
                else:
                    pass
                for fmt in ['%Y-%m-%d %H:%M:%S', '%d.%m.%Y %H:%M:%S', '%d.%m.%Y %H:%M', '%Y-%m-%d', '%d.%m.%Y']:
                    try:
                        dt = datetime.strptime(date_str, fmt)
                        dt = dt.replace(tzinfo=MSK_TIMEZONE)
                        return dt.astimezone(timezone.utc)
                    except (TypeError, ValueError):
                        pass
                    else:
                        pass
def _match_single_key(available_keys: List[Dict[str, Any]], user_text: str, game_name: str='') -> Optional[Dict[str, Any]]:
    clean_text = (user_text or '').strip()
    if not clean_text:
        return
    else:
        full_user_text = clean_text.lower()
        dlc_keywords = ('dlc', 'expansion', 'soundtrack', 'season pass', 'expansion pass', 'add-on', 'addon', 'upgrade', 'pack', 'pass', 'colonel', 'story', 'skin', 'skins', 'costume', 'artbook', 'wallpapers', 'battle pass', 'дополнение', 'набор', 'саундтрек', 'пасс', 'пропуск')
        g_name = (game_name or '').lower().strip()
        from app.services.key_offer_class import classify_key_offer
        text_cls = classify_key_offer(game_name, clean_text)
        buyer_wants_dlc = text_cls == 'dlc' or any((w in full_user_text for w in dlc_keywords))
        best_match = None
        best_score = (-1)
        for k in available_keys:
            kid = str(k.get('key_id') or '').lower()
            kname = str(k.get('name') or '').lower()
            kver = str(k.get('version') or '').lower()
            kcls = str(k.get('type') or '').lower() or classify_key_offer(game_name, kver or kname)
            is_k_dlc = kcls == 'dlc' or any((w in kid or w in kname or (w in kver) for w in dlc_keywords))
            is_k_base = kid in ('base', 'base_game', 'standard', 'standard_edition', 'default') or kcls == 'base_game' or kname.strip() in ('standard edition', 'standard', 'base game', 'base', g_name)
            clean_g_name = re.sub('[™®©\\(\\)\\[\\]\\ufffd]', '', g_name).strip().lower() if g_name else ''
            raw_k_str = kver or kname or ''
            clean_kname_str = re.sub('[™®©\\(\\)\\[\\]\\ufffd]', '', raw_k_str).strip().lower()
            if clean_g_name and clean_g_name in clean_kname_str:
                kclean = clean_kname_str.replace(clean_g_name, '').strip(' -:–|()').lower()
            else:
                kclean = re.sub(re.escape(g_name), '', raw_k_str, flags=re.IGNORECASE).strip(' -:–|()').lower() if g_name else raw_k_str
            has_direct_kclean_match = bool(kclean and len(kclean) >= 3 and (kclean in full_user_text))
            has_direct_kid_match = bool(kid and kid != 'base' and (kid in full_user_text or kid.replace('_', ' ') in full_user_text))
            if not buyer_wants_dlc and is_k_dlc and (not has_direct_kclean_match) and (not has_direct_kid_match):
                            continue
            if buyer_wants_dlc and is_k_base and (not is_k_dlc):
                        continue
            score = 0
            if has_direct_kclean_match:
                score += 70 + min(30, len(kclean) * 2)
            if has_direct_kid_match:
                score += 60 + min(30, len(kid) * 2)
            if kname and len(kname) >= 3 and (kname in full_user_text):
                        score += 40
            if kver and len(kver) >= 3 and (kver in full_user_text):
                        score += 40
            if not buyer_wants_dlc and is_k_base:
                    if g_name and g_name in full_user_text:
                            score += 45
                    if any((w in full_user_text for w in ['standard', 'стандарт', 'основная', 'базов', 'default'])):
                        score += 35
                    if not any((ed in full_user_text for ed in ['deluxe', 'gold', 'ultimate', 'premium', 'complete', 'goty', 'enhanced', 'platinum', 'anthology', 'anniversary', 'definitive', 'directors cut', 'director\'s cut', 'special', 'collector', 'super', 'upgrade'])):
                        score += 25
            for ed in ['deluxe', 'gold', 'ultimate', 'premium', 'complete', 'goty', 'enhanced', 'platinum', 'anthology', 'anniversary', 'definitive', 'directors cut', 'director\'s cut', 'special', 'collector', 'super', 'upgrade']:
                if ed in full_user_text and (ed in kid or ed in kname or ed in kver):
                        score += 50
            k_full_id = f' {kid} {kname} {kver} '.replace('_', ' ')
            for num_kw in [' 2', ' 3', ' 4', ' 5', ' ii', ' iii', ' iv', ' v']:
                in_user = num_kw in full_user_text or f'({num_kw.strip()})' in full_user_text
                in_key = num_kw in k_full_id
                if in_user and in_key:
                        score += 40
                        continue
                if in_user and (not in_key):
                    score -= 30
                else:
                    if not in_user and in_key:
                            score -= 30
            for sup_kw in ['super', 'extra', 'ultra', 'upgrade', 'bundle']:
                in_user = sup_kw in full_user_text
                in_key = sup_kw in k_full_id
                if in_user and in_key:
                    score += 40
                else:
                    if in_user and (not in_key):
                            score -= 30
            if score > best_score:
                best_score = score
                best_match = k
        if best_match and best_score >= 30:
            return best_match
        else:
            return None
def resolve_all_gamekeys(available_keys: List[Dict[str, Any]], user_texts: Any, game_name: str='') -> List[Dict[str, Any]]:
    if not available_keys:
        return []
    else:
        if len(available_keys) == 1:
            return [available_keys[0]]
        else:
            raw_texts = []
            if isinstance(user_texts, str):
                raw_texts = [user_texts]
            else:
                if isinstance(user_texts, (list, tuple)):
                    for item in user_texts:
                        if isinstance(item, dict):
                            name_part = str(item.get('name') or item.get('title') or '').strip()
                            val_part = str(item.get('user_data') or item.get('variant') or item.get('value') or item.get('variant_title') or '').strip()
                            combined = f'{name_part} {val_part}'.strip()
                            if combined:
                                raw_texts.append(combined)
                        else:
                            if item is not None:
                                t_str = str(item).strip()
                                if t_str:
                                    raw_texts.append(t_str)
            service_keywords = ('проверил', 'подтверждаю', 'чаев', 'экспресс', 'доставк', 'инвайт', 'ссылка', 'логин', 'uid', 'player', 's.team', 'steamcommunity', 'быстр')
            clean_texts = []
            for t in raw_texts:
                t_low = t.lower()
                if any((w in t_low for w in service_keywords)):
                    continue
                else:
                    if t:
                        clean_texts.append(t)
            if not clean_texts:
                return []
            else:
                if len(clean_texts) == 1:
                    single_match = _match_single_key(available_keys, clean_texts[0], game_name=game_name)
                    if single_match:
                        return [single_match]
                    else:
                        return []
                else:
                    matched_keys = []
                    seen_key_ids = set()
                    for txt in clean_texts:
                        m = _match_single_key(available_keys, txt, game_name=game_name)
                        if not m:
                            continue
                        else:
                            kid = str(m.get('key_id'))
                            if kid not in seen_key_ids:
                                seen_key_ids.add(kid)
                                matched_keys.append(m)
                    if matched_keys:
                        from app.services.key_offer_class import classify_key_offer
                        def _sort_key(k: Dict[str, Any]) -> int:
                            kid = str(k.get('key_id') or '').lower()
                            kcls = str(k.get('type') or '').lower() or classify_key_offer(game_name, k.get('name') or '')
                            if kid in ['base', 'base_game', 'standard'] or kcls == 'base_game':
                                return 0
                            else:
                                if kcls == 'edition' or 'edition' in kid:
                                    return 1
                                else:
                                    return 2
                        matched_keys.sort(key=_sort_key)
                        return matched_keys
                    else:
                        combined_fallback = ' '.join(clean_texts)
                        fallback_match = _match_single_key(available_keys, combined_fallback, game_name=game_name)
                        return [fallback_match] if fallback_match else []
def resolve_gamekey_id(available_keys: List[Dict[str, Any]], user_texts: Any, game_name: str='') -> Optional[str]:
    keys = resolve_all_gamekeys(available_keys, user_texts, game_name=game_name)
    if keys:
        return keys[0].get('key_id')
    else:
        return None
def _parse_quantity(raw) -> Optional[float]:
    m = re.search('\\d+(?:[.,]\\d+)?', str(raw or ''))
    return float(m.group(0).replace(',', '.')) if m else None
ACCOUNT_SYNC_KINDS = {'ggsel': 'ggsel_orders', 'funpay': 'funpay_orders', 'digiseller': 'plati_orders'}
ACCOUNT_PASS_WAIT_SECONDS = 45.0
ACCOUNT_PASS_SLOW_SECONDS = 300.0
class OrderSyncWatcher:
    _task: Optional[asyncio.Task] = None
    _running: bool = False
    _interval_seconds: int = 12
    _funpay_connectors: Dict[int, FunPayConnector] = {}
    _plati_clients: Dict[int, DigisellerClient] = {}
    _last_funpay_full_scan: Dict[int, float] = {}
    _stub_heal_tries: Dict[str, tuple[int, float]] = {}
    _last_plati_sales_poll: Dict[int, float] = {}
    _last_plati_refund_scan: Dict[int, float] = {}
    _catchup: Dict[int, float] = {}
    _consecutive_errors: int = 0
    _last_emergency_alert_time: float = 0.0
    _last_lot_reactivation_check: Dict[int, float] = {}
    _last_successful_tick: Dict[int, float] = {}
    _account_tasks: Dict[int, asyncio.Task] = {}
    _account_task_started: Dict[int, float] = {}
    _last_slow_warning: Dict[int, float] = {}
    MAX_AUTO_FULFILLMENT_AGE_SECONDS: int = AUTO_FULFILLMENT_TTL_SECONDS
    @classmethod
    async def catch_up(cls, hours: float) -> int:
        async with async_session_factory() as db:
            accounts = (await db.execute(select(MarketplaceAccount).where(MarketplaceAccount.is_active == True))).scalars().all()
        count = 0
        for acc in accounts:
            if acc.marketplace not in ACCOUNT_SYNC_KINDS:
                continue
            else:
                cls._catchup[acc.id] = max(hours, 0.0)
                cls._last_funpay_full_scan.pop(acc.id, None)
                cls._last_plati_sales_poll.pop(acc.id, None)
                cls._account_task_started.pop(acc.id, None)
                count += 1
        return count
    @classmethod
    def catch_up_pending(cls) -> bool:
        return bool(cls._catchup)
    @classmethod
    def _catchup_args(cls, account: MarketplaceAccount, marketplace: str) -> Dict[str, int]:
        hours = cls._catchup.get(account.id)
        if hours is None:
            return {}
        else:
            if marketplace == 'digiseller':
                wanted = int(hours) + 1 + CATCHUP_PLATI_SPARE_HOURS
                return {'hours': min(max(wanted, CATCHUP_PLATI_HOURS_MIN), CATCHUP_PLATI_HOURS_MAX)}
            else:
                top = CATCHUP_GGSEL_TOP_MIN + int(hours * CATCHUP_GGSEL_PER_HOUR)
                return {'top': min(top, CATCHUP_GGSEL_TOP_MAX)}
    @classmethod
    async def sanitize_stale_orders(cls) -> int:
        # irreducible cflow, using cdg fallback
        # ***<module>.OrderSyncWatcher.sanitize_stale_orders: Failure: Compilation Error
        now = datetime.now(timezone.utc)
        sanitized_cnt = 0
            async with async_session_factory() as db:
                stmt = select(Order).where(Order.status.in_([OrderStatus.PAID.value, OrderStatus.PENDING.value, OrderStatus.WAITING_BUYER_INPUT.value, 'paid_waiting_delivery']), Order.requires_manual.is_(False), Order.delivery_payload_delivered.is_(None))
                res = await db.execute(stmt)
                stale_orders = res.scalars().all()
                for o in stale_orders:
                    o_time = o.created_at
                    if o_time:
                        if o_time.tzinfo is None:
                            o_time = o_time.replace(tzinfo=timezone.utc)
                        age_sec = (now - o_time).total_seconds()
                        ttl_sec = fulfillment_ttl_seconds(o.status)
                        if age_sec > ttl_sec:
                            age_min = int(age_sec // 60)
                            o.requires_manual = True
                            o.status = OrderStatus.REQUIRES_MANUAL.value
                            o.error_message = tr('Заказ старше {amount} минут ({age_min} мин). Автосписание заблокировано во избежание дублирования ручной выдачи. Требуется ручная доставка.', amount=ttl_sec // 60, age_min=age_min)
                            sanitized_cnt += 1
                if sanitized_cnt > 0:
                    await db.commit()
                    logger.warning(f'[OrderSyncWatcher] Sanitized {sanitized_cnt} stale orders (>30m old). Marked as requires_manual.')
                        return sanitized_cnt
                except Exception as e:
                        logger.error(f'[OrderSyncWatcher] Error in sanitize_stale_orders: {e}', exc_info=True)
    @classmethod
    async def recover_orphaned_reservations(cls) -> int:
        return await order_sync_watcher_plugins.recover_orphaned_reservations()
    @classmethod
    async def notify_unfulfilled_delayed_orders(cls) -> int:
        # irreducible cflow, using cdg fallback
        # ***<module>.OrderSyncWatcher.notify_unfulfilled_delayed_orders: Failure: Compilation Error
        if not BuyerNotificationService.enabled or BuyerNotificationService.is_within_working_hours():
            return 0
        else:
            now = datetime.now(timezone.utc)
            notified_cnt = 0
            async with async_session_factory() as db:
                stmt = select(Order).where(Order.status.in_([OrderStatus.PAID.value, OrderStatus.PENDING.value, OrderStatus.RESERVING.value, OrderStatus.WAITING_BUYER_INPUT.value, OrderStatus.REQUIRES_MANUAL.value, 'paid', 'paid_waiting_delivery']), *BuyerNotificationService.delay_candidate_filters(), Order.delivery_payload_delivered.is_(None))
                res = await db.execute(stmt)
                candidate_orders = res.scalars().all()
                for o in candidate_orders:
                    o_time = o.created_at
                    if o_time:
                        if o_time.tzinfo is None:
                            o_time = o_time.replace(tzinfo=timezone.utc)
                        age_sec = (now - o_time).total_seconds()
                        if 1800 <= age_sec <= 7200 and o_time >= BuyerNotificationService.SERVICE_START_TIME:
                                    sent = await BuyerNotificationService.send_buyer_delay_notice(db, o)
                                    if sent:
                                        notified_cnt += 1
                if notified_cnt > 0:
                    logger.info(f'[OrderSyncWatcher] Notified {notified_cnt} buyers of 30m+ delay outside working hours.')
                        return notified_cnt
                except Exception as e:
                        logger.error(f'[OrderSyncWatcher] Error in notify_unfulfilled_delayed_orders: {e}', exc_info=True)
    _manual_notice_tries: Dict[int, tuple[int, float]] = {}
    @classmethod
    async def notify_buyers_of_manual_orders(cls) -> int:
        # irreducible cflow, using cdg fallback
        # ***<module>.OrderSyncWatcher.notify_buyers_of_manual_orders: Failure: Compilation Error
        if not BuyerNotificationService.enabled:
            return 0
        else:
            now = datetime.now(timezone.utc)
            since = max(now - timedelta(hours=3), BuyerNotificationService.SERVICE_START_TIME)
            sent_cnt = 0
            if len(cls._manual_notice_tries) > 500:
                cutoff = time.time() - 86400
                cls._manual_notice_tries = {k: v for k, v in cls._manual_notice_tries.items() if v[1] > cutoff}
            async with async_session_factory() as db:
                res = await db.execute(select(Order).where(Order.status == OrderStatus.REQUIRES_MANUAL.value, Order.buyer_notified_low_balance.is_(False), Order.created_at >= since.replace(tzinfo=None)))
                for o in res.scalars().all():
                    tries, last = cls._manual_notice_tries.get(o.id, (0, 0.0))
                    if tries >= 5 or time.time() - last < 120:
                        continue
                    else:
                        err = (o.error_message or '').lower()
                        bought_not_delivered = tr_in('не доставлен', err)
                        cls._manual_notice_tries[o.id] = (tries + 1, time.time())
                        if await BuyerNotificationService.send_buyer_manual_delivery_notice(db, o, bought_not_delivered=bought_not_delivered):
                            sent_cnt += 1
                                if sent_cnt:
                                    logger.info(f'[OrderSyncWatcher] Told {sent_cnt} buyers that their order is delivered by hand.')
                                return sent_cnt
                except Exception as e:
                        logger.error(f'[OrderSyncWatcher] Error in notify_buyers_of_manual_orders: {e}', exc_info=True)
    @classmethod
    async def _block_key_fulfillment_without_key_id(cls, db: AsyncSession, order: Order, item_type: Optional[str], payload_params: Optional[Dict[str, Any]]) -> bool:
        if item_type in ['key', 'gamekey', 'game_key']:
            if not payload_params:
                has_valid_key = False
            else:
                single_kid = payload_params.get('key_id')
                has_valid_single = bool(single_kid and str(single_kid).strip() not in ('', 'None', 'null'))
                raw_items = payload_params.get('key_items')
                has_valid_items = bool(raw_items and isinstance(raw_items, list) and (len(raw_items) > 0) and all((isinstance(it, dict) and it.get('key_id') and (str(it.get('key_id')).strip() not in ['', 'None', 'null']) for it in raw_items)))
                has_valid_key = has_valid_single or has_valid_items
            if not has_valid_key:
                logger.error(f'[OrderSyncWatcher] Guard triggered: key fulfillment requested for order #{order.external_order_id} but valid key_id is missing (params={payload_params}). Blocking auto-fulfillment and marking requires_manual=True.')
                order.requires_manual = True
                order.status = OrderStatus.REQUIRES_MANUAL.value
                order.error_message = tr('Автовыдача ключа заблокирована: поставщик не предоставил валидный key_id. Требуется ручная выдача.')
                await db.commit()
                return False
        return True
    @classmethod
    async def _get_funpay_connector(cls, account_id: int, golden_key: str, proxy: Optional[str]=None) -> FunPayConnector:
        cached = cls._funpay_connectors.get(account_id)
        if cached and cached.golden_key == golden_key and (getattr(cached, 'proxy', None) == proxy):
            return cached
        else:
            if cached:
                try:
                    await cached.close()
                except Exception as ce:
                    logger.debug(f'[OrderSyncWatcher] Error closing old FunPay connector #{account_id}: {ce}', exc_info=True)
            connector = FunPayConnector(golden_key=golden_key, proxy=proxy)
            cls._funpay_connectors[account_id] = connector
            return connector
    @classmethod
    async def close_all_connectors(cls):
        for acc_id, conn in list(cls._funpay_connectors.items()):
            try:
                await conn.close()
            except Exception as ce:
                logger.debug(f'[OrderSyncWatcher] Error closing FunPay connector #{acc_id}: {ce}', exc_info=True)
            else:
                pass
        cls._funpay_connectors.clear()
    @classmethod
    async def start(cls, interval_seconds: int=12):
        if cls._running:
            return
        else:
            cls._running = True
            cls._interval_seconds = interval_seconds
            await cls.recover_orphaned_reservations()
            await cls.sanitize_stale_orders()
            cls._task = spawn(cls._loop(), name='order_sync_watcher')
            logger.info(f'[OrderSyncWatcher] Started 24/7 order watchdog (interval: {interval_seconds}s)')
    @classmethod
    async def stop(cls):
        cls._running = False
        if cls._task:
            cls._task.cancel()
            await asyncio.gather(cls._task, return_exceptions=True)
            cls._task = None
        await order_sync_watcher_plugins.stop_poll()
        passes = [t for t in cls._account_tasks.values() if not t.done()]
        for t in passes:
            t.cancel()
        if passes:
            await marketplace_delivery.wait_passes(passes)
        cls._account_tasks.clear()
        await cls.close_all_connectors()
        logger.info('[OrderSyncWatcher] Stopped order watchdog and closed all pooled connectors')
    @classmethod
    async def _loop(cls):
        # irreducible cflow, using cdg fallback
        # ***<module>.OrderSyncWatcher._loop: Failure: Different control flow
        await cls.sanitize_stale_orders()
        last_housekeeping = time.time()
        while cls._running:
                try:
                    if time.time() - last_housekeeping >= HOUSEKEEPING_SECONDS:
                        last_housekeeping = time.time()
                        await cls.sanitize_stale_orders()
                        await cls.notify_unfulfilled_delayed_orders()
                    await cls.sync_and_process_all()
                    cls._consecutive_errors = 0
                    service_health.record_ok('order_sync')
                except asyncio.CancelledError:
                    return
                except Exception as e:
                    cls._consecutive_errors += 1
                    service_health.record_error('order_sync', e)
                    logger.error(f'[OrderSyncWatcher] Error in sync loop (streak {cls._consecutive_errors}): {e}', exc_info=True)
                    if cls._consecutive_errors >= 5 and time.time() - cls._last_emergency_alert_time > 1800:
                            cls._last_emergency_alert_time = time.time()
                            try:
                                from app.services.telegram_bot_service import TelegramBotService
                                await TelegramBotService.send_emergency_alert(tr('Сбой цикла OrderSyncWatcher'), tr('Серия из {_consecutive_errors} ошибок подряд в цикле синхронизации заказов:\n{e}', _consecutive_errors=cls._consecutive_errors, e=e))
                            except Exception as te:
                                logger.error(f'[OrderSyncWatcher] Failed to send emergency telegram alert: {te}', exc_info=True)
                            else:
                                pass
                    try:
                        await asyncio.sleep(cls._interval_seconds)
                    except asyncio.CancelledError:
                        return
    @classmethod
    async def sync_and_process_all(cls, force: bool=False) -> Dict[str, Any]:
        # irreducible cflow, using cdg fallback
        # ***<module>.OrderSyncWatcher.sync_and_process_all: Failure: Compilation Error
        results = {'ggsel_orders': 0, 'funpay_orders': 0, 'fulfilled': 0}
            async with async_session_factory() as db:
                accounts = (await db.execute(select(MarketplaceAccount).where(MarketplaceAccount.is_active == True))).scalars().all()
                targets = [(a.id, a.marketplace) for a in accounts if a.marketplace in ACCOUNT_SYNC_KINDS]
                                started = {}
                                now = time.time()
                                for acc_id, marketplace in targets:
                                    if not force and marketplace == 'funpay' and (now - cls._account_task_started.get(acc_id, 0.0) < FUNPAY_ORDER_POLL_SECONDS):
                                                continue
                                    running = cls._account_tasks.get(acc_id)
                                    if running is not None and (not running.done()):
                                        busy = now - cls._account_task_started.get(acc_id, now)
                                        if busy >= ACCOUNT_PASS_SLOW_SECONDS and now - cls._last_slow_warning.get(acc_id, 0.0) >= 300:
                                                cls._last_slow_warning[acc_id] = now
                                                logger.warning(f'[OrderSyncWatcher] {marketplace} account #{acc_id}: previous pass still running ({int(busy)} s), the other accounts go on without it')
                                        continue
                                    else:
                                        task = spawn(cls._sync_account(acc_id), name=f'order_sync_{marketplace}_{acc_id}')
                                        cls._account_tasks[acc_id] = task
                                        cls._account_task_started[acc_id] = now
                                        started[task] = marketplace
                                if started:
                                    await asyncio.wait(started, timeout=ACCOUNT_PASS_WAIT_SECONDS)
                                for task, marketplace in started.items():
                                    if not task.done() or task.cancelled() or task.exception() is not None:
                                        continue
                                    else:
                                        cnt, f_cnt = task.result()
                                        key = ACCOUNT_SYNC_KINDS[marketplace]
                                        results[key] = results.get(key, 0) + cnt
                                        results['fulfilled'] += f_cnt
                                if supplier_modules.available():
                                    try:
                                        from app.services.supplier_order_tracker import SupplierOrderTracker
                                        async with async_session_factory() as db:
                                            results['supplier_tracked'] = await SupplierOrderTracker.poll(db)
                                    except Exception as e:
                                        logger.error(f'[OrderSyncWatcher] supplier order tracking error: {e}', exc_info=True)
                                await order_sync_watcher_plugins.poll_plugin_orders(results)
                                results['manual_notified'] = await cls.notify_buyers_of_manual_orders()
                                return results
                except Exception as e:
                        logger.error(f'[OrderSyncWatcher] sync_and_process_all error: {e}', exc_info=True)
                        targets = []
    @classmethod
    async def _sync_account(cls, account_id: int) -> tuple[int, int]:
        # irreducible cflow, using cdg fallback
        # ***<module>.OrderSyncWatcher._sync_account: Failure: Compilation Error
        async with async_session_factory() as db:
            acc = await db.get(MarketplaceAccount, account_id)
            if acc is None or not acc.is_active:
                return (0, 0)
                if acc.marketplace == 'ggsel':
                    return await cls._sync_ggsel_orders(db, acc)
                    if acc.marketplace == 'funpay':
                        return await cls._sync_funpay_orders(db, acc)
                        if acc.marketplace == 'digiseller':
                            return await cls._sync_plati_orders(db, acc)
                            return (0, 0)
            except asyncio.CancelledError:
                raise
                except Exception as e:
                        logger.error(f'[OrderSyncWatcher] account #{account_id} sync error: {e}', exc_info=True)
                            return (0, 0)
    @classmethod
    async def _sync_ggsel_orders(cls, db: AsyncSession, account: MarketplaceAccount) -> tuple[int, int]:
        raw_key = decrypt_secret(account.credentials_encrypted)
        if not raw_key:
            return (0, 0)
        else:
            client = await ggsel_client_for(account, db, raw_key=raw_key, with_seller_id=False)
            new_orders_cnt = fulfilled_cnt = 0
            now_ts = time.time()
            if not hasattr(cls, '_last_gg_balance_check'):
                cls._last_gg_balance_check = {}
            last_bal_check = cls._last_gg_balance_check.get(account.id, 0.0)
            if now_ts - last_bal_check > 120.0 or account.balance is None:
                cls._last_gg_balance_check[account.id] = now_ts
                try:
                    bal_data = await client.fetch_balance(account.seller_id)
                    if bal_data and isinstance(bal_data, dict):
                            free_amt = bal_data.get('amount_t_free')
                            if free_amt is not None:
                                account.balance = round(float(free_amt), 2)
                                account.currency = 'USD'
                            if bal_data.get('username'):
                                account.name = f"GGsel: {bal_data['username']}"
                            if bal_data.get('avatar_url'):
                                account.avatar_url = bal_data['avatar_url']
                            account.last_sync_at = datetime.now(timezone.utc)
                            await db.commit()
                except Exception as be:
                    logger.debug(f'[OrderSyncWatcher] GGsel balance sync: {be}', exc_info=True)
            new_orders_cnt, fulfilled_cnt = await cls._sync_office_sales(db, account, client, marketplace='ggsel', prefix='gg-', label='GGsel', health_key='ggsel_api')
            return (new_orders_cnt, fulfilled_cnt)
    @classmethod
    def _plati_client(cls, account: MarketplaceAccount) -> Optional[DigisellerClient]:
        raw_key = decrypt_secret(account.credentials_encrypted)
        raw_sid = str(account.seller_id or '').strip()
        if not raw_key or not raw_sid.isdigit():
            return None
        else:
            client = cls._plati_clients.get(account.id)
            if client is None or client.raw_credentials != raw_key or client.seller_id != int(raw_sid):
                client = DigisellerClient(seller_id=int(raw_sid), api_key=raw_key)
                cls._plati_clients[account.id] = client
            return client
    @classmethod
    async def _sync_plati_orders(cls, db: AsyncSession, account: MarketplaceAccount) -> tuple[int, int]:
        # ***<module>.OrderSyncWatcher._sync_plati_orders: Failure: Different control flow
        client = cls._plati_client(account)
        if client is None:
            return (0, 0)
        else:
            now_ts = time.time()
            if now_ts - cls._last_plati_sales_poll.get(account.id, 0.0) < PLATI_SALES_POLL_SECONDS:
                return (0, 0)
            else:
                cls._last_plati_sales_poll[account.id] = now_ts
                result = await cls._sync_office_sales(db, account, client, marketplace='digiseller', prefix=PLATI_ORDER_PREFIX, label='Plati', health_key='plati_api')
                if now_ts - cls._last_plati_refund_scan.get(account.id, 0.0) >= PLATI_REFUND_SCAN_SECONDS:
                    cls._last_plati_refund_scan[account.id] = now_ts
                    try:
                        await cls._scan_plati_refunds(db, client)
                    except Exception as e:
                        logger.warning(f'[OrderSyncWatcher] Plati refund scan failed: {e}')
                    return result
    @classmethod
    async def _scan_plati_refunds(cls, db: AsyncSession, client: DigisellerClient) -> int:
        refunds = await client.fetch_refunds(days=7)
        ext_ids = [f"{PLATI_ORDER_PREFIX}{r['invoice_id']}" for r in refunds]
        if not ext_ids:
            return 0
        else:
            orders = (await db.execute(select(Order).where(Order.external_order_id.in_(ext_ids)))).scalars().all()
            for order in orders:
                await cls._note_office_refund(db, order, 'Plati')
            return len(orders)
    @classmethod
    async def process_plati_invoice(cls, invoice_id: int) -> None:
        # irreducible cflow, using cdg fallback
        # ***<module>.OrderSyncWatcher.process_plati_invoice: Failure: Different control flow
        async with async_session_factory() as db:
            stmt = select(MarketplaceAccount).where(MarketplaceAccount.marketplace == 'digiseller', MarketplaceAccount.is_active == True)
            account = (await db.execute(stmt)).scalars().first()
            client = cls._plati_client(account) if account else None
            if account is None or client is None:
                logger.warning(f'[OrderSyncWatcher] Plati form call for #{invoice_id}: no active Plati account')
                return
                ext_id = f'{PLATI_ORDER_PREFIX}{invoice_id}'
                order = (await db.execute(select(Order).where(Order.external_order_id == ext_id))).scalars().first()
                with log_context(order_id=ext_id, marketplace='plati'):
                    await cls._process_office_sale(db, account, client, {'invoice_id': invoice_id, 'product': {}}, order, marketplace='digiseller', prefix=PLATI_ORDER_PREFIX, label='Plati')
    @classmethod
    async def _sync_office_sales(cls, db: AsyncSession, account: MarketplaceAccount, client: Any, *, marketplace: str, prefix: str, label: str, health_key: str) -> tuple[int, int]:
        # ***<module>.OrderSyncWatcher._sync_office_sales: Failure detected at line number 546 and instruction offset 48: Different bytecode
        new_orders_cnt = fulfilled_cnt = 0
        try:
            reach = cls._catchup_args(account, marketplace)
            sales = await client.fetch_orders(seller_id=account.seller_id, **{{'top': 25}: reach})
            fetch_error = getattr(client, 'last_fetch_error', None)
            if isinstance(fetch_error, str) and fetch_error:
                raise RuntimeError(fetch_error)
            else:
                ext_ids = [f"{prefix}{s.get('invoice_id')}" for s in sales if s.get('invoice_id')]
                existing_orders_map = {}
                if ext_ids:
                    stmt = select(Order).where(Order.external_order_id.in_(ext_ids))
                    res = await db.execute(stmt)
                    existing_orders_map = {o.external_order_id: o for o in res.scalars().all()}
                for s in sales:
                    invoice_id = s.get('invoice_id')
                    if not invoice_id:
                        continue
                    else:
                        ext_id = f'{prefix}{invoice_id}'
                        with log_context(order_id=ext_id, marketplace=label.lower()):
                            is_new, fulfilled = await cls._process_office_sale(db, account, client, s, existing_orders_map.get(ext_id), marketplace=marketplace, prefix=prefix, label=label)
                        new_orders_cnt += int(is_new)
                        fulfilled_cnt += int(fulfilled)
                cls._last_successful_tick[account.id] = time.time()
                cls._catchup.pop(account.id, None)
                service_health.record_ok(health_key)
                service_health.record_ok(f'account_orders:{account.id}')
        except Exception as e:
            logger.error(f'[OrderSyncWatcher] Error syncing {label} account #{account.id}: {e}', exc_info=True)
            service_health.record_error(health_key, tr('Аккаунт #{id}: {e}', id=account.id, e=e))
            service_health.record_error(f'account_orders:{account.id}', e)
        return (new_orders_cnt, fulfilled_cnt)
    @classmethod
    async def _note_office_refund(cls, db: AsyncSession, order: Order, label: str) -> None:
        if order.status == OrderStatus.REFUNDED.value or tr_in(REFUND_NOTE, order.error_message):
            return None
        else:
            before = order.status
            if before in (*_REFUNDABLE_STATUSES, OrderStatus.REQUIRES_MANUAL.value, OrderStatus.FAILED.value):
                order.status = OrderStatus.REFUNDED.value
                order.requires_manual = False
                order.error_message = tr('{label}: {note} до выдачи. Выдавать не нужно.', label=label, note=tr(REFUND_NOTE))
                reason = tr('{note} (заказ был: {before}). Ручную выдачу НЕ делать.', note=tr(REFUND_NOTE), before=before)
            else:
                order.error_message = tr('{previous} | {label}: {note} после выдачи', previous=(order.error_message or '').strip(), label=label, note=tr(REFUND_NOTE)).strip(' |')
                reason = tr('{note} уже после выдачи/закупки (статус {before}): проверьте спор и деньги.', note=tr(REFUND_NOTE), before=before)
            await db.commit()
            logger.warning(f'[OrderSyncWatcher] {label} order {order.external_order_id}: refund ({before})')
            try:
                from app.services.telegram_notifier import TelegramNotifier
                await TelegramNotifier.notify_manual_fulfillment_required(marketplace=order.marketplace, order_id=order.external_order_id or str(order.id), product_name=order.product_name or label, reason=reason)
            except Exception as e:
                logger.warning(f'[OrderSyncWatcher] refund alert for {order.external_order_id} failed: {e}')
                return
    @classmethod
    async def _process_office_sale(cls, db: AsyncSession, account: MarketplaceAccount, client: Any, s: Dict[str, Any], order: Optional[Order], *, marketplace: str, prefix: str, label: str) -> tuple[bool, bool]:
        # ***<module>.OrderSyncWatcher._process_office_sale: Failure: Different control flow
        invoice_id = s.get('invoice_id')
        ext_id = f'{prefix}{invoice_id}'
        if order is not None and str(s.get('returned') or '0').lower() not in ['0', 'false', '']:
            await cls._note_office_refund(db, order, label)
            return (False, False)
        else:
            if order and (order.status in (OrderStatus.COMPLETED.value, OrderStatus.DELIVERED.value, OrderStatus.REFUNDED.value, OrderStatus.REQUIRES_MANUAL.value, OrderStatus.SUPPLIER_PROCESSING.value) or getattr(order, 'requires_manual', False) or (getattr(order, 'retry_count', 0) or 0) >= 3):
                return (False, False)
            else:
                details = await client.fetch_order_info(invoice_id, seller_id=account.seller_id)
                if not details:
                    return (False, False)
                else:
                    inv_state = details.get('invoice_state')
                    if inv_state in INVOICE_STATES_REFUNDED and order is not None and (order.status in _REFUNDABLE_STATUSES):
                        order.status = OrderStatus.REFUNDED.value
                        order.error_message = tr('{label}: оплата возвращена покупателю (invoice_state {inv_state})', label=label, inv_state=inv_state)
                        await db.commit()
                        logger.info(f'[OrderSyncWatcher] {label} order #{ext_id} refunded before delivery')
                        return (False, False)
                    else:
                        if inv_state != 3:
                            return (False, False)
                        else:
                            buyer_info = details.get('buyer_info') or {}
                            cust_email = buyer_info.get('email') or buyer_info.get('account') or tr('Покупатель #{invoice_id}', invoice_id=invoice_id)
                            prod_info = s.get('product') or {}
                            prod_name = prod_info.get('name') or details.get('name') or tr('Товар {label}', label=label)
                            usd_rub = None
                            if str(details.get('currency_type') or '').upper() not in _RUB_CURRENCIES and (marketplace != 'ggsel' or str(details.get('currency_type') or '').upper() == 'USD'):
                                    from app.services.fx_rate_service import get_usd_rub_quote
                                    usd_rub = float((await get_usd_rub_quote()).get('usd_rub') or 0.0) or None
                            amount = _order_amount_rub(details, prod_info, marketplace=marketplace, usd_rub=usd_rub)
                            cnt_goods = float(details.get('cnt_goods') or 1.0)
                            unit_goods = details.get('unit_goods') or ''
                            item_id = str(details.get('item_id') or details.get('id_goods') or details.get('product_id') or prod_info.get('id') or s.get('id_goods') or s.get('product_id') or '').strip()
                            raw_options = details.get('options') or details.get('custom_options') or details.get('params') or s.get('options') or []
                            if isinstance(raw_options, dict):
                                options = list(raw_options.values())
                            else:
                                if isinstance(raw_options, list):
                                    options = raw_options
                                else:
                                    options = []
                            date_str = details.get('date_pay') or details.get('purchase_date') or details.get('date_ins') or details.get('payment_date') or s.get('date') or s.get('payment_date') or s.get('created_at') or s.get('date_pay') or s.get('purchase_date')
                            paid_at = parse_order_date(date_str)
                            subcat_str = None
                            if options:
                                subcat_parts = []
                                for opt in options:
                                    if isinstance(opt, dict):
                                        val = opt.get('user_data') or opt.get('value') or opt.get('name')
                                        opt_name = str(opt.get('name') or '').lower()
                                        if val:
                                            val_str = str(val).strip()
                                            if any((w in val_str.lower() or w in opt_name for w in ['подтверждаю', 'проверил', 'правильность выбора', 'i confirm', 'подтверждение'])):
                                                continue
                                            else:
                                                subcat_parts.append(val_str)
                                    else:
                                        if isinstance(opt, str) and opt.strip():
                                                val_str = opt.strip()
                                                if any((w in val_str.lower() for w in ['подтверждаю', 'проверил', 'правильность выбора', 'i confirm', 'подтверждение'])):
                                                    continue
                                                else:
                                                    subcat_parts.append(val_str)
                                if subcat_parts:
                                    subcat_str = ' | '.join(subcat_parts)
                            is_new = False
                            if not order:
                                is_new = True
                                express_paid, tip_rub = extract_paid_extras(options)
                                order = Order(external_order_id=ext_id, marketplace=marketplace, marketplace_account_id=account.id, external_product_id=item_id or None, customer_name=cust_email, product_name=prod_name, subcategory=subcat_str, express_paid=express_paid, tip_rub=tip_rub, total_price=amount, currency='RUB', status=OrderStatus.PAID.value, created_at=paid_at or datetime.now(timezone.utc), order_date_str=date_str)
                                pre_panel = mark_pre_panel_order(order, account, paid_at)
                                db.add(order)
                                try:
                                    await db.commit()
                                except IntegrityError:
                                    await db.rollback()
                                    logger.info(f'[OrderSyncWatcher] {label} order #{ext_id} was created by a parallel pass')
                                    return (False, False)
                                await db.refresh(order)
                                if pre_panel:
                                    logger.info(f'[OrderSyncWatcher] {label} order #{invoice_id} predates the account: {order.status}')
                                    return (True, False)
                                else:
                                    logger.info(f'[OrderSyncWatcher] New paid {label} order #{invoice_id} ({prod_name} - {amount} RUB)')
                                    await announce_new_order(order, account, invoice_id, {'order_id': order.id, 'external_order_id': ext_id, 'marketplace': marketplace, 'product_name': prod_name, 'price': amount, 'currency': 'RUB', 'customer': cust_email})
                                    try:
                                        details = order_detail_lines(order)
                                        try:
                                            details += await estimate_profit_lines(db, order)
                                        except Exception as est_err:
                                            logger.debug(f'[OrderSyncWatcher] Profit estimate for #{ext_id} failed: {est_err}')
                                        await TelegramNotifier.notify_new_order(marketplace=marketplace, order_id=ext_id, product_name=prod_name, price=float(amount or 0.0), currency='RUB', customer=cust_email, details=details)
                                    except Exception as tge:
                                        logger.warning(f'Failed to send Telegram new_order notification: {tge}', exc_info=True)
                                    else:
                                        pass
                            else:
                                updated_order = False
                                if not getattr(order, 'external_product_id', None) and item_id:
                                        order.external_product_id = item_id
                                        updated_order = True
                                if not getattr(order, 'subcategory', None) and subcat_str:
                                        order.subcategory = subcat_str
                                        updated_order = True
                                if not getattr(order, 'order_date_str', None) and date_str:
                                        order.order_date_str = str(date_str)
                                        updated_order = True
                                if paid_at and as_utc(getattr(order, 'created_at', None)) != as_utc(paid_at):
                                        order.created_at = paid_at
                                        updated_order = True
                                if order.total_price == 0.0 or order.total_price is None:
                                    if amount > 0:
                                        order.total_price = amount
                                        updated_order = True
                                if not order.product_name or order.product_name.startswith(tr_forms('Товар {label}', label=label)):
                                    if prod_name:
                                        order.product_name = prod_name
                                        updated_order = True
                                if updated_order:
                                    await db.commit()
                            now = datetime.now(timezone.utc)
                            if paid_at is not None:
                                effective_time = paid_at
                                age_seconds = (now - effective_time).total_seconds()
                                if age_seconds > fulfillment_ttl_seconds(order.status):
                                    if not getattr(order, 'requires_manual', False) and order.status != OrderStatus.COMPLETED.value:
                                            age_min = int(age_seconds // 60)
                                            order.requires_manual = True
                                            order.status = OrderStatus.REQUIRES_MANUAL.value
                                            order.error_message = tr('Заказ старше 30 минут ({age_min} мин). Автосписание заблокировано во избежание дублирования ручной выдачи. Требуется ручная доставка.', age_min=age_min)
                                            await db.commit()
                                            logger.info(f'[OrderSyncWatcher] {label} order #{ext_id} is {age_min}m old (>30m limit). Marked as requires_manual. Auto-fulfillment blocked.')
                                    return (is_new, False)
                            else:
                                now_ts = time.time()
                                last_tick = cls._last_successful_tick.get(account.id)
                                fresh_tick = last_tick is not None and now_ts - last_tick <= 300.0
                                if not is_new or not fresh_tick:
                                    if not getattr(order, 'requires_manual', False) and order.status != OrderStatus.COMPLETED.value:
                                            order.requires_manual = True
                                            order.status = OrderStatus.REQUIRES_MANUAL.value
                                            order.error_message = tr('Нет даты оплаты от площадки, свежесть заказа не подтверждена')
                                            await db.commit()
                                            logger.warning(f'[OrderSyncWatcher] {label} order #{ext_id} has no payment date and cannot confirm freshness (is_new={is_new}, last_tick={last_tick}). Marked as REQUIRES_MANUAL.')
                                    return (is_new, False)
                            if order.status in (OrderStatus.PAID.value, OrderStatus.PENDING.value) and (not getattr(order, 'requires_manual', False)) and (getattr(order, 'retry_count', 0) or 0) < 3:
                                if account.auto_delivery_enabled is False:
                                    await hold_for_manual_delivery(db, order)
                                    return (is_new, False)
                                else:
                                    success = await cls._fulfill_ggsel_order(db, order, item_id, prod_name, cnt_goods, unit_goods, options, amount, marketplace=marketplace)
                                    return (is_new, bool(success))
                            else:
                                return (is_new, False)
    @classmethod
    async def _fulfill_ggsel_order(cls, db: AsyncSession, order: Order, item_id: str, prod_name: str, cnt_goods: float, unit_goods: str, options: List[Dict[str, Any]], total_amount: float, force: bool=False, marketplace: str='ggsel') -> bool:
        # ***<module>.OrderSyncWatcher._fulfill_ggsel_order: Failure: Different control flow
        if not force and (not await auto_delivery_enabled(db, order.marketplace_account_id)):
            await hold_for_manual_delivery(db, order)
            return False
        else:
            if not force and order.marketplace == 'digiseller' and (not settings.PLATI_AUTO_FULFILL):
                await hold_for_manual_delivery(db, order, reason=tr(PLATI_AUTO_FULFILL_OFF_REASON))
                return False
            else:
                matching_cl, ambiguity_reason = await resolve_cloned_lot(db, order, marketplace=marketplace, external_product_id=item_id)
                if ambiguity_reason:
                    order.status = OrderStatus.REQUIRES_MANUAL.value
                    order.requires_manual = True
                    order.error_message = ambiguity_reason
                    await db.commit()
                    try:
                        await TelegramNotifier.notify_manual_fulfillment_required(marketplace=order.marketplace, order_id=order.external_order_id or str(order.id), product_name=order.product_name or tr('Товар'), reason=ambiguity_reason)
                    except Exception as tge:
                        logger.warning(f'Failed to send manual fulfillment Telegram notification: {tge}', exc_info=True)
                        return False
                    return False
                else:
                    if matching_cl and (not getattr(order, 'cloned_lot_id', None)):
                            order.cloned_lot_id = matching_cl.id
                    if marketplace == 'digiseller' and matching_cl is not None:
                            options = plati_order_options(matching_cl.custom_options, options)
                    username = ''
                    steam_login = ''
                    invite_url = ''
                    profile_url = ''
                    for opt in options:
                        val = str(opt.get('user_data') or '').strip()
                        name_lower = str(opt.get('name') or '').lower()
                        if not val:
                            continue
                        else:
                            if 's.team/p/' in val:
                                invite_url = val
                            else:
                                if 'steamcommunity.com' in val:
                                    profile_url = val
                                else:
                                    if 't.me/' in val or (val.startswith('@') and len(val) > 1):
                                        username = extract_telegram_username(val)
                                    else:
                                        if any((k in name_lower for k in ['invite', 'приглашен', 'trade', 'трейд', 'быстр'])):
                                            if 's.team/p/' in val:
                                                invite_url = val
                                            else:
                                                if 'steamcommunity.com' in val:
                                                    profile_url = val
                                                else:
                                                    invite_url = val
                                        else:
                                            if any((k in name_lower for k in ['steam', 'логин', 'login', 'аккаунт'])):
                                                if 'http' not in val and (not steam_login):
                                                        steam_login = val
                                            else:
                                                if any((k in name_lower for k in ['username', 'получател', 'telegram', 'телеграм', 'юзер'])):
                                                    if not username:
                                                        username = extract_telegram_username(val)
                                                else:
                                                    if any((k in name_lower for k in ['ссылка', 'профиль'])):
                                                        if 's.team/p/' in val:
                                                            invite_url = val
                                                        else:
                                                            if 'steamcommunity.com' in val:
                                                                profile_url = val
                                                            else:
                                                                if not invite_url:
                                                                    invite_url = val
                    if not username and (not invite_url) and (not steam_login) and options:
                                    first_val = str(options[0].get('user_data') or '').strip()
                                    if 's.team/p/' in first_val:
                                        invite_url = first_val
                                    else:
                                        if 'steamcommunity.com' in first_val:
                                            profile_url = first_val
                                        else:
                                            if '@' in first_val or 't.me/' in first_val:
                                                username = extract_telegram_username(first_val)
                                            else:
                                                if len(first_val) < 32 and ' ' not in first_val:
                                                        steam_login = first_val
                    own_stock = False
                    item_type = None
                    payload_params = {}
                    if matching_cl is None:
                        offer_col = Product.digiseller_id if marketplace == 'digiseller' else Product.ggsel_offer_id
                        own_stock = (await db.execute(select(Product.id).where(offer_col == item_id).limit(1))).first() is not None
        try:
            if own_stock or (matching_cl is None and (not supplier_modules.available())):
                item_type = None
            else:
                item_type, payload_params = await cls._resolve_ggsel_order_payload(db=db, order=order, order_details={'options': options}, matching_cl=matching_cl, buyer_username=username, steam_login=steam_login, invite_url=invite_url, profile_url=profile_url, prod_name=prod_name, unit_goods=unit_goods, cnt_goods=cnt_goods, total_amount=total_amount, options=options, username=username)
                if payload_params.get('error'):
                    raise ValueError(str(payload_params['error']))
        except ValueError as ve:
            order.requires_manual = True
            order.status = OrderStatus.REQUIRES_MANUAL.value
            order.error_message = str(ve)
            await db.commit()
            try:
                await TelegramNotifier.notify_manual_fulfillment_required(marketplace=order.marketplace, order_id=order.external_order_id or str(order.id), product_name=order.product_name or tr('Товар'), reason=str(ve))
            except Exception as tge:
                logger.warning(f'Failed to send manual fulfillment Telegram notification: {tge}', exc_info=True)
            else:
                pass
        if not item_type and (not payload_params):
            offer_col = Product.digiseller_id if marketplace == 'digiseller' else Product.ggsel_offer_id
            stmt_p = select(Product).where(offer_col == item_id)
            res_p = await db.execute(stmt_p)
            prod = res_p.scalar_one_or_none()
            if prod:
                by_plugin = await order_sync_watcher_plugins.try_plugin_delivery(db, order, prod, marketplace=marketplace, quantity=int(cnt_goods) or 1, options=options, force=force)
                if by_plugin is not None:
                    return by_plugin
                else:
                    return await cls._claim_and_send_stock(db, order, marketplace, prod.id, int(cnt_goods) or 1)
            else:
                no_lot_msg = tr('Заказ {order_id} не относится ни к одному нашему лоту (товар: {product}). Автовыдача невозможна. Требуется ручная выдача.', order_id=order.external_order_id or order.id, product=order.product_name or tr('неизвестен'))
                order.requires_manual = True
                order.status = OrderStatus.REQUIRES_MANUAL.value
                order.error_message = no_lot_msg
                await db.commit()
                try:
                    await TelegramNotifier.notify_manual_fulfillment_required(marketplace=order.marketplace, order_id=order.external_order_id or str(order.id), product_name=order.product_name or tr('Товар'), reason=no_lot_msg)
                except Exception as tge:
                    logger.warning(f'Failed to send no-lot Telegram notification: {tge}', exc_info=True)
                    return False
                return False
        else:
            if marketplace == 'digiseller' and matching_cl is None:
                order.requires_manual = True
                order.status = OrderStatus.REQUIRES_MANUAL.value
                order.error_message = tr('Заказ Plati не относится к нашим лотам Plati. Требуется ручная выдача.')
                await db.commit()
                return False
            else:
                if not await cls._block_key_fulfillment_without_key_id(db, order, item_type, payload_params):
                    return False
                else:
                    if matching_cl and getattr(matching_cl, 'wholesale_cost_rub', None) and ('wholesale_rub' not in payload_params):
                                payload_params['wholesale_rub'] = float(matching_cl.wholesale_cost_rub)
                    if float(order.total_price or 0.0) <= 0.0:
                        logger.warning(f'[OrderSyncWatcher] GGsel order #{order.external_order_id} has total_price=0.0. Pausing auto-fulfillment.')
                        order.requires_manual = True
                        order.status = OrderStatus.REQUIRES_MANUAL.value
                        order.error_message = tr('Цена заказа не определена (0.0 ₽). Требуется ручная проверка.')
                        await db.commit()
                        return False
                    else:
                        if not item_type:
                            order.requires_manual = True
                            order.status = OrderStatus.REQUIRES_MANUAL.value
                            order.error_message = tr('Не удалось определить тип товара для автовыдачи. Требуется ручная выдача.')
                            await db.commit()
                            return False
                        else:
                            success, final_msg, err = await marketplace_delivery.engine().fulfill_order(db, order, item_type=item_type, payload_params=payload_params, force=force)
                            return success
    @classmethod
    async def _fulfill_funpay_from_stock(cls, db: AsyncSession, order: Order, account: MarketplaceAccount, order_details: Dict[str, Any]) -> Optional[bool]:
        # ***<module>.OrderSyncWatcher._fulfill_funpay_from_stock: Failure: Different control flow
        from app.services.stock_links import StockLinkError, funpay_stock_product
        try:
            product = await funpay_stock_product(db, account.id, order_details or {})
        except StockLinkError as e:
            order.status = OrderStatus.REQUIRES_MANUAL.value
            order.requires_manual = True
            order.error_message = tr('Склад: {e}', e=e)
            await db.commit()
            try:
                await TelegramNotifier.notify_manual_fulfillment_required(marketplace='funpay', order_id=order.external_order_id or str(order.id), product_name=order.product_name or tr('Товар'), reason=order.error_message)
            except Exception as tge:
                logger.warning(f'Failed to send manual fulfillment Telegram notification: {tge}', exc_info=True)
            else:
                pass
        if product is None:
            return
        else:
            if order_details.get('summary'):
                order.product_name = order_details['summary']
            qty = int(order_details.get('quantity') or 1)
            by_plugin = await order_sync_watcher_plugins.try_plugin_delivery(db, order, product, marketplace='funpay', quantity=qty, details=order_details)
            if by_plugin is not None:
                return by_plugin
            else:
                return await cls._claim_and_send_stock(db, order, 'funpay', product.id, qty)
    @classmethod
    async def _claim_and_send_stock(cls, db: AsyncSession, order: Order, marketplace: str, product_id: int, quantity: int) -> bool:
        order_res, stock_payload, claimed_now = await DeliveryEngine.process_order_claim(db, external_order_id=order.external_order_id, marketplace=marketplace, product_id=product_id, customer_name=order.customer_name, total_price=order.total_price, currency='RUB', quantity=quantity, marketplace_account_id=order.marketplace_account_id)
        if order_res.status not in (OrderStatus.DELIVERED.value, OrderStatus.COMPLETED.value) or not stock_payload:
            return False
        else:
            if not claimed_now:
                return True
            else:
                return await cls._send_stock_key_to_buyer(db, order_res, stock_payload)
    @classmethod
    async def _send_stock_key_to_buyer(cls, db: AsyncSession, order: Order, payload: str) -> bool:
        delivered_ok = await marketplace_delivery.engine()._deliver_to_marketplace(db, order, payload)
        if delivered_ok:
            order.status = OrderStatus.COMPLETED.value
            order.requires_manual = False
            order.error_message = None
            await db.commit()
            return True
        else:
            reason = tr('Ключ со склада списан, но не доставлен покупателю: ошибка отправки сообщения в чат {marketplace}', marketplace=order.marketplace)
            order.status = OrderStatus.REQUIRES_MANUAL.value
            order.requires_manual = True
            order.error_message = reason
            await db.commit()
            try:
                await TelegramNotifier.notify_manual_fulfillment_required(marketplace=order.marketplace, order_id=order.external_order_id or str(order.id), product_name=order.product_name or tr('Товар'), reason=tr('{reason}\n\nКлюч для ручной выдачи:\n{payload}', reason=reason, payload=payload))
            except Exception as tge:
                logger.warning(f'Failed to send stock delivery failure Telegram alert: {tge}', exc_info=True)
                return False
            return False
    @classmethod
    def _extract_buyer_identifiers(cls, order_details: Dict[str, Any], order: Order) -> tuple[str, str]:
        buyer_username = ''
        buyer_steam_login = ''
        for p_name, p_val in order_details.get('params', {}).items():
            if any((k in p_name for k in ['юзер', 'user', 'профиль', 'получател', 'tg', 'telegram'])):
                u_clean = p_val.split('/')[(-1)].lstrip('@').strip()
                if u_clean:
                    buyer_username = u_clean
            else:
                if any((k in p_name for k in ['steam', 'логин', 'login'])):
                    buyer_steam_login = p_val.strip()
        if not buyer_username or not buyer_steam_login:
            for msg in order_details.get('messages', []):
                m_clean = msg.strip()
                if '@' in m_clean or 't.me/' in m_clean:
                    parts = m_clean.replace('t.me/', ' ').split()
                    for p in parts:
                        if p.startswith('@') or len(p) >= 4:
                            buyer_username = p.lstrip('@').strip()
                            break
                else:
                    if not buyer_steam_login and len(m_clean) < 32 and (' ' not in m_clean):
                                buyer_steam_login = m_clean
        buyer_username = buyer_username or (order.customer_name or '').lstrip('@').strip()
        buyer_steam_login = buyer_steam_login or (order.customer_name or '').strip()
        return (buyer_username, buyer_steam_login)
    @classmethod
    async def _extract_fulfillment_params(cls, order_data: Dict[str, Any], marketplace: str='ggsel', matching_cl: Optional[ClonedLot]=None, db: Optional[AsyncSession]=None) -> tuple[Optional[str], Dict[str, Any]]:
        # ***<module>.OrderSyncWatcher._extract_fulfillment_params: Failure: Different control flow
        mock_order = SimpleNamespace(product_name=order_data.get('product_name') or order_data.get('name') or '', customer_name=order_data.get('customer_name') or '', marketplace=marketplace, external_order_id=order_data.get('external_order_id') or order_data.get('id') or 'TEST-ORD')
        options = order_data.get('custom_options') or order_data.get('options') or []
        invite_url = ''
        profile_url = ''
        for opt in options:
            val = str(opt.get('user_data') or opt.get('value') or '').strip()
            if 's.team/p/' in val:
                invite_url = val
            else:
                if 'steamcommunity.com' in val:
                    profile_url = val
        matching_cl = matching_cl or order_data.get('matching_cl')
        if not matching_cl and order_data.get('app_id'):
                matching_cl = SimpleNamespace(nova_item_id=str(order_data.get('app_id')), item_id=str(order_data.get('app_id')), category_type='steam_gifts', game_name=order_data.get('game_name', ''), lot_region=order_data.get('region', ''), nova_key_id=None, source_lot_title=order_data.get('product_name', ''))
        return await cls._resolve_ggsel_order_payload(db=db, order=mock_order, order_details=order_data, matching_cl=matching_cl, buyer_username=order_data.get('buyer_username') or '', steam_login=order_data.get('steam_login') or '', invite_url=invite_url, profile_url=profile_url, prod_name=mock_order.product_name, unit_goods='', cnt_goods=float(order_data.get('count') or 1.0), total_amount=float(order_data.get('total_amount') or 0.0), options=options)
    @classmethod
    async def _resolve_ggsel_order_payload(cls, db: AsyncSession, order: Order, order_details: Dict[str, Any], matching_cl: Optional[ClonedLot], buyer_username: str, steam_login: str, invite_url: str, profile_url: str, prod_name: str, unit_goods: str, cnt_goods: float, total_amount: float, options: List[Dict[str, Any]], username: str='') -> tuple[Optional[str], Dict[str, Any]]:
        # irreducible cflow, using cdg fallback
        # ***<module>.OrderSyncWatcher._resolve_ggsel_order_payload: Failure: Compilation Error
        item_type = 'key'
        payload_params = {}
        nova_item = matching_cl.nova_item_id if matching_cl else ''
        prod_lower = (prod_name or '').lower()
        lot_title_lower = (matching_cl.source_lot_title or '').lower() if matching_cl else ''
        title_check = f'{prod_lower} {lot_title_lower}'.strip()
        is_tg_stars_order = nova_item and nova_item.startswith('tg-stars') or unit_goods == '★' or is_telegram_stars_product(title_check)
        is_tg_prem_order = nova_item and (nova_item.startswith('tg-premium') or nova_item.startswith('tg-prem')) or is_telegram_premium_product(title_check)
        if is_tg_stars_order:
            item_type = 'telegram_stars'
            stars_num = None
            qty = max(1, int(cnt_goods or 1))
            is_unit = False
            if matching_cl and getattr(matching_cl, 'is_unit_rate', False):
                is_unit = True
            else:
                if nova_item in ['tg-stars-unit', 'tg-stars-custom']:
                    is_unit = True
                else:
                    if unit_goods == '★' or 'цена за 1 звезду' in title_check or 'цена за' in title_check:
                        is_unit = True
            if is_unit:
                stars_num = int(cnt_goods)
                if matching_cl and matching_cl.custom_options:
                        resolved_var = resolve_selected_variant(matching_cl, options, order=order)
                        if resolved_var:
                            if 'stars' in resolved_var:
                                stars_num = int(resolved_var['stars']) * qty
                            else:
                                v_text = str(resolved_var.get('title_ru') or resolved_var.get('title') or '')
                                m_d = re.search('(\\d+)', v_text)
                                if m_d:
                                    stars_num = int(m_d.group(1)) * qty
                        if stars_num is None and matching_cl:
                                m_item = re.search('tg-stars-(\\d+)$', str(matching_cl.nova_item_id or ''))
                                if m_item:
                                    stars_num = int(m_item.group(1)) * qty
                                else:
                                    if matching_cl.source_lot_title:
                                        s_title = matching_cl.source_lot_title.lower()
                                        if 'выбор пакета' not in s_title and 'цена за' not in s_title and ('1 звезд' not in s_title):
                                                    m_title = re.search('(\\d+)\\s*(?:шт|stars|зв[её]зд)', s_title)
                                                    if m_title:
                                                        stars_num = int(m_title.group(1)) * qty
                        if stars_num is None and 'выбор' not in prod_lower and ('50–2500' not in prod_lower) and ('цена за' not in prod_lower) and ('1 звезд' not in prod_lower):
                                            m_p = re.search('(\\d+)\\s*(?:шт|stars|зв[её]зд)', prod_lower)
                                            if m_p:
                                                stars_num = int(m_p.group(1)) * qty
                    if stars_num is None or stars_num <= 0:
                        err_msg = tr('Не удалось определить количество Telegram Stars. Требуется ручная выдача.')
                        if order is not None:
                            order.requires_manual = True
                            order.status = OrderStatus.REQUIRES_MANUAL.value
                            order.error_message = err_msg
                        return (item_type, {'username': buyer_username or username, 'stars': None, 'error': err_msg})
                    else:
                        payload_params = {'username': buyer_username or username, 'stars': stars_num, 'cnt_goods': stars_num}
                        return (item_type, payload_params)
            if is_tg_prem_order:
                item_type = 'telegram_premium'
                months = None
                if matching_cl and matching_cl.custom_options:
                        resolved_var = resolve_selected_variant(matching_cl, options, order=order)
                        if resolved_var:
                            if 'months' in resolved_var:
                                months = int(resolved_var['months'])
                            else:
                                v_text = str(resolved_var.get('title_ru') or resolved_var.get('title') or '')
                                m_m = re.search('(\\d+)\\s*мес', v_text, re.IGNORECASE)
                                if m_m:
                                    months = int(m_m.group(1))
                        if months is None and matching_cl:
                                m_item = re.search('tg-prem-(\\d+)$', str(matching_cl.nova_item_id or ''))
                                if m_item:
                                    months = int(m_item.group(1))
                                else:
                                    if matching_cl.source_lot_title:
                                        s_title = matching_cl.source_lot_title.lower()
                                        if 'выбор срока' not in s_title and '3/6/12' not in s_title:
                                                m_title = re.search('(\\d+)\\s*мес', s_title)
                                                if m_title:
                                                    months = int(m_title.group(1))
                        if months is None:
                            if 'выбор срока' not in prod_lower and '3/6/12' not in prod_lower:
                                    m_p = re.search('(\\d+)\\s*мес', prod_lower)
                                    if m_p:
                                        months = int(m_p.group(1))
                        if months is None or months not in (3, 6, 12):
                            err_msg = tr('Не удалось определить период Telegram Premium. Требуется ручная выдача.')
                            if order is not None:
                                order.requires_manual = True
                                order.status = OrderStatus.REQUIRES_MANUAL.value
                                order.error_message = err_msg
                            return (item_type, {'username': buyer_username or username, 'months': None, 'error': err_msg})
                        else:
                            payload_params = {'username': buyer_username or username, 'months': months}
                            return (item_type, payload_params)
                if nova_item and 'steam-topup' in nova_item or ('пополнение' in prod_lower and 'steam' in prod_lower) or ('steam' in prod_lower and 'пополнение' in prod_lower):
                    item_type = 'steam_topup'
                    amount, curr, amount_err = resolve_steam_topup_amount([matching_cl.game_name, matching_cl.source_lot_title, prod_name] if matching_cl else [prod_name], cnt_goods=cnt_goods, unit_goods=unit_goods)
                    if amount_err and order is not None:
                            order.requires_manual = True
                            order.status = OrderStatus.REQUIRES_MANUAL.value
                            order.error_message = amount_err
                    payload_params = {'steam_login': steam_login, 'amount': amount, 'currency': curr, 'amount_error': amount_err}
                    return (item_type, payload_params)
                else:
                    is_mobile_lot = bool(matching_cl and getattr(matching_cl, 'category_type', None) == 'mobile')
                    is_gift_card = not is_mobile_lot and ('card' in str(nova_item).lower() or (matching_cl and getattr(matching_cl, 'category_type', None) in ('giftcards', 'giftcard', 'gift_card', 'cards')) or (matching_cl and any((w in (matching_cl.source_lot_title or '').lower() for w in ['карт', 'gift card', 'giftcard']))) or ('подарочн' in prod_lower and 'карт' in prod_lower or ('gift card' in prod_lower)))
                    if is_gift_card:
                        cid = str(nova_item or getattr(matching_cl, 'lot_category', '') or '').replace('gc-', '').strip()
                        card_id = resolved_var = None
                        if matching_cl:
                            resolved_var = resolve_selected_variant(matching_cl, options, order=order)
                            if (set_params := card_set.payload_params(cid, resolved_var, int(cnt_goods) or 1, order)):
                                return ('giftcard', set_params)
                            else:
                                if resolved_var:
                                    card_id, cid = (resolved_var.get('card_id'), card_set.category_of(resolved_var, cid))
                        if not card_id and (not resolved_var) and matching_cl and matching_cl.nova_key_id:
                                        card_id = str(matching_cl.nova_key_id)
                        if cid and (not card_id):
                                selected_variant_text = ''
                                if options:
                                    for opt in options:
                                        v_val = str(opt.get('user_data') or opt.get('variant') or opt.get('variant_title') or '').strip()
                                        opt_name = str(opt.get('name') or opt.get('title') or '').lower()
                                        if v_val and any((w in opt_name for w in ['номинал', 'карта', 'card', 'denomination', 'region'])):
                                                selected_variant_text = v_val
                                                break
                                        if v_val and (not selected_variant_text):
                                                selected_variant_text = v_val
                                if selected_variant_text:
                                    try:
                                        nova_client = marketplace_delivery.engine().get_nova_client()
                                        cards_list = await titled_offers(nova_client, cid)
                                        norm_text = re.sub('\\s+', ' ', selected_variant_text.strip().lower())
                                        for c in cards_list:
                                            c_name = re.sub('\\s+', ' ', (c.get('name') or c.get('title') or '').strip().lower())
                                            if norm_text == c_name:
                                                card_id = str(c.get('card_id') or c.get('id'))
                                                break
                                    except Exception as e:
                                        logger.warning(f'Could not resolve giftcard card_id for cid={cid}: {e}', exc_info=True)
                        if not card_id:
                            err_msg = tr('Не удалось точно определить номинал карты (card_id) для заказа #{external_order_id} (категория={cid}, опции={options}). Автовыдача заблокирована во избежание недовыдачи. Требуется ручная выдача.', external_order_id=order.external_order_id, cid=cid, options=options)
                            if order:
                                order.requires_manual = True
                                order.status = OrderStatus.REQUIRES_MANUAL.value
                                order.error_message = err_msg
                            raise ValueError(err_msg)
                        else:
                            return ('giftcard', {'category_id': cid, 'card_id': card_id, 'quantity': int(cnt_goods) or 1})
                    else:
                        if matching_cl and (getattr(matching_cl, 'category_type', None) in ['mobile', 'mobile_topup', 'topup'] or (getattr(matching_cl, 'lot_category', None) in ['mobile', 'mobile_topup', 'topup']) or (nova_item and 'topup' in str(nova_item) and ('steam' not in str(nova_item)) or (str(nova_item) in ['pubg_mobile', 'free_fire', 'mobile_legends', '8_ball_pool', 'genshin_impact', 'brawl_stars', 'pokemon_unite', 'pokemon_unite_ph']))):
                            raw_fields = {}
                            for opt in options:
                                val = str(opt.get('user_data') or '').strip()
                                name_l = str(opt.get('name') or '').lower()
                                if not val or is_package_choice_title(name_l):
                                    continue
                                else:
                                    if any((x in name_l for x in ['zone', 'server', 'сервер', 'зона'])):
                                        raw_fields['zone_id'] = val
                                    else:
                                        if any((x in name_l for x in ['password', 'пароль', 'pass'])):
                                            raw_fields['password'] = val
                                            continue
                                        else:
                                            if any((x in name_l for x in ['email', 'почта', 'логин', 'login'])):
                                                raw_fields['email'] = val
                                                continue
                                            else:
                                                if any((x in name_l for x in ['id', 'uid', 'айди', 'ид', 'player'])):
                                                    raw_fields['player_id'] = val
                                                    continue
                                                else:
                                                    pid, zid = TopupBuyerFields.parse_buyer_id_from_message(val, bare_alnum=False) or (None, None)
                                                    if pid and 'player_id' not in raw_fields:
                                                            raw_fields['player_id'] = pid
                                                    if zid and 'zone_id' not in raw_fields:
                                                            raw_fields['zone_id'] = zid
                            normalized = TopupBuyerFields.normalize_topup_fields(str(nova_item), raw_fields)
                            normalized.update(map_order_options_to_nova_fields(str(nova_item), options))
                            offer_id = ''
                            if matching_cl:
                                resolved_var = resolve_selected_variant(matching_cl, options, order=order)
                                if resolved_var:
                                    if not resolved_var.get('offer_id'):
                                        raise ValueError(tr('Не удалось определить пакет пополнения для заказа #{external_order_id} (вариант {value!r} без offer_id). Автовыдача заблокирована. Требуется ручная выдача.', external_order_id=order.external_order_id, value=resolved_var.get('title_ru') or resolved_var.get('title')))
                                    else:
                                        offer_id = str(resolved_var['offer_id'])
                                else:
                                    if matching_cl.nova_key_id:
                                        offer_id = str(matching_cl.nova_key_id)
                            item_type = 'mobile'
                            payload_params = {'category_id': nova_item, 'offer_id': offer_id, 'fields': normalized}
                            if matching_cl and offer_id:
                                    try:
                                        addons = resolve_addons(matching_cl.custom_options, options)
                                    except ValueError as ve:
                                        if order:
                                            order.requires_manual = True
                                            order.status = OrderStatus.REQUIRES_MANUAL.value
                                            order.error_message = tr('Заказ #{external_order_id}: {ve}', external_order_id=order.external_order_id, ve=ve)
                                        raise ValueError(tr('Заказ #{order_id}: {ve}', order_id=getattr(order, 'external_order_id', ''), ve=ve)) from ve
                                    if addons:
                                        main_label = (resolved_var or {}).get('title_ru') if matching_cl else None
                                        payload_params['topup_items'] = topup_items(offer_id, main_label or offer_id, addons)
                            return (item_type, payload_params)
                        else:
                            is_steam_game = matching_cl and getattr(matching_cl, 'category_type', None) in ['steam_gifts', 'steam_gift', 'gift', 'gifts'] or (nova_item and nova_item.startswith('steam-') and ('topup' in nova_item) and ('card' not in nova_item) or ('gift' in prod_lower) and ('card' not in prod_lower) or ('гифт' in lot_title_lower) and ('карт' not in lot_title_lower) or ('гифт' in lot_title_lower) or ('карт' not in lot_title_lower))
                            if is_steam_game:
                                item_type = 'steam_gift'
                                app_id = 0
                                if nova_item:
                                    m_app = re.search('(\\d+)', str(nova_item))
                                    if m_app:
                                        app_id = int(m_app.group(1))
                                legacy_item_id = getattr(matching_cl, 'item_id', None)
                                if not app_id and legacy_item_id:
                                        m_app2 = re.search('(\\d+)', str(legacy_item_id))
                                        if m_app2:
                                            app_id = int(m_app2.group(1))
                                sub_id = 0
                                reg = None
                                resolved_var = None
                                if matching_cl:
                                    resolved_var = resolve_selected_variant(matching_cl, options, order=order)
                                    if resolved_var:
                                        if resolved_var.get('region_code') or resolved_var.get('region'):
                                            reg = resolved_var.get('region_code') or resolved_var.get('region')
                                        if resolved_var.get('sub_id'):
                                            try:
                                                sub_id = int(resolved_var['sub_id'])
                                            except (TypeError, ValueError):
                                                logger.warning(f"[OrderSyncWatcher] Non-numeric gift sub_id {resolved_var.get('sub_id')!r}; using the lot\'s")
                                if not sub_id and (not resolved_var) and matching_cl and matching_cl.nova_key_id:
                                                try:
                                                    sub_id = int(matching_cl.nova_key_id)
                                                except (TypeError, ValueError):
                                                    sub_id = 0
                                if not reg and matching_cl and getattr(matching_cl, 'lot_region', None):
                                            reg = getattr(matching_cl, 'lot_region', None)
                                if not reg and matching_cl and (not resolved_var):
                                            reg = single_region_of_lot(getattr(matching_cl, 'target_lot_id', None))
                                if not reg:
                                    raise ValueError(tr('Не удалось определить регион подарка для заказа #{external_order_id}: его нет ни в выбранном варианте, ни в лоте. Автовыдача заблокирована. Требуется ручная выдача.', external_order_id=order.external_order_id))
                                else:
                                    if not sub_id and options and app_id:
                                                for opt in options:
                                                    opt_val = str(opt.get('user_data') or opt.get('variant') or opt.get('variant_title') or '').strip()
                                                    opt_name = str(opt.get('name') or opt.get('title') or '').lower()
                                                    if opt_val and any((w in opt_name for w in ['издание', 'edition'])):
                                                            try:
                                                                from app.services.key_offer_class import extract_clean_edition_name
                                                                nova_client = marketplace_delivery.engine().get_nova_client()
                                                                ed = await nova_client.get_steam_game_editions(app_id)
                                                                offers = ed.get('offers', [])
                                                                game_name_val = getattr(matching_cl, 'game_name', '') if matching_cl else ''
                                                                if not isinstance(game_name_val, str):
                                                                    game_name_val = ''
                                                                candidate_offers = []
                                                                for off in offers:
                                                                    off_name = (off.get('name') or '').strip()
                                                                    clean_name = extract_clean_edition_name(off_name, game_name_val)
                                                                    if opt_val.lower() == clean_name.lower() or opt_val.lower() in off_name.lower() or clean_name.lower() in opt_val.lower():
                                                                        candidate_offers.append(off)
                                                                if candidate_offers:
                                                                    matched_off = None
                                                                    for cand in candidate_offers:
                                                                        cand_regs = [r.get('region', '').upper() for r in cand.get('regions', []) if float(r.get('price') or 0.0) > 0]
                                                                        if reg and reg.upper() in cand_regs:
                                                                                matched_off = cand
                                                                                break
                                                                    if matched_off:
                                                                        sub_id = int(matched_off.get('sub_id') or matched_off.get('id') or 0)
                                                            except Exception as e:
                                                                logger.warning(f'Could not resolve sub_id from edition option {opt_val}: {e}', exc_info=True)
                                                            else:
                                                                pass
                                    if not sub_id:
                                        raise ValueError(tr('Не удалось определить издание (sub_id) подарка для заказа #{external_order_id}. Автовыдача заблокирована. Требуется ручная выдача.', external_order_id=order.external_order_id))
                                    else:
                                        if not invite_url and profile_url:
                                            raise ValueError(tr('Получена ссылка на профиль Steam ({profile_url}) вместо ссылки-приглашения (s.team/p/...). Автоматическая отправка гифта возможна только по ссылке-приглашению s.team/p/...', profile_url=profile_url))
                                        else:
                                            payload_params = {'invite_url': invite_url, 'app_id': app_id, 'sub_id': sub_id, 'region': reg}
                                            return (item_type, payload_params)
                            else:
                                if nova_item:
                                    item_type = 'key'
                                    resolved_key_id = None
                                    resolved_var = None
                                    if matching_cl:
                                        resolved_var = resolve_selected_variant(matching_cl, options, order=order)
                                        if resolved_var and resolved_var.get('key_id'):
                                            resolved_key_id = str(resolved_var['key_id'])
                                        else:
                                            if not resolved_var and matching_cl.nova_key_id:
                                                    resolved_key_id = matching_cl.nova_key_id
                                    resolved_items = []
                                    strict_key = getattr(order, 'marketplace', '') == 'digiseller' and bool(resolved_key_id)
                                    try:
                                        nova_client = marketplace_delivery.engine().get_nova_client()
                                        offers = {} if strict_key else await nova_client.get_gamekey_offers(nova_item)
                                        available_keys = offers.get('keys', [])
                                        if available_keys:
                                            user_opt_texts = []
                                            if options:
                                                for opt in options:
                                                    ud = str(opt.get('user_data') or opt.get('variant') or opt.get('value') or opt.get('variant_title') or opt.get('title') or '').strip()
                                                    if ud:
                                                        user_opt_texts.append(ud)
                                            g_name = matching_cl.game_name if matching_cl else order.product_name or ''
                                            candidate_input = options if options else user_opt_texts
                                            resolved_items = resolve_all_gamekeys(available_keys=available_keys, user_texts=candidate_input if candidate_input else order.product_name or '', game_name=g_name)
                                            if not resolved_items and resolved_key_id:
                                                    matched_single = next((k for k in available_keys if str(k.get('key_id')) == str(resolved_key_id)), None)
                                                    if matched_single:
                                                        resolved_items = [{'key_id': str(resolved_key_id), 'name': matched_single.get('name') or matched_single.get('version') or str(resolved_key_id), 'type': matched_single.get('type', 'gamekey')}]
                                            if not resolved_items:
                                                logger.warning(f'Could not safely resolve key(s) for order #{order.external_order_id} (game={nova_item}, user_options={user_opt_texts}). Auto-fulfillment paused.')
                                            else:
                                                resolved_key_id = resolved_items[0]['key_id']
                                    except Exception as ex:
                                        logger.warning(f'Error resolving key_id for {nova_item}: {ex}', exc_info=True)
                                    if resolved_var and (not resolved_items) and (not resolved_key_id):
                                        raise ValueError(tr('Не удалось определить ключ для заказа #{external_order_id}: у выбранного варианта нет key_id. Автовыдача заблокирована. Требуется ручная выдача.', external_order_id=order.external_order_id))
                                    else:
                                        key_items_payload = resolved_items if resolved_items else [{'key_id': resolved_key_id, 'name': order.product_name or tr('Лицензионный ключ')}] if resolved_key_id else []
                                        payload_params = {'game_id': nova_item, 'key_id': resolved_key_id, 'key_items': key_items_payload, 'quantity': int(cnt_goods) or 1}
                                        return (item_type, payload_params)
                            except ValueError as ve:
                                    err_msg = str(ve)
                                    if order is not None:
                                        order.requires_manual = True
                                        order.status = OrderStatus.REQUIRES_MANUAL.value
                                        order.error_message = err_msg
                                    return (item_type, {'username': buyer_username or username, 'stars': None, 'error': err_msg})
                            except ValueError as ve:
                                    err_msg = str(ve)
                                    if order is not None:
                                        order.requires_manual = True
                                        order.status = OrderStatus.REQUIRES_MANUAL.value
                                        order.error_message = err_msg
                                    return (item_type, {'username': buyer_username or username, 'months': None, 'error': err_msg})
    @classmethod
    async def _resolve_funpay_order_payload(cls, db: AsyncSession, order: Order, order_details: Dict[str, Any]) -> tuple[Optional[str], Dict[str, Any]]:
        # irreducible cflow, using cdg fallback
        # ***<module>.OrderSyncWatcher._resolve_funpay_order_payload: Failure: Compilation Error
        async def _manual(reason: str=0, **db) -> tuple[Optional[str], Dict[str, Any]]:
            # ***<module>.OrderSyncWatcher._resolve_funpay_order_payload._manual: Failure: Different control flow
            order.status = OrderStatus.REQUIRES_MANUAL.value
            order.requires_manual = True
            order.error_message = reason
            await db.commit()
            try:
                await TelegramNotifier.notify_manual_fulfillment_required(marketplace=order.marketplace, order_id=order.external_order_id or str(order.id), product_name=order.product_name or tr('Товар'), reason=reason)
                return (None, {})
            except Exception as tge:
                logger.warning(f'Failed to send manual fulfillment Telegram notification: {tge}', exc_info=True)
            cl_lot, meta = await find_funpay_lot(db, getattr(order, 'marketplace_account_id', None), order_details)
            if not cl_lot or not meta:
                return await _manual(tr('Заказ FunPay не относится к нашим лотам FunPay (нет funpay_meta)'))
                if not getattr(order, 'cloned_lot_id', None):
                    order.cloned_lot_id = cl_lot.id
                if not order.external_product_id and getattr(cl_lot, 'target_lot_id', None):
                        order.external_product_id = str(cl_lot.target_lot_id)
                if order_details.get('summary'):
                    order.product_name = order_details['summary']
                item_type, params, missing = build_payload(meta, order_details)
                    if missing:
                        if order.status != OrderStatus.WAITING_BUYER_INPUT.value:
                            logger.info(f'[OrderSyncWatcher] FunPay order #{order.external_order_id} waits for: {missing.what}')
                        order.status = OrderStatus.WAITING_BUYER_INPUT.value
                        order.error_message = tr('Ждём от покупателя: {what}', what=missing.what)
                        await db.commit()
                        try:
                            from app.services.buyer_chat_assistant import BuyerChatAssistant
                            await BuyerChatAssistant.handle_missing_input(db, order, meta, getattr(cl_lot, 'game_name', '') or '', list(order_details.get('messages') or []))
                            return (None, {})
                        except Exception as e:
                            logger.warning(f'[OrderSyncWatcher] FunPay reminder for #{order.external_order_id} failed: {e}')
                    else:
                        return (item_type, params)
                except OrderNeedsManual as e:
                        return await _manual(str(e))
    @classmethod
    async def _process_single_funpay_order(cls, db: AsyncSession, account: MarketplaceAccount, connector: Any, fo: Dict[str, Any], known: Optional[Dict[str, Order]]=None) -> tuple[bool, bool, Optional[str]]:
        # ***<module>.OrderSyncWatcher._process_single_funpay_order: Failure: Compilation Error
        ext_id = str(fo.get('external_order_id') or '').strip().lstrip('#')
        if not ext_id:
            return (False, False, None)
        else:
            if known is not None:
                order = known.get(ext_id)
            else:
                stmt = select(Order).where(Order.marketplace == 'funpay', (Order.external_order_id == ext_id) | (Order.external_order_id == f'#{ext_id}') | (Order.external_order_id == f'fp-{ext_id}'))
                res = await db.execute(stmt)
                order = res.scalar_one_or_none()
            status_raw = fo.get('status', 'pending')
            raw_date_str = fo.get('order_date_str')
            parsed_fo_created = fo.get('created_at')
            if isinstance(parsed_fo_created, str):
                order_time = parse_order_date(parsed_fo_created)
            else:
                if isinstance(parsed_fo_created, datetime):
                    order_time = parsed_fo_created if parsed_fo_created.tzinfo else parsed_fo_created.replace(tzinfo=MSK_TIMEZONE).astimezone(timezone.utc)
                else:
                    order_time = None
            if not order_time and raw_date_str:
                    order_time = parse_funpay_date(raw_date_str, default_dt=None)
                    if order_time:
                        if order_time.tzinfo is None:
                            order_time = order_time.replace(tzinfo=MSK_TIMEZONE)
                        order_time = order_time.astimezone(timezone.utc)
            is_new = False
            if not order:
                order = Order(external_order_id=ext_id, marketplace='funpay', marketplace_account_id=account.id, customer_name=fo.get('customer_name', tr('Покупатель')), product_name=fo.get('title', tr('Товар FunPay')), subcategory=fo.get('subcategory'), order_date_str=fo.get('order_date_str'), total_price=float(fo.get('price') or 0.0), currency='RUB', status=status_raw, created_at=order_time or datetime.now(timezone.utc))
                pre_panel = mark_pre_panel_order(order, account, order_time)
                if not await commit_new_order(db, order):
                    return (False, False, None)
                else:
                    is_new = True
                    if pre_panel:
                        return (True, False, None)
                    else:
                        try:
                            await ws_manager.broadcast('new_order', {'order_id': order.id, 'external_order_id': ext_id, 'marketplace': 'funpay', 'product_name': order.product_name, 'price': order.total_price, 'currency': 'RUB', 'customer': order.customer_name})
                        except Exception as wse:
                            logger.warning(f'Error broadcasting new_order: {wse}', exc_info=True)
                            pass
                        try:
                            await TelegramNotifier.notify_new_order(marketplace='funpay', order_id=ext_id, product_name=order.product_name or tr('Товар FunPay'), price=float(order.total_price or 0.0), currency='RUB', customer=order.customer_name or tr('Покупатель'), details=order_detail_lines(order, quantity=int(fo.get('quantity') or 1)))
                        except Exception as tge:
                            logger.warning(f'Failed to send Telegram new_order notification: {tge}', exc_info=True)
                        else:
                            pass
            else:
                rename = order.external_order_id.startswith('#') or order.external_order_id.startswith('fp-')
                updated = rename
                scraped_price = float(fo.get('price') or 0.0)
                if order.total_price == 0.0 or order.total_price is None:
                    if scraped_price > 0:
                        order.total_price = scraped_price
                        updated = True
                scraped_title = fo.get('title')
                if scraped_title and (not order.product_name or tr_startswith('Заказ FunPay #', order.product_name) or tr_is('Товар FunPay', order.product_name)):
                        order.product_name = scraped_title
                        updated = True
                scraped_subcat = fo.get('subcategory')
                if scraped_subcat and (not order.subcategory):
                        order.subcategory = scraped_subcat
                        updated = True
                scraped_cust = fo.get('customer_name')
                if scraped_cust and (not order.customer_name or tr_is('Покупатель', order.customer_name) or tr_is('Покупатель FunPay', order.customer_name)):
                        order.customer_name = scraped_cust
                        updated = True
                if fo.get('order_date_str') and (not order.order_date_str):
                        order.order_date_str = fo.get('order_date_str')
                        updated = True
                await reread_status(db, order)
                updated = apply_funpay_status(order, status_raw) or updated
                if updated:
                    order = await commit_funpay_order_update(db, order, ext_id, rename=rename)
            now = datetime.now(timezone.utc)
            age_seconds = 0.0
            if order_time is not None:
                effective_time = order_time
                age_seconds = (now - effective_time).total_seconds()
                if age_seconds > fulfillment_ttl_seconds(order.status):
                    if order.status in ('paid', 'paid_waiting_delivery', 'pending', OrderStatus.WAITING_BUYER_INPUT.value) and (not order.delivery_payload_delivered) and (not getattr(order, 'requires_manual', False)) and (order.status != OrderStatus.COMPLETED.value):
                                    age_min = int(age_seconds // 60)
                                    order.requires_manual = True
                                    order.status = OrderStatus.REQUIRES_MANUAL.value
                                    order.error_message = tr('Заказ старше 30 минут ({age_min} мин). Автосписание заблокировано во избежание дублирования ручной выдачи. Требуется ручная доставка.', age_min=age_min)
                                    await db.commit()
                                    logger.info(f'[OrderSyncWatcher] FunPay order #{ext_id} is {age_min}m old (>30m limit). Marked as requires_manual. Auto-fulfillment blocked.')
                    return (is_new, False, None)
            else:
                now_ts = time.time()
                last_tick = cls._last_successful_tick.get(account.id)
                fresh_tick = last_tick is not None and now_ts - last_tick <= 300.0
                row_created = order.created_at
                if row_created is not None and row_created.tzinfo is None:
                        row_created = row_created.replace(tzinfo=timezone.utc)
                recent_row = row_created is not None and (now - row_created).total_seconds() <= 300.0
                if (is_new or recent_row) and fresh_tick or (order.status in ('paid', 'paid_waiting_delivery', 'pending') and (not order.delivery_payload_delivered) and (not getattr(order, 'requires_manual', False)) and (order.status != OrderStatus.COMPLETED.value)):
                                    order.requires_manual = True
                                    order.status = OrderStatus.REQUIRES_MANUAL.value
                                    order.error_message = tr('Нет даты оплаты от площадки, свежесть заказа не подтверждена')
                                    await db.commit()
                                    logger.warning(f'[OrderSyncWatcher] FunPay order #{ext_id} has no payment date and cannot confirm freshness (is_new={is_new}, last_tick={last_tick}). Marked as REQUIRES_MANUAL.')
                    return (is_new, False, None)
            if order.status in ('paid', 'paid_waiting_delivery', 'pending', OrderStatus.WAITING_BUYER_INPUT.value) and status_raw in ('paid', 'paid_waiting_delivery') and (not order.delivery_payload_delivered) and (not getattr(order, 'requires_manual', False)) and ((getattr(order, 'retry_count', 0) or 0) < 3):
                if account.auto_delivery_enabled is False:
                    await hold_for_manual_delivery(db, order)
                    return (is_new, False, None)
                else:
                    order_details = await connector.fetch_order_details(ext_id)
                    if not order_details:
                        logger.info(f'[OrderSyncWatcher] FunPay order #{ext_id}: no details this pass, retrying later')
                        return (is_new, False, None)
                    else:
                        if order_details.get('price') and float(order_details['price']) > 0:
                                order.total_price = float(order_details['price'])
                                await db.commit()
                        if float(order.total_price or 0.0) <= 0.0:
                            logger.warning(f'[OrderSyncWatcher] FunPay order #{ext_id} has selling price {order.total_price} ₽. Pausing auto-fulfillment to protect against stub orders.')
                            order.requires_manual = True
                            order.status = OrderStatus.REQUIRES_MANUAL.value
                            order.error_message = tr('Цена заказа не определена (0.0 ₽, stub-заказ). Требуется ручная проверка.')
                            await db.commit()
                            return (is_new, False, None)
                        else:
                            stock_result = await cls._fulfill_funpay_from_stock(db, order, account, order_details)
                            if stock_result is not None:
                                return (is_new, stock_result, None)
                            else:
                                item_type, payload_params = await cls._resolve_funpay_order_payload(db, order, order_details)
                                if item_type:
                                    if not await cls._block_key_fulfillment_without_key_id(db, order, item_type, payload_params):
                                        return (is_new, False, None)
                                    else:
                                        success, _, _ = await marketplace_delivery.engine().fulfill_order(db, order, item_type=item_type, payload_params=payload_params, from_buyer_reply=order.status == OrderStatus.WAITING_BUYER_INPUT.value)
                                        if success:
                                            lot_id = str(order.product_id) if order.product_id else None
                                            return (is_new, True, lot_id)
            if 1800 <= age_seconds <= 7200 and (not order.delivery_payload_delivered) and (str(order.status).lower() not in [OrderStatus.COMPLETED.value, 'completed', 'delivered', 'closed', 'cancelled', 'refunded']) and (not BuyerNotificationService.delay_covered(order)) and (not BuyerNotificationService.is_within_working_hours()):
                                await BuyerNotificationService.send_buyer_delay_notice(db, order)
            return (is_new, False, None)
    @classmethod
    async def _known_funpay_orders(cls, db: AsyncSession, fp_orders: List[Dict[str, Any]]) -> Dict[str, Order]:
        codes = {str(fo.get('external_order_id') or '').strip().lstrip('#') for fo in fp_orders}
        codes.discard('')
        if not codes:
            return {}
        else:
            variants = [v for c in codes for v in [c, f'#{c}', f'fp-{c}']]
            rows = (await db.execute(select(Order).where(Order.marketplace == 'funpay', Order.external_order_id.in_(variants)))).scalars().all()
            known = {}
            for o in rows:
                code = o.external_order_id.removeprefix('fp-').lstrip('#')
                if code not in known or o.external_order_id == code:
                    known[code] = o
            return known
    @classmethod
    async def _sync_funpay_orders(cls, db: AsyncSession, account: MarketplaceAccount) -> tuple[int, int]:
        # irreducible cflow, using cdg fallback
        # ***<module>.OrderSyncWatcher._sync_funpay_orders: Failure: Compilation Error
        raw_key = decrypt_secret(account.credentials_encrypted)
        if not raw_key:
            return (0, 0)
        else:
            proxy = await account_proxy.proxy_url(db, account)
            connector = await cls._get_funpay_connector(account.id, raw_key, proxy)
            new_orders_cnt = fulfilled_cnt = 0
            fulfilled_lot_ids = set()
            now_ts = time.time()
            if not hasattr(cls, '_last_fp_balance_check'):
                cls._last_fp_balance_check = {}
            last_bal_check = cls._last_fp_balance_check.get(account.id, 0.0)
            if now_ts - last_bal_check > 120.0 or account.balance is None:
                cls._last_fp_balance_check[account.id] = now_ts
                try:
                    prof = await connector.get_profile_and_balance()
                    await funpay_auth_alert.observe_profile(account, prof)
                    if prof.get('authenticated') and prof.get('balance') is not None:
                            new_balance = float(prof['balance'])
                            changed = abs(new_balance - (account.balance or 0.0)) > 0.01 or account.currency != prof.get('currency', 'RUB') or (prof.get('username') and account.name != f"FunPay: {prof['username']}") or (prof.get('avatar_url') and account.avatar_url != prof['avatar_url'])
                            account.balance = new_balance
                            account.currency = prof.get('currency', 'RUB')
                            if prof.get('username'):
                                account.name = f"FunPay: {prof['username']}"
                            if prof.get('avatar_url'):
                                account.avatar_url = prof['avatar_url']
                            now_utc = datetime.now(timezone.utc)
                            last_sync = parse_order_date(account.last_sync_at)
                            periodic_sync_due = not last_sync or (now_utc - last_sync).total_seconds() > 300
                            if changed or periodic_sync_due:
                                account.last_sync_at = now_utc
                                await db.commit()
                except Exception as be:
                    logger.warning(f'[OrderSyncWatcher] FunPay balance check error: {be}', exc_info=True)
            try:
                full_scan = now_ts - cls._last_funpay_full_scan.get(account.id, 0.0) >= FUNPAY_FULL_SCAN_SECONDS
                fp_orders = await connector.fetch_all_orders(max_pages=10 if full_scan else 1)
                if full_scan and fp_orders:
                        cls._last_funpay_full_scan[account.id] = now_ts
                known = await cls._known_funpay_orders(db, fp_orders)
                for fo in fp_orders:
                    with log_context(order_id=fo.get('external_order_id') or fo.get('id'), marketplace='funpay'):
                        is_new, is_fulfilled, lot_id = await cls._process_single_funpay_order(db, account, connector, fo, known)
                    if is_new:
                        new_orders_cnt += 1
                    if is_fulfilled:
                        fulfilled_cnt += 1
                        if lot_id:
                            fulfilled_lot_ids.add(lot_id)
                cls._last_successful_tick[account.id] = time.time()
                if full_scan and fp_orders:
                        cls._catchup.pop(account.id, None)
                service_health.record_ok('funpay')
                service_health.record_ok(f'account_orders:{account.id}')
            except FunPayUnavailable as e:
                until = FunPayThrottle.blocked_until(FunPayThrottle.key(proxy)) if e.rate_limited else None
                if e.rate_limited:
                    at = datetime.fromtimestamp(until or time.time() + 60).strftime('%H:%M')
                    shown = tr('FunPay ограничил запросы, повтор в {at}', at=at)
                else:
                    shown = tr('FunPay не ответил{proxy}: {e}', proxy=tr(' (проверьте прокси)') if account.proxy_id else '', e=e)
                logger.warning(f'[OrderSyncWatcher] FunPay orders of account #{account.id} not read: {e}')
                service_health.record_error('funpay', tr('Аккаунт #{id}: {shown}', id=account.id, shown=shown))
                service_health.record_error(f'account_orders:{account.id}', shown)
            except Exception as e:
                logger.error(f'[OrderSyncWatcher] Error syncing FunPay orders for account #{account.id}: {e}', exc_info=True)
                service_health.record_error('funpay', tr('Аккаунт #{id}: {e}', id=account.id, e=e))
                service_health.record_error(f'account_orders:{account.id}', e)
                if account.id in cls._funpay_connectors:
                    broken = cls._funpay_connectors.pop(account.id)
                    try:
                        await broken.close()
                    except Exception:
                        logger.debug('[OrderSyncWatcher] Closing a broken FunPay connector failed', exc_info=True)
                    else:
                        pass
            heal_stmt = select(Order).where((Order.marketplace == 'funpay'), (Order.total_price == 0.0) | or_(*(Order.product_name.like(f'{form}%') for form in tr_forms('Заказ FunPay #'))) | Order.external_order_id.like('#%') | Order.external_order_id.like('fp-%')).limit(50)
            heal_res = await db.execute(heal_stmt)
            stub_orders = heal_res.scalars().all()
            dirty = False
            for st_ord in stub_orders:
                    clean_ext_id = st_ord.external_order_id.replace('fp-', '').lstrip('#').strip()
                    if st_ord.external_order_id != clean_ext_id:
                        dup_stmt = select(Order).where(Order.marketplace == 'funpay', Order.external_order_id == clean_ext_id, Order.id != st_ord.id)
                        dup_ord = (await db.execute(dup_stmt)).scalars().first()
                        dirty = True
                        if dup_ord:
                            await db.delete(st_ord)
                            continue
                        else:
                            st_ord.external_order_id = clean_ext_id
                            await db.flush()
                    if st_ord.total_price == 0.0 or (st_ord.product_name and tr_startswith('Заказ FunPay #', st_ord.product_name)):
                                tries, last_try = cls._stub_heal_tries.get(clean_ext_id, (0, 0.0))
                                if tries >= STUB_HEAL_MAX_TRIES or time.time() - last_try < STUB_HEAL_RETRY_SECONDS:
                                    continue
                                else:
                                    set_bounded(cls._stub_heal_tries, clean_ext_id, (tries + 1, time.time()), 2000)
                                    try:
                                        det = await connector.fetch_order_details(clean_ext_id)
                                        if det:
                                            if det.get('price'):
                                                st_ord.total_price = float(det['price'])
                                            if det.get('title') and (not tr_startswith('Товар FunPay #', det['title'])):
                                                    st_ord.product_name = det['title']
                                            for attr in ['subcategory', 'order_date_str', 'status']:
                                                if det.get(attr):
                                                    setattr(st_ord, attr, det[attr])
                                            if det.get('customer_name') and (not st_ord.customer_name or tr_is('Покупатель', st_ord.customer_name) or tr_is('Покупатель FunPay', st_ord.customer_name)):
                                                    st_ord.customer_name = det['customer_name']
                                            dirty = True
                                    except Exception as det_ex:
                                        logger.warning(f'[OrderSyncWatcher] Failed to fetch details for stub order #{clean_ext_id}: {det_ex}', exc_info=True)
                                    else:
                                        pass
                    if dirty:
                        await db.commit()
                                    if fulfilled_lot_ids:
                                        spawn(cls._check_and_reactivate_deactivated_lots(connector, account, fulfilled_lot_ids), name=f'reactivate-lots-{account.id}')
                                    return (new_orders_cnt, fulfilled_cnt)
                    except Exception as heal_ex:
                            logger.warning(f'[OrderSyncWatcher] Error during FunPay order healing pass: {heal_ex}', exc_info=True)
    @classmethod
    async def _check_and_reactivate_deactivated_lots(cls, connector: FunPayConnector, account: MarketplaceAccount, target_lot_ids: Optional[set[str]]=None):
        # irreducible cflow, using cdg fallback
        # ***<module>.OrderSyncWatcher._check_and_reactivate_deactivated_lots: Failure: Compilation Error
        if not target_lot_ids:
            return
            async with async_session_factory() as db:
                stmt = select(Product.funpay_lot_id).where(Product.is_active.is_(True), Product.funpay_lot_id.in_(list(target_lot_ids)))
                res = await db.execute(stmt)
                allowed_ids = set((str(lid) for lid in res.scalars().all()))
            if not supplier_modules.available():
                return
                from app.services import funpay_activation
                for lid in target_lot_ids:
                    if lid in allowed_ids:
                        logger.info(f'[OrderSyncWatcher] Auto-reactivating restocked FunPay lot #{lid} (price-vetted)...')
                        async with async_session_factory() as vet_db:
                            await funpay_activation.vet_and_activate(vet_db, connector, account.id, [str(lid)], apply=True)
                except Exception as ex:
                        logger.debug(f'[OrderSyncWatcher] Lot reactivation error: {ex}', exc_info=True)