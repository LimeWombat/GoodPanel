# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/models/offline_account.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from datetime import datetime, timezone
from typing import Optional
from sqlalchemy import Boolean, DateTime, Integer, String
from sqlalchemy.orm import Mapped, mapped_column
from app.db.base import Base
class OfflineAccount(Base):
    __tablename__ = 'offline_accounts'
    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    platform: Mapped[str] = mapped_column(String(32), default='steam', index=True)
    game_title: Mapped[str] = mapped_column(String(128), index=True, nullable=False)
    login: Mapped[str] = mapped_column(String(128), nullable=False)
    password_encrypted: Mapped[str] = mapped_column(String(512), nullable=False)
    shared_secret: Mapped[Optional[str]] = mapped_column(String(256), nullable=True)
    max_activations_per_day: Mapped[int] = mapped_column(Integer, default=5)
    activations_today: Mapped[int] = mapped_column(Integer, default=0)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(timezone.utc))
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))