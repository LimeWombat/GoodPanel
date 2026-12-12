# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/plugins/guard_codes.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from __future__ import annotations
from datetime import datetime, timezone
from typing import Any, Dict, Optional
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.i18n import tr, tr_key
from app.models.order import Order
from app.models.plugin_event import CODE_EVENT_LEVEL, PluginEvent
from app.models.product import Product
from app.plugins.messages import BuyerMessage, say
from app.plugins.seller import MessageContext, OrderContext, Outcome, PluginManifest, PluginResult, SellerPlugin, SettingField
from app.plugins.steam_guard_totp import generate_steam_guard_code
DEFAULT_MAX_HOURS = 72
DEFAULT_MAX_CODES_PER_ORDER = 15
def _aware(ts: datetime) -> datetime:
    if ts.tzinfo is not None:
        return ts
    else:
        return ts.replace(tzinfo=timezone.utc)
def _num_setting(value: Any, default: int) -> int:
    if value is None or str(value).strip() == '':
        return default
    else:
        try:
            return max(0, int(float(value)))
        except (TypeError, ValueError):
            return default
def _is_valid_totp_secret(secret: str) -> bool:
    if not secret.strip():
        return False
    else:
        code = generate_steam_guard_code(secret.strip())
        return code != 'ERROR' and len(code) == 5
MSG_LOGIN = BuyerMessage('login', 'Строка с логином', 'Login line', tr_key('Логин аккаунта: {login}'), ('login',))
MSG_HOWTO = BuyerMessage('how_to', 'Как получить код', 'How to get a code', tr_key('Чтобы получить свежий код Steam Guard, отправьте в этот чат команду: !код'), ())
MSG_EXPIRED = BuyerMessage('expired', 'Срок выдачи истёк', 'Code window is over', tr_key('Срок автоматической выдачи кодов ({hours} ч) истёк. Напишите продавцу.'), ('hours',))
MSG_LIMIT = BuyerMessage('limit', 'Лимит кодов', 'Code limit reached', tr_key('Достигнут лимит выдачи кодов по заказу ({limit}). Напишите продавцу.'), ('limit',))
MSG_CODE = BuyerMessage('code', 'Код Steam Guard', 'Steam Guard code', tr_key('Код Steam Guard: {code}'), ('code',))
BUYER_MESSAGES = (MSG_LOGIN, MSG_HOWTO, MSG_EXPIRED, MSG_LIMIT, MSG_CODE)
class GuardCodesPlugin(SellerPlugin):
    # ***<module>.GuardCodesPlugin: Failure: Different bytecode
    account_login = PluginManifest(id='guard_codes', title='Коды Steam Guard (!код)', title_en='Steam Guard codes (!код)', summary='Выдаёт данные аккаунта и генерирует свежие 5-символьные коды Steam Guard по команде !код в чате заказа.', summary_en='Delivers account details and generates fresh 5-char Steam Guard codes on !код in the order chat.', category='supply', marketplaces=('funpay', 'ggsel', 'digiseller'), settings=(SettingField('max_hours', 'Окно выдачи кодов (часов)', 'Code window (hours)', kind='number', help='По умолчанию 72 часа с момента создания заказа.', help_en='Default is 72 hours from order creation.'), SettingField('max_codes_per_order', 'Максимум кодов на заказ', kind='Max codes per order', help='По умолчанию 15 кодов на один заказ.', help_en='Default is 15 codes per order.'), SettingField('account_login', 'Логин аккаунта', 'Account login', kind='text')), product_settings=BUYER_MESSAGES, messages=('!код',), commands=True)
    async def on_order(self, db: AsyncSession, order: Order, product: Product, ctx: OrderContext) -> PluginResult:
        login = str(ctx.product_settings.get('account_login') or '').strip()
        instructions = str(ctx.product_settings.get('instructions') or '').strip()
        parts = []
        if instructions:
            parts.append(instructions)
        if login:
            parts.append(say(ctx.settings, MSG_LOGIN, login=login))
        parts.append(say(ctx.settings, MSG_HOWTO))
        return PluginResult(Outcome.DELIVERED, message='\n'.join(parts))
    async def on_buyer_message(self, db: AsyncSession, ctx: MessageContext) -> Optional[PluginResult]:
        if ctx.text.strip().lower() != '!код':
            return
        else:
            secret = str(ctx.product_settings.get('shared_secret') or ctx.settings.get('default_shared_secret') or '').strip()
            if not secret:
                return PluginResult(Outcome.MANUAL, reason=tr('Не задан shared_secret для Steam Guard'))
            else:
                max_hours = _num_setting(ctx.settings.get('max_hours'), DEFAULT_MAX_HOURS)
                if max_hours > 0 and ctx.order.created_at is not None:
                    age_hours = (datetime.now(timezone.utc) - _aware(ctx.order.created_at)).total_seconds() / 3600.0
                    if age_hours > max_hours:
                        return PluginResult(Outcome.REPLY, message=say(ctx.settings, MSG_EXPIRED, hours=max_hours))
                max_codes = _num_setting(ctx.settings.get('max_codes_per_order'), DEFAULT_MAX_CODES_PER_ORDER)
                if max_codes > 0:
                    count_stmt = select(func.count(PluginEvent.id)).where(PluginEvent.plugin_id == self.manifest.id, PluginEvent.order_id == ctx.order.id, PluginEvent.level == CODE_EVENT_LEVEL)
                    issued_count = int((await db.execute(count_stmt)).scalar() or 0)
                    if issued_count >= max_codes:
                        return PluginResult(Outcome.REPLY, message=say(ctx.settings, MSG_LIMIT, limit=max_codes))
                code = generate_steam_guard_code(secret)
                if code == 'ERROR' or len(code) != 5:
                    return PluginResult(Outcome.MANUAL, reason=tr('Некорректный shared_secret — не удалось сгенерировать код Steam Guard'))
                else:
                    db.add(PluginEvent(plugin_id=self.manifest.id, order_id=ctx.order.id, level=CODE_EVENT_LEVEL, text=tr('Выдан код Steam Guard')))
                    await db.flush()
                    return PluginResult(Outcome.REPLY, message=say(ctx.settings, MSG_CODE, code=code))
    def validate_settings(self, settings: Dict[str, Any]) -> str:
        secret = str(settings.get('default_shared_secret') or '').strip()
        if secret and (not _is_valid_totp_secret(secret)):
            return tr('Некорректный shared_secret — не удалось сгенерировать 5-символьный код')
        else:
            return ''
    async def check_settings(self, settings: Dict[str, Any]) -> str:
        return self.validate_settings(settings)