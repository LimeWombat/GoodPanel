# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/order_part.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import re
from dataclasses import dataclass, field
from typing import Any, Dict, Iterable, Literal, Optional, Set, Tuple
from sqlalchemy import inspect as sa_inspect
from sqlalchemy import select
from sqlalchemy.exc import NoInspectionAvailable
from sqlalchemy.ext.asyncio import AsyncSession
from app.models.cloned_lot import ClonedLot
from app.models.order import OrderStatus
from app.models.product import Product
from app.plugins import catalog
from app.plugins.seller import PLUGIN_SOURCE_PREFIX
Part = Literal['own', 'supplier']
PARTS: Tuple[str, ...] = ('own', 'supplier')
_GG_TAIL = re.compile('GG-?(\\d+)$', re.IGNORECASE)
def _mp_kind(marketplace: Optional[str]) -> str:
    mp = (marketplace or '').lower().strip()
    if mp in ['digiseller', 'plati']:
        return 'plati'
    else:
        if 'ggsel' in mp or 'gg' in mp:
            return 'ggsel'
        else:
            if 'funpay' in mp or 'fp' in mp:
                return 'funpay'
            else:
                return 'other'
@dataclass
class SupplierLotIndex:
    ggsel: Set[Tuple[Optional[int], str]] = field(default_factory=set)
    plati: Set[Tuple[Optional[int], str]] = field(default_factory=set)
    plain_ids: Set[str] = field(default_factory=set)
    names: Set[str] = field(default_factory=set)
    ggsel_names: Set[Tuple[Optional[int], str]] = field(default_factory=set)
    plugin_products: Dict[int, str] = field(default_factory=dict)
    def add_plugin_product(self, product_id: int, plugin_id: str='plugin') -> None:
        self.plugin_products[product_id] = plugin_id
    def has_plugin_product(self, product_id: Optional[int]) -> bool:
        return product_id is not None and product_id in self.plugin_products
    def plugin_id_for_product(self, product_id: Optional[int]) -> Optional[str]:
        return self.plugin_products.get(product_id) if product_id is not None else None
    def add(self, account_id: Optional[int], target_lot_id: Optional[str], status: Optional[str], game_name: Optional[str], source_lot_title: Optional[str]) -> None:
        tid = str(target_lot_id or '').strip()
        if tid:
            m = _GG_TAIL.search(tid)
            if m:
                self.ggsel.add((account_id, m.group(1)))
            self.plati.add((account_id, tid))
            self.plain_ids.add(tid)
        if status in ['deleted', 'template']:
            return
        else:
            for name in [game_name, source_lot_title]:
                if name:
                    self.names.add(name)
                    self.ggsel_names.add((account_id, name))
    def has_lot(self, marketplace: Optional[str], account_id: Optional[int], product_id: Any, name: Optional[str]) -> bool:
        kind = _mp_kind(marketplace)
        raw = '' if product_id is None else str(product_id).strip()
        if kind == 'ggsel':
            nums = re.findall('\\d+', raw)
            if nums and (account_id, nums[(-1)]) in self.ggsel:
                return True
            else:
                return bool(name) and (account_id, name) in self.ggsel_names
        else:
            if kind == 'plati':
                return bool(raw) and account_id is not None and ((account_id, raw) in self.plati)
            else:
                if raw and raw in self.plain_ids:
                    return True
                else:
                    return bool(name) and name in self.names
async def load_supplier_lot_index(db: AsyncSession) -> SupplierLotIndex:
    index = SupplierLotIndex()
    rows = await db.execute(select(ClonedLot.target_account_id, ClonedLot.target_lot_id, ClonedLot.status, ClonedLot.game_name, ClonedLot.source_lot_title))
    for account_id, target_lot_id, status, game_name, title in rows.all():
        index.add(account_id, target_lot_id, status, game_name, title)
    plugin_rows = await db.execute(select(Product.id, Product.delivery_source).where(Product.delivery_source.like(f'{PLUGIN_SOURCE_PREFIX}%')))
    for product_id, delivery_source in plugin_rows.all():
        pid = catalog.plugin_id_of_source(delivery_source)
        if pid is not None:
            index.add_plugin_product(product_id, pid)
    return index
