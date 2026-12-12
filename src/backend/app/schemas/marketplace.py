# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/schemas/marketplace.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from datetime import datetime
from typing import Dict, Literal, Optional
from pydantic import BaseModel, Field
from app.models.marketplace_account import MarketplaceType
from app.models.proxy import ProxyProtocol
class ProxyBase(BaseModel):
    name: str
    protocol: str = ProxyProtocol.HTTP.value
    host: str
    port: int
    username: Optional[str] = None
class ProxyCreate(ProxyBase):
    password: Optional[str] = None
class ProxyUpdate(BaseModel):
    name: Optional[str] = None
    protocol: Optional[str] = None
    host: Optional[str] = None
    port: Optional[int] = None
    username: Optional[str] = None
    password: Optional[str] = None
class ProxyOut(ProxyBase):
    id: int
    is_active: bool
    latency_ms: Optional[float] = None
    last_checked_at: Optional[str] = None
    error_message: Optional[str] = None
    created_at: datetime
    class Config:
        from_attributes = True
class MarketplaceAccountBase(BaseModel):
    marketplace: str = MarketplaceType.FUNPAY.value
    name: Optional[str] = 'FunPay Магазин'
    seller_id: Optional[str] = None
    avatar_url: Optional[str] = None
    proxy_id: Optional[int] = None
    is_active: bool = True
    auto_raise_lots: bool = True
    auto_delivery_enabled: bool = True
    auto_response_enabled: bool = True
from pydantic import BaseModel, model_validator
class MarketplaceAccountCreate(MarketplaceAccountBase):
    # ***<module>.MarketplaceAccountCreate: Failure: Different bytecode
    auto_response_enabled: bool = False
    credentials_raw: Optional[str] = None
    credentials: Optional[str] = None
    @model_validator(mode='after')
    def populate_credentials(self) -> MarketplaceAccountCreate:
        if not self.credentials_raw and self.credentials:
                self.credentials_raw = self.credentials
        if not self.credentials_raw:
            raise ValueError('Поле с ключом авторизации (credentials_raw) обязательно')
        else:
            return self
class GGselPanelLogin(BaseModel):
    email: Optional[str] = None
    password: Optional[str] = None
    mail_password: Optional[str] = None
    mail_login: Optional[str] = None
    totp_secret: Optional[str] = None
class PlatiPanelLogin(BaseModel):
    login: Optional[str] = None
    password: Optional[str] = None
    rucaptcha_key: Optional[str] = None
class MarketplaceAccountUpdate(BaseModel):
    name: Optional[str] = None
    seller_id: Optional[str] = None
    proxy_id: Optional[int] = None
    credentials_raw: Optional[str] = None
    ggsel_cookies: Optional[str] = None
    ggsel_login: Optional[GGselPanelLogin] = None
    plati_cookies: Optional[str] = None
    plati_login: Optional[PlatiPanelLogin] = None
    is_active: Optional[bool] = None
    auto_raise_lots: Optional[bool] = None
    auto_delivery_enabled: Optional[bool] = None
    auto_response_enabled: Optional[bool] = None
class MarketplaceAccountOut(MarketplaceAccountBase):
    id: int
    balance: float
    currency: str
    avatar_url: Optional[str] = None
    status_message: Optional[str] = None
    last_sync_at: Optional[str] = None
    created_at: datetime
    class Config:
        from_attributes = True
class LotCreate(BaseModel):
    title: str = Field(min_length=1, max_length=255)
    category: str = 'Общее'
    price: float = Field(default=0.0, ge=0)
    currency: str = 'RUB'
    description: Optional[str] = ''
    delivery_mode: Literal['manual', 'stock'] = 'manual'
    delivery_template: Optional[str] = None
    stock_product_id: Optional[int] = None
    stock_items: Optional[str] = None
    stock_reusable: bool = False
    active: bool = True
    image_url: Optional[str] = None
    node_id: Optional[str] = None
    server_id: Optional[str] = None
    extra_fields: Optional[Dict[str, str]] = None
    category_id: Optional[int] = None
    attributes: Optional[Dict[str, int]] = None
    title_en: Optional[str] = Field(default=None, max_length=255)
    description_en: Optional[str] = None
class LotUpdate(BaseModel):
    title: Optional[str] = None
    price: Optional[float] = None
    category: Optional[str] = None
    description: Optional[str] = None
    auto_delivery: Optional[bool] = None
    is_active: Optional[bool] = None
    delivery_template: Optional[str] = None
    node_id: Optional[str] = None
    currency: Optional[str] = 'RUB'
class LotBatchAction(BaseModel):
    lot_ids: list[str] = Field(default_factory=list)
    action: str
    target_all: bool = False
    target_hidden_only: bool = False
    target_except_selected: bool = False
    exclude_lot_ids: list[str] = Field(default_factory=list)
    status_filter: Optional[str] = None
    category: Optional[str] = None
    background: bool = False
    part: Optional[str] = None
    delete_stock: bool = False