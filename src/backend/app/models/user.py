# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/models/user.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from sqlalchemy import Boolean, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column
from app.db.base import Base, TimestampMixin
class User(Base, TimestampMixin):
    __tablename__ = 'users'
    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    username: Mapped[str] = mapped_column(String(100), unique=True, index=True, nullable=False)
    hashed_password: Mapped[str] = mapped_column(String(255), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_superuser: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    ui_language: Mapped[str] = mapped_column(String(5), default='ru', server_default='ru', nullable=False)
    totp_secret: Mapped[str | None] = mapped_column(String(255), nullable=True)
    totp_backup_codes: Mapped[str | None] = mapped_column(Text, nullable=True)
    funpay_golden_key: Mapped[str | None] = mapped_column(String(255), nullable=True)
    ggsel_api_key: Mapped[str | None] = mapped_column(String(255), nullable=True)
    plati_seller_id: Mapped[str | None] = mapped_column(String(100), nullable=True)
    plati_api_key: Mapped[str | None] = mapped_column(String(255), nullable=True)