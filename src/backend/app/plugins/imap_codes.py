# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/plugins/imap_codes.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from __future__ import annotations
import logging
import time
from datetime import timezone
from typing import Any, ClassVar, Dict, Optional
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from app.connectors.imap_code_reader import SUPPORTED_SERVICES, ImapReaderError, check_imap_connection, fetch_latest_code
from app.core.i18n import tr, tr_key
from app.models.order import Order
from app.models.plugin_event import CODE_EVENT_LEVEL, PluginEvent
from app.models.product import Product
from app.plugins.messages import BuyerMessage, say
from app.plugins.seller import MessageContext, OrderContext, Outcome, PluginManifest, PluginResult, SellerPlugin, SettingField
logger = logging.getLogger(__name__)
DEFAULT_COOLDOWN_SECONDS = 30
DEFAULT_MAX_CODES_PER_ORDER = 10
_COMMANDS = ('!cd', '!код_почты')
def _monotonic() -> float:
    return time.monotonic()
def _num_setting(value: Any, default: int) -> int:
    if value is None or str(value).strip() == '':
        return default
    else:
        try:
            return max(0, int(float(value)))
        except (TypeError, ValueError):
            return default
MSG_HINT = BuyerMessage('hint', 'Строка с данными аккаунта', 'Account line', tr_key('Данные аккаунта: {hint}'), ('hint',))
MSG_HOWTO = BuyerMessage('how_to', 'Как получить код', 'How to get a code', tr_key('Когда сервис запросит код подтверждения с почты, отправьте в этот чат команду: !cd'), ())
MSG_LIMIT = BuyerMessage('limit', 'Лимит кодов', 'Code limit reached', tr_key('Достигнут лимит выдачи кодов по заказу ({limit}). Напишите продавцу.'), ('limit',))
MSG_WAIT = BuyerMessage('wait', 'Подождать перед запросом', 'Wait before asking again', tr_key('Подождите {sec} сек. перед следующим запросом кода.'), ('sec',))
MSG_NO_MAIL = BuyerMessage('no_mail', 'Письмо ещё не пришло', 'No email yet', tr_key('Письмо с кодом пока не пришло. Подождите 15–30 секунд и отправьте !cd снова.'), ())
MSG_CODE = BuyerMessage('code', 'Код с почты', 'Email code', tr_key('Код подтверждения: {code}'), ('code',))
BUYER_MESSAGES = (MSG_HINT, MSG_HOWTO, MSG_LIMIT, MSG_WAIT, MSG_NO_MAIL, MSG_CODE)
class ImapCodesPlugin(SellerPlugin):
    # ***<module>.ImapCodesPlugin: Failure: Different bytecode
    _cooldowns: ClassVar[Dict[int, float]] = {}
    manifest = PluginManifest(id='imap_codes', title='Коды с почты по IMAP (!cd)', title_en='IMAP email codes (!cd)', summary='Читает письма с кодами подтверждения с вашей почты по IMAP и выдаёт код покупателю по команде !cd.', summary_en='Reads verification code emails from your mailbox via IMAP and sends the code to the buyer on !cd.', category='supply', marketplaces=('funpay', 'ggsel', 'digiseller'), settings=SettingField('imap_host', 'IMAP-сервер', 'IMAP host', kind='text', required=True, help='Например: imap.gmail.com, imap.mail.ru, imap.yandex.ru', help_en='For example: imap.gmail.com, imap.mail.ru, imap.yandex.ru'), product_settings=SettingField('imap_password', 'Пароль приложения IMAP', 'IMAP app password', kind='secret', required=True), messages=(SettingField('account_hint', 'Логин / подсказка по аккаунту', 'Account login / hint', kind='instructions', help='Инструкция покупателю', help_en='textarea'), SettingField('instructions', 'Инструкция покупателю', 'Buyer instructions', kind='textarea')), commands=BUYER_MESSAGES, available=True)
    async def on_order(self, db: AsyncSession, order: Order, product: Product, ctx: OrderContext) -> PluginResult:
        hint = str(ctx.product_settings.get('account_hint') or '').strip()
        instructions = str(ctx.product_settings.get('instructions') or '').strip()
        parts = []
        if instructions:
            parts.append(instructions)
        if hint:
            parts.append(say(ctx.settings, MSG_HINT, hint=hint))
        parts.append(say(ctx.settings, MSG_HOWTO))
        return PluginResult(Outcome.DELIVERED, message='\n'.join(parts))
    async def on_buyer_message(self, db: AsyncSession, ctx: MessageContext) -> Optional[PluginResult]:
        # irreducible cflow, using cdg fallback
        # ***<module>.ImapCodesPlugin.on_buyer_message: Failure: Compilation Error
        if ctx.text.strip().lower() not in _COMMANDS:
            return
        else:
            host = str(ctx.settings.get('imap_host') or '').strip()
            user = str(ctx.settings.get('imap_user') or '').strip()
            password = str(ctx.settings.get('imap_password') or '').strip()
            if not host or not user or (not password):
                return PluginResult(Outcome.MANUAL, reason=tr('Не настроены параметры IMAP (хост, логин или пароль)'))
            else:
                service = str(ctx.product_settings.get('service') or '').strip().lower()
                if service not in SUPPORTED_SERVICES:
                    return PluginResult(Outcome.MANUAL, reason=tr('У товара не указан поддерживаемый сервис для IMAP ({service})', service=service or '—'))
                else:
                    max_codes = _num_setting(ctx.settings.get('max_codes_per_order'), DEFAULT_MAX_CODES_PER_ORDER)
                    if max_codes > 0:
                        count_stmt = select(func.count(PluginEvent.id)).where(PluginEvent.plugin_id == self.manifest.id, PluginEvent.order_id == ctx.order.id, PluginEvent.level == CODE_EVENT_LEVEL)
                        issued_count = int((await db.execute(count_stmt)).scalar() or 0)
                        if issued_count >= max_codes:
                            return PluginResult(Outcome.REPLY, message=say(ctx.settings, MSG_LIMIT, limit=max_codes))
                    cooldown = _num_setting(ctx.settings.get('cooldown_seconds'), DEFAULT_COOLDOWN_SECONDS)
                    now_mono = _monotonic()
                    if cooldown > 0:
                        if len(self._cooldowns) > 200:
                            ttl = max(cooldown, 60)
                            expired = [oid for oid, ts in self._cooldowns.items() if now_mono - ts >= ttl]
                            for oid in expired:
                                self._cooldowns.pop(oid, None)
                        last_req = self._cooldowns.get(ctx.order.id)
                        if last_req is not None and now_mono - last_req < cooldown:
                            wait_left = max(1, int(cooldown - (now_mono - last_req)))
                            return PluginResult(Outcome.REPLY, message=say(ctx.settings, MSG_WAIT, sec=wait_left))
                        else:
                            self._cooldowns[ctx.order.id] = now_mono
                    since_dt = ctx.order.created_at
                    if since_dt is not None and since_dt.tzinfo is None:
                            since_dt = since_dt.replace(tzinfo=timezone.utc)
            code = await fetch_latest_code(host, user, password, service, since_dt=since_dt)
                if not code:
                    return PluginResult(Outcome.REPLY, message=say(ctx.settings, MSG_NO_MAIL))
                else:
                    db.add(PluginEvent(plugin_id=self.manifest.id, order_id=ctx.order.id, level=CODE_EVENT_LEVEL, text=tr('Выдан код с почты ({service})', service=service)))
                    await db.flush()
                    return PluginResult(Outcome.REPLY, message=say(ctx.settings, MSG_CODE, code=code))
                except ImapReaderError as exc:
                        logger.warning(f'[ImapCodes] IMAP read failed for order {ctx.order.external_order_id}: {exc}', exc_info=True)
                        return PluginResult(Outcome.MANUAL, reason=tr('Ошибка чтения почты по IMAP: {error}', error=str(exc)))
    async def check_settings(self, settings: Dict[str, Any]) -> str:
        # irreducible cflow, using cdg fallback
        # ***<module>.ImapCodesPlugin.check_settings: Failure: Compilation Error
        host = str(settings.get('imap_host') or '').strip()
        user = str(settings.get('imap_user') or '').strip()
        password = str(settings.get('imap_password') or '').strip()
        if not host or not user or (not password):
            return tr('Заполните IMAP-сервер, логин и пароль')
            await check_imap_connection(host, user, password)
                return ''
                except ImapReaderError as exc:
                        return str(exc)