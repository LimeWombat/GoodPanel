# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/schemas/settings.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from typing import Dict, Optional
from pydantic import BaseModel, Field
class TelegramSettingsRequest(BaseModel):
    bot_token: Optional[str] = Field(default=None, description='Telegram Bot API Token from @BotFather')
    chat_id: Optional[str] = Field(default=None, description='Telegram User ID or Chat ID')
    low_balance_threshold: Optional[float] = Field(default=5.0, ge=1.0, description='Minimum USD balance before alert')
    proxy_id: Optional[int] = Field(default=None, ge=0, description='Proxy for the Telegram bot')
class TelegramTestRequest(BaseModel):
    bot_token: Optional[str] = Field(default=None, description='Telegram Bot API Token')
    chat_id: Optional[str] = Field(default=None, description='Telegram Chat ID')
class NotificationSettingsRequest(BaseModel):
    off: list[str] = Field(default_factory=list, description='Notification kinds switched off')
    ads_time: str = Field(default='21:00', description='HH:MM МСК of the «put the ads» reminder')
class BuyerAlertSettingsRequest(BaseModel):
    enabled: Optional[bool] = Field(default=True, description='Enable automatic buyer notification on supplier low balance')
    work_hours_start: Optional[str] = Field(default='10:00', description='Working hours start (HH:MM)')
    work_hours_end: Optional[str] = Field(default='23:00', description='Working hours end (HH:MM)')
    work_hours_tz_offset: Optional[int] = Field(default=3, description='Timezone UTC offset (e.g. 3 for MSK)')
    work_hours_label: Optional[str] = Field(default='10:00 – 23:00 (МСК)', description='Human-readable working hours label')
    custom_day_template: Optional[str] = Field(default=None, description='Custom template for daytime orders')
    custom_night_template: Optional[str] = Field(default=None, description='Custom template for nighttime/offline orders')
    custom_delay_template: Optional[str] = Field(default=None, description='Custom template for 5+ min delay outside working hours')
    custom_manual_template: Optional[str] = Field(default=None, description='Custom template for manual delivery / failed auto-delivery notice')
    custom_delivery_template: Optional[str] = Field(default=None, description='Custom template for key/item automated delivery')
    custom_payment_template: Optional[str] = Field(default=None, description='Custom initial greeting message upon payment')
    custom_provider_failure_template: Optional[str] = Field(default=None, description='Custom template for game gateway / provider failure notice')
    custom_call_seller_template: Optional[str] = Field(default=None, description='Custom automatic reply to \'Позвать продавца\' / \'Call the seller\'')
    custom_call_seller_hint: Optional[str] = Field(default=None, description='Custom footer appended to automatic buyer messages')
    custom_presale_template: Optional[str] = Field(default=None, description='Custom pre-sale greeting message on FunPay')
    category_delivery_templates: Optional[Dict[str, str]] = Field(default=None, description='Custom delivery templates per category (gamekeys, steam_gifts, giftcards, mobile, telegram, steam_topup)')
class SupplierKeysRequest(BaseModel):
    key: str = Field(default='', description='Supplier API key (Nova) or token (Desslyhub)')
    secret: str = Field(default='', description='Desslyhub secret')
class BusinessRulesRequest(BaseModel):
    values: dict[str, float | bool] = Field(default_factory=dict)
class SellRegionRequest(BaseModel):
    kind: str
    code: str
    on: bool
class GiftRegionsRequest(BaseModel):
    regions: list[str] = Field(default_factory=list, max_length=20)
class KeyVerdictRequest(BaseModel):
    ru: bool
    by: bool
    why: str = Field(default='', max_length=300)