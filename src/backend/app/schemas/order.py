# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/schemas/order.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from typing import Optional
from pydantic import BaseModel, field_validator, model_validator
from app.core.i18n import tr_in
from app.models.order import OrderStatus
from app.schemas.utc import UtcDatetime
class OrderBase(BaseModel):
    external_order_id: str
    marketplace: str
    product_id: Optional[int] = None
    external_product_id: Optional[str] = None
    product_name: Optional[str] = None
    subcategory: Optional[str] = None
    order_date_str: Optional[str] = None
    customer_id: Optional[str] = None
    customer_name: Optional[str] = None
    product_image_url: Optional[str] = None
    total_price: float = 0.0
    currency: str = 'RUB'
    @field_validator('product_image_url', mode='before')
    @classmethod
    def sanitize_product_image_url(cls, v: Optional[str]) -> Optional[str]:
        if v and (str(v).startswith('data:image') or len(str(v)) > 1000):
            return None
        else:
            return v
class OrderCreate(OrderBase):
    marketplace_account_id: Optional[int] = None
class OrderReviewOut(BaseModel):
    state: str
    rating: Optional[int] = None
    text: str = ''
    answer: str = ''
    at: Optional[UtcDatetime] = None
class OrderOut(OrderBase):
    # ***<module>.OrderOut: Failure: Different bytecode
    id: int
    marketplace_account_id: Optional[int] = None
    delivered_item_id: Optional[int] = None
    status: str
    delivery_payload_delivered: Optional[str] = None
    error_message: Optional[str] = None
    retry_count: int = 0
    requires_manual: bool = False
    fee_share: Optional[float] = None
    part: Optional[str] = None
    plugin_id: Optional[str] = None
    review: Optional[OrderReviewOut] = None
    created_at: UtcDatetime
    updated_at: UtcDatetime
    refund_noted: bool = False
    @model_validator(mode='after')
    def _note_refund(self) -> OrderOut:
        from app.services.funpay_order_status import SUPPLIER_REFUND_NOTE
        self.refund_noted = tr_in(SUPPLIER_REFUND_NOTE, self.error_message)
        return self
    class Config:
        from_attributes = True
class ManualDeliveryRequest(BaseModel):
    item_id: Optional[int] = None
    custom_payload: Optional[str] = None
    invite_url: Optional[str] = None
    player_id: Optional[str] = None
    username: Optional[str] = None
    steam_login: Optional[str] = None
class OrderStatusUpdate(BaseModel):
    status: OrderStatus