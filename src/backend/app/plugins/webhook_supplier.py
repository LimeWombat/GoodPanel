# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/plugins/webhook_supplier.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from __future__ import annotations
import asyncio
import hashlib
import hmac
import ipaddress
import json
import logging
import socket
from typing import Any, ClassVar, Dict, List, Optional
from urllib.parse import urlparse
import httpx
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.i18n import tr
from app.core.shared_transport import get_shared_client
from app.models.order import Order, OrderStatus
from app.models.product import Product
from app.plugins.buyer_wait import close_wait, mark_wait, waiting_quantity
from app.plugins.refusal_mark import clear_refused, mark_refused, was_refused
from app.plugins.seller import MessageContext, OrderContext, Outcome, PluginManifest, PluginResult, SellerPlugin, SettingField
from app.plugins.webhook_mapping import _REFUSAL_STATUSES, SUPPLIER_PREFIX, UnresolvableWebhookHost, UnsafeWebhookHost, WebhookRedirect, _is_refusal, _map_response, _may_have_taken
logger = logging.getLogger(__name__)
DEFAULT_TIMEOUT_SECONDS = 15.0
_BLOCKED_HOSTS = frozenset({'localhost', 'localhost.localdomain', 'ip6-loopback', 'ip6-localhost'})
def validate_webhook_url(raw_url: str) -> str:
    url = (raw_url or '').strip()
    if not url:
        raise ValueError(tr('URL вебхука не задан'))
    else:
        parsed = urlparse(url)
        if parsed.scheme.lower() != 'https':
            raise ValueError(tr('Webhook URL должен использовать только https://'))
        else:
            host = (parsed.hostname or '').strip().lower().rstrip('.')
            if not host:
                raise ValueError(tr('Некорректный хост в URL вебхука'))
            else:
                if host in _BLOCKED_HOSTS or host.endswith(('.localhost', '.local', '.internal')):
                    raise ValueError(tr('Запрещённый локальный хост в URL вебхука: {host}', host=host))
                else:
                    try:
                        ip = ipaddress.ip_address(host)
                    except ValueError:
                        return url
                    if ip.is_loopback or ip.is_private or ip.is_link_local or ip.is_reserved or ip.is_multicast or ip.is_unspecified:
                        raise ValueError(tr('Запрещённый IP-адрес в URL вебхука: {host}', host=host))
                    else:
                        return url
async def _resolve_addresses(host: str, port: int) -> List[str]:
    infos = await asyncio.get_running_loop().getaddrinfo(host, port, type=socket.SOCK_STREAM)
    return sorted({str(info[4][0]) for info in infos})
def _is_internal(addr: str) -> bool:
    ip = ipaddress.ip_address(addr.split('%', 1)[0])
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
            ip = ip.ipv4_mapped
    return ip.is_loopback or ip.is_private or ip.is_link_local or ip.is_reserved or ip.is_multicast or ip.is_unspecified
async def _assert_public_host(url: str) -> None:
    parsed = urlparse(url)
    host = (parsed.hostname or '').strip().rstrip('.')
    try:
        addresses = await _resolve_addresses(host, parsed.port or 443)
    except socket.gaierror as e:
        raise UnresolvableWebhookHost(tr('Не удалось определить адрес хоста вебхука {host}', host=host)) from e
    for address in addresses:
        if _is_internal(address):
            raise UnsafeWebhookHost(tr('Хост вебхука {host} указывает на внутренний адрес {address}', host=host, address=address))
def _refuse_redirect(resp: httpx.Response) -> None:
    if resp.is_redirect:
        raise WebhookRedirect(tr('Вебхук ответил перенаправлением, оно не выполняется'))
def _sign_bytes(secret: str, body: bytes) -> str:
    digest = hmac.new(secret.encode('utf-8'), body, hashlib.sha256).hexdigest()
    return f'sha256={digest}'
def _timeout(settings: Dict[str, Any]) -> float:
    try:
        val = float(settings.get('timeout_seconds') or DEFAULT_TIMEOUT_SECONDS)
    except (TypeError, ValueError):
        return DEFAULT_TIMEOUT_SECONDS
    return max(1.0, min(val, 60.0))
