# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/models/steam_new_release.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from datetime import date, datetime, timezone
from typing import Optional
from sqlalchemy import Boolean, Date, DateTime, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column
from app.db.base import Base
def _now() -> datetime:
    return datetime.now(timezone.utc)
class SteamNewRelease(Base):
    __tablename__ = 'steam_new_releases'
    appid: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False, default='')
    image_url: Mapped[str] = mapped_column(String(500), nullable=False, default='')
    release_text: Mapped[str] = mapped_column(String(60), nullable=False, default='')
    release_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    upcoming: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    lists_json: Mapped[str] = mapped_column(Text, nullable=False, default='{}')
    reviews: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    players: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    first_day_peak: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    suppliers_json: Mapped[str] = mapped_column(Text, nullable=False, default='{}')
    first_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_now)
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_now, index=True)
    checked_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    notified_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    hidden: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)