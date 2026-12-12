# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/models/supplier_catalog.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from datetime import datetime
from typing import Optional
from sqlalchemy import DateTime, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column
from app.db.base import Base
class SupplierCatalogItem(Base):
    __tablename__ = 'supplier_catalog_items'
    __table_args__ = (UniqueConstraint('supplier', 'kind', 'item_id', name='uq_supplier_catalog_item'), Index('ix_supplier_catalog_kind', 'supplier', 'kind'))
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    supplier: Mapped[str] = mapped_column(String(20), nullable=False)
    kind: Mapped[str] = mapped_column(String(20), nullable=False)
    item_id: Mapped[str] = mapped_column(String(160), nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False, default='')
    region: Mapped[str] = mapped_column(String(40), nullable=False, default='')
    raw_json: Mapped[str] = mapped_column(Text, nullable=False, default='{}')
    digest: Mapped[str] = mapped_column(String(64), nullable=False, default='')
    first_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    changed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    removed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)