def _is_4xx(e: Exception) -> bool:
    return isinstance(e, httpx.HTTPStatusError) and 400 <= e.response.status_code < 500
def _supplier_has_it(result: PluginResult) -> bool:
    return result.outcome in (Outcome.DELIVERED, Outcome.PROCESSING, Outcome.WAITING_BUYER)
class WebhookSupplierPlugin(SellerPlugin):
    # ***<module>.WebhookSupplierPlugin: Failure: Different bytecode
    supplier_prefix: ClassVar[str] = SUPPLIER_PREFIX
    poll_interval_seconds: ClassVar[int] = 30
    manifest = PluginManifest(id='webhook_supplier', title='Webhook-поставщик', title_en='Webhook supplier', summary='Отправка оплаченных заказов на ваш HTTPS-вебхук с HMAC-подписью и поллингом статуса.', summary_en='Forwards paid orders to your HTTPS webhook with HMAC-SHA256 signature and status polling.', category='supply', marketplaces=('funpay', 'ggsel', 'digiseller'), settings=(SettingField('webhook_url', 'URL вебхука (HTTPS)', 'Webhook URL (HTTPS)', kind='text', required=True, help='Только публичный HTTPS-адрес. Поставщик обязан дедуплицировать заказы по заголовку X-Idempotency-Key.', help_en='Public HTTPS endpoint only. The supplier must deduplicate orders by the X-Idempotency-Key header.'), SettingField('webhook_secret', 'Секрет подписи (HMAC-SHA256)', 'Signing secret (HMAC-SHA256)', kind='secret', required=True)), product_settings=(SettingField('external_sku', 'Внешний SKU товара', 'External product SKU', kind='text', required=True), SettingField('prompt_buyer', 'Текст запроса данных покупателю', 'Buyer data prompt', kind='text')), available=True)
    async def _post_webhook(self, url: str, secret: str, order_id: int, payload: Dict[str, Any], timeout: float) -> Dict[str, Any]:
        body = json.dumps(payload, ensure_ascii=False, separators=(',', ':'), sort_keys=True).encode('utf-8')
        headers = {'Content-Type': 'application/json', 'X-Sellerist-Signature': _sign_bytes(secret, body), 'X-Idempotency-Key': str(order_id)}
        await _assert_public_host(url)
        resp = await get_shared_client().post(url, content=body, headers=headers, timeout=timeout, follow_redirects=False)
        _refuse_redirect(resp)
        resp.raise_for_status()
        parsed = resp.json()
        if not isinstance(parsed, dict):
            raise ValueError(tr('Вебхук вернул некорректный JSON'))
        else:
            return parsed
    async def _get_status(self, url: str, secret: str, order_id: int, supplier_order_id: str, settings: Dict[str, Any]) -> httpx.Response:
        query = {'order_id': str(order_id), 'supplier_order_id': supplier_order_id}
        query_payload = json.dumps(query, separators=(',', ':'), sort_keys=True).encode('utf-8')
        headers = {'Accept': 'application/json', 'X-Sellerist-Signature': _sign_bytes(secret, query_payload)}
        await _assert_public_host(url)
        resp = await get_shared_client().get(url, params=query, headers=headers, timeout=_timeout(settings), follow_redirects=False)
        _refuse_redirect(resp)
        return resp
    async def _status_before_rebuy(self, url: str, secret: str, order: Order, settings: Dict[str, Any], prompt_buyer: str) -> Optional[PluginResult]:
        # irreducible cflow, using cdg fallback
        # ***<module>.WebhookSupplierPlugin._status_before_rebuy: Failure: Compilation Error
        resp = await self._get_status(url, secret, order.id, '', settings)
        if resp.status_code == 404:
            return
            resp.raise_for_status()
            data = resp.json()
            if not isinstance(data, dict):
                raise ValueError(tr('Вебхук вернул некорректный JSON'))
                if str(data.get('status') or '').strip().lower() in (*_REFUSAL_STATUSES, 'not_found'):
                    return
                else:
                    return _map_response(data, order.id, prompt_buyer=prompt_buyer)
            except (httpx.TimeoutException, httpx.TransportError, httpx.HTTPStatusError, ValueError, socket.gaierror) as e:
                    logger.warning('[WebhookSupplier] status before rebuy of order %s failed: %s', order.id, e)
                    return PluginResult(Outcome.MANUAL, reason=tr('Не удалось проверить у поставщика прошлый отказ, повторная покупка остановлена: {error}', error=str(e)), uncertain=True)
    async def on_order(self, db: AsyncSession, order: Order, product: Product, ctx: OrderContext) -> PluginResult:
        # irreducible cflow, using cdg fallback
        # ***<module>.WebhookSupplierPlugin.on_order: Failure: Compilation Error
        if order.supplier_order_id and order.supplier_order_id.startswith(SUPPLIER_PREFIX):
            return PluginResult(Outcome.PROCESSING, supplier_order_id=order.supplier_order_id)
            url = validate_webhook_url(str(ctx.settings.get('webhook_url') or ''))
                secret = str(ctx.settings.get('webhook_secret') or '').strip()
                if not secret:
                    return PluginResult(Outcome.MANUAL, reason=tr('Не задан секрет подписи вебхука'))
                else:
                    sku = str(ctx.product_settings.get('external_sku') or '').strip()
                    if not sku:
                        return PluginResult(Outcome.MANUAL, reason=tr('У товара не указан внешний SKU'))
                    else:
                        prompt_buyer = str(ctx.product_settings.get('prompt_buyer') or '').strip()
                        payload = {'event': 'order.paid', 'order_id': order.id, 'external_order_id': order.external_order_id, 'marketplace': ctx.marketplace, 'external_sku': sku, 'quantity': ctx.quantity, 'total_price': order.total_price, 'currency': order.currency, 'options': ctx.options, 'details': ctx.details}
                        if await was_refused(db, self.manifest.id, order.id):
                            known = await self._status_before_rebuy(url, secret, order, ctx.settings, prompt_buyer)
                            if known is not None:
                                if known.outcome == Outcome.WAITING_BUYER:
                                    await mark_wait(db, self.manifest.id, order.id, ctx.quantity)
                                if _supplier_has_it(known):
                                    await clear_refused(db, self.manifest.id, order.id)
                                return known
                    data = await self._post_webhook(url, secret, order.id, payload, _timeout(ctx.settings))
                        result = _map_response(data, order.id, prompt_buyer=prompt_buyer)
                        if result.outcome == Outcome.WAITING_BUYER:
                            await mark_wait(db, self.manifest.id, order.id, ctx.quantity)
                        if _is_refusal(data):
                            await mark_refused(db, self.manifest.id, order.id)
                            return result
                        else:
                            if _supplier_has_it(result):
                                await clear_refused(db, self.manifest.id, order.id)
                            return result
                except ValueError as e:
                        return PluginResult(Outcome.MANUAL, reason=str(e))
                        except (httpx.TimeoutException, httpx.TransportError, httpx.HTTPStatusError, ValueError, socket.gaierror) as e:
                                logger.warning('[WebhookSupplier] order %s failed: %s', order.id, e)
                                if _is_4xx(e):
                                    await mark_refused(db, self.manifest.id, order.id)
                                return PluginResult(Outcome.MANUAL, reason=tr('Ошибка вебхука: {error}', error=str(e)), uncertain=_may_have_taken(e))
    async def on_buyer_message(self, db: AsyncSession, ctx: MessageContext) -> Optional[PluginResult]:
        # irreducible cflow, using cdg fallback
        # ***<module>.WebhookSupplierPlugin.on_buyer_message: Failure: Compilation Error
        waiting = await waiting_quantity(db, self.manifest.id, ctx.order.id) is not None
        if not waiting and ctx.order.status != OrderStatus.WAITING_BUYER_INPUT.value:
            return
            url = validate_webhook_url(str(ctx.settings.get('webhook_url') or ''))
                secret = str(ctx.settings.get('webhook_secret') or '').strip()
                if not secret:
                    return PluginResult(Outcome.MANUAL, reason=tr('Не задан секрет подписи вебхука'))
                else:
                    sku = str(ctx.product_settings.get('external_sku') or '').strip()
                    ext_id = (ctx.order.supplier_order_id or '').removeprefix(SUPPLIER_PREFIX)
                    payload = {'event': 'order.buyer_message', 'order_id': ctx.order.id, 'external_order_id': ctx.order.external_order_id, 'supplier_order_id': ext_id, 'external_sku': sku, 'message': ctx.text}
                    data = await self._post_webhook(url, secret, ctx.order.id, payload, _timeout(ctx.settings))
                        prompt_buyer = str(ctx.product_settings.get('prompt_buyer') or '').strip()
                        result = _map_response(data, ctx.order.id, prompt_buyer=prompt_buyer)
                        if result.outcome != Outcome.WAITING_BUYER:
                            await close_wait(db, self.manifest.id, ctx.order.id)
                        if _is_refusal(data):
                            await mark_refused(db, self.manifest.id, ctx.order.id)
                            return result
                        else:
                            if _supplier_has_it(result):
                                await clear_refused(db, self.manifest.id, ctx.order.id)
                            return result
                except ValueError as e:
                        return PluginResult(Outcome.MANUAL, reason=str(e))
                        except (httpx.TimeoutException, httpx.TransportError, httpx.HTTPStatusError, ValueError, socket.gaierror) as e:
                                logger.warning('[WebhookSupplier] buyer_message order %s failed: %s', ctx.order.id, e)
                                if _is_4xx(e):
                                    await mark_refused(db, self.manifest.id, ctx.order.id)
                                return PluginResult(Outcome.MANUAL, reason=tr('Ошибка вебхука: {error}', error=str(e)), uncertain=_may_have_taken(e))
    async def check_progress(self, db: AsyncSession, order: Order, product: Product, settings: Dict[str, Any]) -> Optional[PluginResult]:
        # irreducible cflow, using cdg fallback
        # ***<module>.WebhookSupplierPlugin.check_progress: Failure: Compilation Error
        if not order.supplier_order_id or not order.supplier_order_id.startswith(SUPPLIER_PREFIX):
            return PluginResult(Outcome.MANUAL, reason=tr('Нет ID заказа поставщика для проверки статуса'))
            url = validate_webhook_url(str(settings.get('webhook_url') or ''))
                secret = str(settings.get('webhook_secret') or '').strip()
                if not secret:
                    return PluginResult(Outcome.MANUAL, reason=tr('Не задан секрет подписи вебхука'))
                else:
                    ext_id = order.supplier_order_id.removeprefix(SUPPLIER_PREFIX)
                    resp = await self._get_status(url, secret, order.id, ext_id, settings)
                    if resp.status_code == 429 or resp.status_code >= 500:
                        logger.warning('[WebhookSupplier] poll HTTP %s for order %s', resp.status_code, order.id)
                            return
                        resp.raise_for_status()
                        data = resp.json()
                            if not isinstance(data, dict):
                                return PluginResult(Outcome.MANUAL, reason=tr('Вебхук вернул некорректный JSON'))
                            else:
                                status = str(data.get('status') or '').strip().lower()
                                if status in ['processing', 'pending', 'in_progress']:
                                    return
                                else:
                                    return _map_response(data, order.id)
                except ValueError as e:
                        return PluginResult(Outcome.MANUAL, reason=str(e))
                            except (httpx.TimeoutException, httpx.TransportError, socket.gaierror, UnresolvableWebhookHost) as e:
                                    logger.warning('[WebhookSupplier] poll network error for order %s: %s', order.id, e)
                                        return
                                except (httpx.HTTPStatusError, ValueError) as e:
                                        return PluginResult(Outcome.MANUAL, reason=tr('Ошибка проверки статуса вебхука: {error}', error=str(e)))
    async def check_settings(self, settings: Dict[str, Any]) -> str:
        # irreducible cflow, using cdg fallback
        # ***<module>.WebhookSupplierPlugin.check_settings: Failure: Compilation Error
        validate_webhook_url(str(settings.get('webhook_url') or ''))
            if not str(settings.get('webhook_secret') or '').strip():
                return tr('Не задан секрет подписи вебхука')
            else:
                return ''
            except ValueError as e:
                    return str(e)