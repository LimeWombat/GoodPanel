# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/plugins/seller.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from __future__ import annotations
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, ClassVar, Dict, List, Optional, Tuple
from sqlalchemy.ext.asyncio import AsyncSession
from app.models.order import Order
from app.models.product import Product
from app.plugins.messages import BuyerMessage
PLUGIN_SOURCE_PREFIX = 'plugin:'
PLUGIN_MODULE_PREFIX = 'plugin_'
PLUGIN_PACK_MODULE = 'plugin_pack'
@dataclass(frozen=True)
class SettingField:
    key: str
    label: str
    label_en: str
    kind: str = 'text'
    required: bool = False
    help: str = ''
    help_en: str = ''
    default: str = ''
    def as_dict(self) -> Dict[str, Any]:
        return {'key': self.key, 'label': self.label, 'label_en': self.label_en, 'kind': self.kind, 'required': self.required, 'help': self.help, 'help_en': self.help_en, 'default': self.default}
@dataclass(frozen=True)
class PluginManifest:
    id: str
    title: str
    title_en: str
    summary: str
    summary_en: str
    category: str
    marketplaces: Tuple[str, ...]
    settings: Tuple[SettingField, ...] = ()
    product_settings: Tuple[SettingField, ...] = ()
    messages: Tuple[BuyerMessage, ...] = ()
    commands: Tuple[str, ...] = ()
    commands_switchable: Tuple[str, ...] = ()
    available: bool = True
    owner_preview: bool = False
    def is_open(self) -> bool:
        if self.available:
            return True
        else:
            from app.services.licence_grants import given_by_name
            from app.services.supplier_modules import is_owner_panel
            if self.owner_preview and is_owner_panel():
                return True
            else:
                return given_by_name(self.module)
    @property
    def module(self) -> str:
        return f'{PLUGIN_MODULE_PREFIX}{self.id}'
    @property
    def source(self) -> str:
        return f'{PLUGIN_SOURCE_PREFIX}{self.id}'
    @property
    def secret_keys(self) -> List[str]:
        return [f.key for f in self.settings if f.kind == 'secret']
    def as_dict(self) -> Dict[str, Any]:
        # ***<module>.PluginManifest.as_dict: Failure: Different control flow
        return {'id': self.id, 'module': self.module, 'title': self.title, 'title_en': self.title_en, 'summary': self.summary, 'summary_en': self.summary_en, 'category': self.category, 'marketplaces': list(self.marketplaces), 'settings': [f.as_dict() for f in self.settings], 'product_settings': [m.as_dict() for m in self.messages], 'messages': list(self.commands), 'commands_switchable': list(self.commands_switchable), 'available': self.is_open()}
class Outcome(str, Enum):
    DELIVERED = 'delivered'
    WAITING_BUYER = 'waiting_buyer'
    PROCESSING = 'processing'
    MANUAL = 'manual'
    REFUND = 'refund'
    REFUNDED = 'refunded'
    REPLY = 'reply'
@dataclass
class PluginResult:
    outcome: Outcome
    message: str = ''
    reason: str = ''
    supplier_order_id: Optional[str] = None
    cost_rub: Optional[float] = None
    uncertain: bool = False
@dataclass
class OrderContext:
    marketplace: str
    quantity: int
    settings: Dict[str, Any]
    product_settings: Dict[str, Any]
    options: List[Dict[str, Any]] = field(default_factory=list)
    details: Dict[str, Any] = field(default_factory=dict)
@dataclass
class MessageContext:
    text: str
    order: Order
    product: Product
    settings: Dict[str, Any]
    product_settings: Dict[str, Any]
class SellerPlugin(ABC):
    manifest: ClassVar[PluginManifest]
    poll_interval_seconds: ClassVar[int] = 0
    supplier_prefix: ClassVar[str] = ''
    reply_only_statuses: ClassVar[Tuple[str, ...]] = ()
    @abstractmethod
    async def on_order(self, db: AsyncSession, order: Order, product: Product, ctx: OrderContext) -> PluginResult:
        pass
    async def on_buyer_message(self, db: AsyncSession, ctx: MessageContext) -> Optional[PluginResult]:
        pass
    async def check_progress(self, db: AsyncSession, order: Order, product: Product, settings: Dict[str, Any]) -> Optional[PluginResult]:
        pass
    async def availability(self, db: AsyncSession, product: Product, settings: Dict[str, Any]) -> Optional[int]:
        pass
    async def check_settings(self, settings: Dict[str, Any]) -> str:
        return ''
    def poll_blocked(self, order: Order, settings: Dict[str, Any]) -> bool:
        return False
    async def on_mark_cleared(self, db: AsyncSession, order: Order) -> None:
        pass
    def hold_reason(self, product_id: int) -> str:
        return ''
    def validate_settings(self, values: Dict[str, Any]) -> str:
        return ''
    def validate_product_config(self, config: Dict[str, Any]) -> str:
        return ''
    def preserve_product_config(self, existing: Dict[str, Any], merged: Dict[str, Any]) -> Dict[str, Any]:
        return merged