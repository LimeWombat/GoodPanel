# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/models/funpay_auth_state.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from typing import Optional
from sqlalchemy import Float, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column
from app.db.base import Base
class FunPayAuthState(Base):
    __tablename__ = 'funpay_auth_states'
    account_id: Mapped[int] = mapped_column(Integer, ForeignKey('marketplace_accounts.id', ondelete='CASCADE'), primary_key=True)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default='ok')
    first_fail_at: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    fail_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    lost_at: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    last_alert_at: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    pending_alert: Mapped[Optional[str]] = mapped_column(String(16), nullable=True)