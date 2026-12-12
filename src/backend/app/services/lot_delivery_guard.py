# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/lot_delivery_guard.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import re
from typing import Any, Dict, List, Optional, Tuple
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from app.models.cloned_lot import ClonedLot
from app.models.order import Order, OrderStatus
from app.models.product import Product
from app.plugins import catalog
from app.plugins.seller import SellerPlugin
OPEN_ORDER_STATUSES = (OrderStatus.PENDING.value, OrderStatus.PAID.value, 'paid_waiting_delivery', OrderStatus.RESERVING.value, OrderStatus.WAITING_BUYER_INPUT.value, OrderStatus.SUPPLIER_PROCESSING.value, OrderStatus.REQUIRES_MANUAL.value)
_GGSEL_TAIL_RE = re.compile('GG-?(\\d+)$', re.IGNORECASE)
def _escape_like(value: str) -> str:
    return value.replace('\\', '\\\\').replace('%', '\\%').replace('_', '\\_')
async def is_supplier_lot(db: AsyncSession, account_id: int, marketplace: str, lot_id: str) -> bool:
    conds = [ClonedLot.target_lot_id == lot_id]
    is_ggsel_digits = marketplace == 'ggsel' and lot_id.isascii() and lot_id.isdigit()
    if is_ggsel_digits:
        conds.extend([ClonedLot.target_lot_id.like(f'%GG{lot_id}'), ClonedLot.target_lot_id.like(f'%GG-{lot_id}')])
    rows = await db.execute(select(ClonedLot.target_lot_id).where(ClonedLot.target_account_id == account_id, or_(ClonedLot.status.is_(None), ClonedLot.status != 'deleted'), or_(*conds)))
    for tid, in rows.all():
        clean = str(tid or '').strip()
        if clean == lot_id:
            return True
        else:
            if is_ggsel_digits:
                m = _GGSEL_TAIL_RE.search(clean)
                if m and m.group(1) == lot_id:
                        return True
    return False
def public_product_config(plugin_id: Optional[str], product: Product) -> Tuple[Dict[str, Any], List[str]]:
    if not plugin_id:
        return ({}, [])
    else:
        stored = catalog.product_settings(product)
        plugin = catalog.get(plugin_id)
        if plugin is None:
            return ({}, [])
        else:
            secret_keys = {f.key for f in plugin.manifest.product_settings if f.kind == 'secret'}
            plain = {k: v for k, v in stored.items() if k not in secret_keys}
            secrets_set = sorted((k for k in secret_keys if stored.get(k) not in (None, '')))
            return (plain, secrets_set)
def merge_product_config(plugin: SellerPlugin, existing: Dict[str, Any], incoming: Dict[str, Any]) -> Dict[str, Any]:
    allowed = {f.key for f in plugin.manifest.product_settings}
    secret_keys = {f.key for f in plugin.manifest.product_settings if f.kind == 'secret'}
    merged = {k: v for k, v in incoming.items() if k in allowed and k not in secret_keys}
    for key in secret_keys:
        if key not in incoming:
            if existing.get(key) not in (None, ''):
                merged[key] = existing[key]
            continue
        else:
            val = incoming[key]
            if val is None:
                continue
            else:
                if isinstance(val, str) and (not val.strip()):
                    if existing.get(key) not in (None, ''):
                        merged[key] = existing[key]
                    continue
                else:
                    merged[key] = val
    return plugin.preserve_product_config(existing, merged)
async def open_orders(db: AsyncSession, product_id: Optional[int], account_id: Optional[int]=None, lot_ids: Optional[List[str]]=None) -> int:
    conds = []
    if product_id is not None:
        conds.append(Order.product_id == product_id)
    ids = [str(i) for i in lot_ids or [] if i]
    if ids and account_id is not None:
        conds.append(Order.external_product_id.in_(ids) & (Order.marketplace_account_id == account_id))
    else:
        if ids:
            conds.append(Order.external_product_id.in_(ids))
    if not conds:
        return 0
    else:
        row = await db.execute(select(func.count(Order.id)).where(or_(*conds), Order.status.in_(OPEN_ORDER_STATUSES)))
        return int(row.scalar() or 0)
async def open_unmatched_orders(db: AsyncSession, product: Optional[Product], exclude_account_id: Optional[int]=None, exclude_lot_ids: Optional[List[str]]=None) -> int:
    if product is None:
        return 0
    else:
        conds = []
        title = (product.funpay_title or '').strip()
        if title:
            by_fp = (Order.marketplace == 'funpay') & or_(Order.product_name == title, Order.product_name.like(_escape_like(title) + ', %', escape='\\'))
            if product.funpay_account_id is not None:
                by_fp = by_fp & (Order.marketplace_account_id == product.funpay_account_id)
            conds.append(by_fp)
        for mp, oid in [('funpay', product.funpay_lot_id), ('ggsel', product.ggsel_offer_id), ('digiseller', product.digiseller_id)]:
            if oid:
                conds.append((Order.marketplace == mp) & (Order.external_product_id == str(oid)))
        if not conds:
            return 0
        else:
            filters = [Order.product_id.is_(None), Order.status.in_(OPEN_ORDER_STATUSES), or_(*conds)]
            ex_ids = [str(i) for i in exclude_lot_ids or [] if i]
            if ex_ids:
                if exclude_account_id is not None:
                    filters.append(or_(Order.external_product_id.is_(None), ~Order.external_product_id.in_(ex_ids), Order.marketplace_account_id.is_(None), Order.marketplace_account_id != exclude_account_id))
                else:
                    filters.append(or_(Order.external_product_id.is_(None), ~Order.external_product_id.in_(ex_ids)))
            row = await db.execute(select(func.count(Order.id)).where(*filters))
            return int(row.scalar() or 0)