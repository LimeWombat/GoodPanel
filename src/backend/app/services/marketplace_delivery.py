# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/marketplace_delivery.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import asyncio
import contextlib
import json
import logging
import re
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Optional, Tuple, Type
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.connectors.digiseller_client import DigisellerClient
from app.connectors.funpay import FunPayConnector
from app.connectors.ggsel_client import GGselClient
from app.core.crypto import decrypt_secret
from app.core.i18n import tr
from app.models.marketplace_account import MarketplaceAccount
from app.models.order import Order, OrderStatus
from app.services import account_proxy, purchase_guard, supplier_modules
from app.services.buyer_chat_texts import with_call_seller_hint
from app.services.buyer_notification_service import _DETAILS_HEADS, BuyerNotificationService
from app.services.lot_resolver import resolve_cloned_lot
logger = logging.getLogger(__name__)
DRAIN_LOOK_SECONDS = 0.2
_purchases = purchase_guard.purchases
wait_passes = purchase_guard.wait_passes
def extract_telegram_username(raw: str) -> str:
    if not raw:
        return ''
    else:
        s = str(raw).strip()
        s = re.sub('^https?://(www\\.)?(t\\.me|telegram\\.me)/', '', s, flags=re.IGNORECASE)
        s = s.split('?')[0].split('/')[0].strip()
        s = s.lstrip('@').strip()
        return s
async def _tell_buyer_manual(db: AsyncSession, order: Order) -> None:
    # irreducible cflow, using cdg fallback
    try:
        await BuyerNotificationService.send_buyer_manual_delivery_notice(db, order)
    except Exception as bne:
        logger.warning(f'Failed to send buyer manual delivery notice: {bne}', exc_info=True)
