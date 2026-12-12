# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/models/blacklist.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from datetime import datetime
from sqlalchemy import DateTime, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func
from app.db.base import Base
class BlacklistUser(Base):
    __tablename__ = 'blacklist_users'
    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    marketplace: Mapped[str] = mapped_column(String(50), nullable=False)
    user_identifier: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), server_default=func.now())