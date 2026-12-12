# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/models/autoresponder_rule.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from enum import Enum
from sqlalchemy import Boolean, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column
from app.db.base import Base, TimestampMixin
class RuleTriggerType(str, Enum):
    KEYWORD = 'keyword'
    CONTAINS = 'contains'
    EXACT = 'exact'
    REGEX = 'regex'
    FIRST_MESSAGE = 'first_message'
    ON_ORDER = 'on_order'
class AutoresponderRule(Base, TimestampMixin):
    __tablename__ = 'autoresponder_rules'
    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    trigger_type: Mapped[str] = mapped_column(String(50), default=RuleTriggerType.KEYWORD.value, nullable=False)
    pattern: Mapped[str] = mapped_column(String(255), nullable=False)
    response_template: Mapped[str] = mapped_column(Text, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    send_telegram_alert: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    priority: Mapped[int] = mapped_column(Integer, default=0, nullable=False)