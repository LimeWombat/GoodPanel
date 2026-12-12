# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/models/ai_draft.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from datetime import datetime, timezone
from sqlalchemy import DateTime, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column
from app.db.base import Base
KIND_CHAT = 'chat'
KIND_REVIEW = 'review'
STATUS_PENDING = 'pending'
STATUS_DRAFT = 'draft'
STATUS_SENT = 'sent'
STATUS_USED = 'used'
STATUS_DISMISSED = 'dismissed'
STATUS_FAILED = 'failed'
STATUS_SKIPPED = 'skipped'
class AiDraft(Base):
    __tablename__ = 'ai_drafts'
    __table_args__ = (UniqueConstraint('kind', 'source_key', name='uq_ai_drafts_kind_source'),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    kind: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    target_id: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    source_key: Mapped[str] = mapped_column(String(64), nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False, default='')
    status: Mapped[str] = mapped_column(String(16), nullable=False, default=STATUS_PENDING, index=True)
    error: Mapped[str] = mapped_column(String(200), nullable=False, default='')
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc), index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))