def _loaded_delivery_source(order: Any) -> Optional[str]:
    direct = getattr(order, 'delivery_source', None)
    if isinstance(direct, str):
        return direct
    else:
        try:
            state = sa_inspect(order)
        except NoInspectionAvailable:
            product = getattr(order, 'product', None)
        else:
            product = None if 'product' in state.unloaded else getattr(order, 'product', None)
        source = getattr(product, 'delivery_source', None) if product is not None else None
        return source if isinstance(source, str) else None
def order_part(index: SupplierLotIndex, *, marketplace: Optional[str], account_id: Optional[int], external_product_id: Any, product_name: Optional[str], supplier_order_id: Optional[str]=None, status: Optional[str]=None, delivery_source: Optional[str]=None, product_id: Optional[int]=None) -> Part:
    sid = str(supplier_order_id or '').strip()
    if sid:
        return 'own' if catalog.plugin_id_of_supplier(sid) is not None else 'supplier'
    else:
        plugin_product = catalog.is_plugin_source(delivery_source) if delivery_source is not None else index.has_plugin_product(product_id)
        if plugin_product:
            return 'own'
        else:
            if str(status or '').strip().lower() == OrderStatus.SUPPLIER_PROCESSING.value:
                return 'supplier'
            else:
                if index.has_lot(marketplace, account_id, external_product_id, product_name):
                    return 'supplier'
                else:
                    return 'own'
def part_of_order(index: SupplierLotIndex, order: Any) -> Part:
    return order_part(index, marketplace=getattr(order, 'marketplace', None), account_id=getattr(order, 'marketplace_account_id', None), external_product_id=getattr(order, 'external_product_id', None), product_name=getattr(order, 'product_name', None), supplier_order_id=getattr(order, 'supplier_order_id', None), status=getattr(order, 'status', None), delivery_source=_loaded_delivery_source(order), product_id=getattr(order, 'product_id', None))
def order_plugin_id(index: SupplierLotIndex, *, supplier_order_id: Optional[str]=None, delivery_source: Optional[str]=None, product_id: Optional[int]=None) -> Optional[str]:
    sid = str(supplier_order_id or '').strip()
    if sid:
        return catalog.plugin_id_of_supplier(sid)
    else:
        if delivery_source is not None:
            return catalog.plugin_id_of_source(delivery_source)
        else:
            return index.plugin_id_for_product(product_id)
def plugin_id_of_order(index: SupplierLotIndex, order: Any) -> Optional[str]:
    return order_plugin_id(index, supplier_order_id=getattr(order, 'supplier_order_id', None), delivery_source=_loaded_delivery_source(order), product_id=getattr(order, 'product_id', None))
def parse_part(value: Optional[str]) -> Optional[Part]:
    if value in PARTS:
        return value
    else:
        return None
def only_part(orders: Iterable[Any], index: SupplierLotIndex, part: Optional[Part]) -> list[Any]:
    if part is None:
        return list(orders)
    else:
        return [o for o in orders if part_of_order(index, o) == part]
async def fill_order_parts(db: AsyncSession, orm_orders: Iterable[Any], targets: Optional[Iterable[Any]]=None) -> None:
    orders = [o for o in orm_orders if o is not None]
    if not orders:
        return
    else:
        index = await load_supplier_lot_index(db)
        by_id = {getattr(o, 'id', None): (part_of_order(index, o), plugin_id_of_order(index, o)) for o in orders}
        for item in orders if targets is None else targets:
            if item is not None:
                item.part, item.plugin_id = by_id.get(getattr(item, 'id', None), (None, None))