ORPHAN_ORDER_MESSAGE_WINDOW = timedelta(hours=48)
class MarketplaceDelivery:
    _order_locks: Dict[str, asyncio.Lock] = {}
    _order_lock_users: Dict[str, int] = {}
    _purchase_lock_users: Dict[str, int] = {}
    _order_locks_mutex: asyncio.Lock = asyncio.Lock()
    _active_fulfillments: int = 0
    _drain_event: Optional[asyncio.Event] = None
    @classmethod
    async def _get_order_lock(cls, key: str, *, purchase: bool=True) -> asyncio.Lock:
        # irreducible cflow, using cdg fallback
        if purchase:
            purchase_guard.gate(key)
        async with cls._order_locks_mutex:
            if key not in cls._order_locks:
                cls._order_locks[key] = asyncio.Lock()
            cls._order_lock_users[key] = cls._order_lock_users.get(key, 0) + 1
            if purchase:
                cls._purchase_lock_users[key] = cls._purchase_lock_users.get(key, 0) + 1
            return cls._order_locks[key]
    @classmethod
    async def _release_order_lock(cls, key: str, *, purchase: bool=True) -> None:
        # irreducible cflow, using cdg fallback
        async with cls._order_locks_mutex:
            left = cls._order_lock_users.get(key, 1) - 1
            if left > 0:
                cls._order_lock_users[key] = left
            else:
                cls._order_lock_users.pop(key, None)
                cls._order_locks.pop(key, None)
            if purchase:
                buying = cls._purchase_lock_users.get(key, 0) - 1
                if buying > 0:
                    cls._purchase_lock_users[key] = buying
                else:
                    cls._purchase_lock_users.pop(key, None)
    _track_purchase = classmethod(purchase_guard.track)
    _run_purchase = classmethod(purchase_guard.run)
    _purchase_done = classmethod(purchase_guard.done)
    @classmethod
    async def drain(cls, timeout: float=15.0) -> bool:
        if cls._active_fulfillments <= 0 and (not cls._purchase_lock_users):
            return True
        else:
            logger.info(f'[NovaFulfillment] Waiting for {cls._active_fulfillments} in-flight fulfillment(s) and {len(cls._purchase_lock_users)} order lock(s) to drain...')
            loop = asyncio.get_running_loop()
            deadline = loop.time() + timeout
            while cls._active_fulfillments > 0 or cls._purchase_lock_users:
                left = deadline - loop.time()
                if left <= 0:
                    logger.warning(f'[NovaFulfillment] Timed out waiting for drain ({cls._active_fulfillments} active fulfillments, order locks {sorted(cls._purchase_lock_users)} remaining).')
                    return False
                cls._drain_event = asyncio.Event()
                with contextlib.suppress(TimeoutError):
                    await asyncio.wait_for(cls._drain_event.wait(), timeout=min(left, DRAIN_LOOK_SECONDS))
            logger.info('[NovaFulfillment] All in-flight fulfillments completed.')
            return True
    @classmethod
    def get_nova_client(cls) -> Any:
        if not supplier_modules.available():
            return
        else:
            from app.connectors.nova_gifts_client import NovaGiftsClient
            return NovaGiftsClient()
    @classmethod
    def _read_ledger(cls, order: Order) -> Optional[Dict[str, Any]]:
        # irreducible cflow, using cdg fallback
        # ***<module>.MarketplaceDelivery._read_ledger: Failure: Different control flow
        enc = getattr(order, 'supplier_payload_encrypted', None)
        if not enc:
            return
        decrypted = decrypt_secret(enc)
        if not decrypted:
            return
            try:
                data = json.loads(decrypted)
                if isinstance(data, dict):
                    return data
                else:
                    return {'payload_data': str(decrypted)}
            except (json.JSONDecodeError, TypeError):
                return {'payload_data': str(decrypted)}
            except Exception as e:
                    logger.warning(f'[NovaFulfillment] Failed to read/decrypt supplier ledger: {e}', exc_info=True)
    @classmethod
    async def fulfill_order(cls, db: AsyncSession, order: Order, item_type: str='key', payload_params: Optional[Dict[str, Any]]=None, force: bool=False, from_buyer_reply: bool=False) -> Tuple[bool, str, Optional[str]]:
        if getattr(order, 'status', None) in (OrderStatus.COMPLETED.value, OrderStatus.DELIVERED.value):
            return (True, order.delivery_payload_delivered or tr('Заказ уже выдан'), None)
        else:
            off_msg = tr('Закупка у поставщика выключена: в этой панели нет поставщиков. Заказ ждёт ручной выдачи.')
            status = getattr(order, 'status', None)
            if status in [OrderStatus.REQUIRES_MANUAL.value, OrderStatus.FAILED.value, OrderStatus.REFUNDED.value]:
                if force and status == OrderStatus.REQUIRES_MANUAL.value and (order.error_message != off_msg):
                            order.error_message = off_msg
                            await db.commit()
                return (False, '', off_msg)
            else:
                order.requires_manual = True
                order.status = OrderStatus.REQUIRES_MANUAL.value
                order.error_message = off_msg
                await db.commit()
                await _tell_buyer_manual(db, order)
                return (False, '', off_msg)
    @classmethod
    async def purchased_delivery_message(cls, db: AsyncSession, order: Order) -> Optional[str]:
        if order.delivery_payload_delivered:
            return order.delivery_payload_delivered
        else:
            ledger = cls._read_ledger(order)
            if not ledger or ledger.get('state') == 'pending' or ledger.get('partial') or (not ledger.get('payload_data')):
                return None
            else:
                cl_lot, _ = await resolve_cloned_lot(db, order)
                template = cl_lot.auto_delivery_template if cl_lot and cl_lot.auto_delivery_template else None
                category_type = ledger.get('category_type') or (cl_lot.category_type if cl_lot else None)
                return BuyerNotificationService.format_delivery_message(category_type=category_type, order_id=order.external_order_id, product_name=order.product_name, fulfillment_data=str(ledger['payload_data']), custom_template=BuyerNotificationService.sanitize_template(template), order=order, cloned_lot=cl_lot)
    @classmethod
    async def resend_purchased(cls, db: AsyncSession, order: Order) -> Tuple[bool, str, Optional[str]]:
        message = await cls.purchased_delivery_message(db, order)
        if not message:
            return (False, '', None)
        else:
            delivered_ok = await cls._deliver_to_marketplace(db, order, message)
            order.delivery_payload_delivered = message
            if delivered_ok:
                order.status = OrderStatus.COMPLETED.value
                order.requires_manual = False
                order.error_message = None
                await db.commit()
                return (True, message, None)
            else:
                err = tr('Повторная отправка не удалась: ошибка отправки сообщения в чат {marketplace}', marketplace=order.marketplace)
                order.status = OrderStatus.REQUIRES_MANUAL.value
                order.requires_manual = True
                order.error_message = err
                await db.commit()
                return (False, message, err)
    @classmethod
    async def _record_ggsel_sent_message(cls, db: AsyncSession, order: Order, acc: MarketplaceAccount, inv_id: str, text: str) -> None:
        # irreducible cflow, using cdg fallback
        try:
            from app.services.chat_sync_service import ChatSyncService
            customer = str(order.customer_name or '').strip().lower()
            email = customer if '@' in customer else f'user_{inv_id}@ggsel'
            await ChatSyncService.ingest_incoming_message(db=db, marketplace='ggsel', external_chat_id=f'gg-{inv_id}', buyer_id=email, buyer_name=email, content=text.strip(), order_id=order.id, marketplace_account_id=acc.id, sender_type='seller', sender_name=tr('Вы'), is_read=True)
        except Exception as e:
            logger.warning(f'[NovaFulfillment] GGsel #{inv_id}: sent, but not recorded in the panel chat: {e}')
            return
    @classmethod
    async def _deliver_to_marketplace(cls, db: AsyncSession, order: Order, message: str, with_details: bool=True) -> bool:
        # irreducible cflow, using cdg fallback
        # ***<module>.MarketplaceDelivery._deliver_to_marketplace: Failure: Compilation Error
        acc = None
        if order.marketplace_account_id:
            acc = await db.get(MarketplaceAccount, order.marketplace_account_id)
        if not acc:
            created = getattr(order, 'created_at', None)
            if created is not None and created.tzinfo is None:
                    created = created.replace(tzinfo=timezone.utc)
            if not (getattr(order, 'total_price', 0) or 0) > 0 or created is None or (datetime.now(timezone.utc) - created > ORPHAN_ORDER_MESSAGE_WINDOW):
                logger.warning(f'[NovaFulfillment] Order #{order.external_order_id} has no account and is not a fresh sale: no message sent to the buyer')
                    return False
                res = await db.execute(select(MarketplaceAccount).where(MarketplaceAccount.marketplace == order.marketplace, MarketplaceAccount.is_active == True))
                acc = res.scalars().first()
            if not acc or not acc.credentials_encrypted:
                logger.warning(f'[NovaFulfillment] No credentials for {order.marketplace}')
                    return False
                raw_key = decrypt_secret(acc.credentials_encrypted)
                if not raw_key:
                    logger.warning(f'[NovaFulfillment] Could not decrypt credentials for {order.marketplace}')
                        return False
                    final_message = str(message or '')
                    if with_details and order and (not any((h in final_message for h in _DETAILS_HEADS))):
                                try:
                                    from app.services.order_details_resolver import resolve_order_purchase_details
                                    details = resolve_order_purchase_details(order=order)
                                    final_message = f'{details.formatted_block}\n\n{final_message}'.strip()
                                except Exception as ex:
                                    logger.warning(f'[NovaFulfillment] Failed to prepend order details: {ex}', exc_info=True)
                    final_message = with_call_seller_hint(final_message)
                    if order.marketplace == 'funpay':
                        proxy = await account_proxy.proxy_url(db, acc)
                        async with FunPayConnector(golden_key=raw_key, proxy=proxy) as connector:
                            return await connector.deliver_order(order.external_order_id, final_message)
                        if order.marketplace == 'ggsel':
                            client = GGselClient(api_key=raw_key)
                            inv_id = str(order.external_order_id).replace('gg-', '').strip()
                            sent = await client.send_order_message(inv_id, final_message, seller_id=acc.seller_id)
                            logger.info(f'[NovaFulfillment] GGsel message sent for invoice #{inv_id}: {sent}')
                            if sent:
                                await cls._record_ggsel_sent_message(db, order, acc, inv_id, final_message)
                            return sent
                            if order.marketplace == 'digiseller':
                                raw_sid = str(acc.seller_id or '').strip()
                                if not raw_sid.isdigit():
                                    logger.warning(f'[NovaFulfillment] Plati account #{acc.id} has no numeric seller_id')
                                        return False
                                    plati = DigisellerClient(seller_id=int(raw_sid), api_key=raw_key)
                                    sent = await plati.send_order_message(order.external_order_id, final_message, is_auto=True)
                                    logger.info(f'[NovaFulfillment] Plati message sent for {order.external_order_id}: {sent}')
                                    return sent
                                return False
            except Exception as e:
                    logger.error(f'[NovaFulfillment] Error delivering message: {e}', exc_info=True)
                        return False
def engine() -> Type[MarketplaceDelivery]:
    if supplier_modules.available():
        from app.services.nova_fulfillment_service import NovaFulfillmentService
        return NovaFulfillmentService
    else:
        return MarketplaceDelivery