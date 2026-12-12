# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/models/catalog_demand.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from datetime import datetime
from typing import Optional
from sqlalchemy import Boolean, DateTime, Float, Index, Integer, String
from sqlalchemy.orm import Mapped, mapped_column
from app.db.base import Base
class CatalogDemand(Base):
    __tablename__ = 'catalog_demand'
    __table_args__ = (Index('ix_catalog_demand_snapshot_cat', 'snapshot_at', 'category'),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    snapshot_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    category: Mapped[str] = mapped_column(String(20), nullable=False)
    supplier: Mapped[str] = mapped_column(String(20), nullable=False, default='nova', server_default='nova')
    nova_id: Mapped[str] = mapped_column(String(120), nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False, default='')
    group_name: Mapped[str] = mapped_column(String(255), nullable=False, default='')
    region: Mapped[str] = mapped_column(String(20), nullable=False, default='')
    in_stock: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    region_ok: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    region_note: Mapped[str] = mapped_column(String(255), nullable=False, default='')
    wholesale_rub: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    sold: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    offers: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    median_rub: Mapped[Optional[float]] = mapped_column(Float, nullable=True)