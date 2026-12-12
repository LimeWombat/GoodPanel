# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/schemas/inventory.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from datetime import datetime
from typing import Dict, List, Optional
from pydantic import BaseModel, field_validator
from app.models.inventory_item import ItemType
class ProductBase(BaseModel):
    name: str
    description: Optional[str] = None
    category: str = 'General'
    price: float = 0.0
    currency: str = 'RUB'
    is_active: bool = True
    auto_delivery: bool = True
    min_stock_alert: int = 5
    delivery_template: Optional[str] = None
    funpay_lot_id: Optional[str] = None
    digiseller_id: Optional[str] = None
    ggsel_offer_id: Optional[str] = None
    @field_validator('category', 'price', 'currency', 'is_active', 'auto_delivery', 'min_stock_alert', mode='before')
    @classmethod
    def _null_to_default(cls, v, info):
        if v is None:
            return cls.model_fields[info.field_name].default
        else:
            return v
class ProductCreate(ProductBase):
    pass
class ProductUpdate(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    category: Optional[str] = None
    price: Optional[float] = None
    currency: Optional[str] = None
    is_active: Optional[bool] = None
    auto_delivery: Optional[bool] = None
    min_stock_alert: Optional[int] = None
    delivery_template: Optional[str] = None
    funpay_lot_id: Optional[str] = None
    digiseller_id: Optional[str] = None
    ggsel_offer_id: Optional[str] = None
class ProductOut(ProductBase):
    id: int
    funpay_node_id: Optional[str] = None
    funpay_title: Optional[str] = None
    created_at: datetime
    updated_at: Optional[datetime] = None
    available_stock: int = 0
    total_stock: int = 0
    delivery_source: str = 'stock'
    plugin_config: Optional[str] = None
    hidden_by_stock: bool = False
    class Config:
        from_attributes = True
class ProductPage(BaseModel):
    items: List[ProductOut]
    total: int
    counts: Dict[str, int]
class StockLinkRequest(BaseModel):
    account_id: int
    lot_id: str
    product_id: Optional[int] = None
    name: Optional[str] = None
class InventoryBatchImport(BaseModel):
    product_id: int
    item_type: str = ItemType.KEY.value
    is_reusable: bool = False
    items_raw_text: str
class InventoryItemOut(BaseModel):
    id: int
    product_id: int
    item_type: str
    status: str
    is_reusable: bool
    data_preview: str
    reserved_at: Optional[datetime] = None
    sold_at: Optional[datetime] = None
    created_at: datetime
    class Config:
        from_attributes = True
class StockSummary(BaseModel):
    total_products: int
    total_available_items: int
    total_sold_items: int
    low_stock_products_count: int