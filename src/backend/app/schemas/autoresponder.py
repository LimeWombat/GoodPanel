# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/schemas/autoresponder.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from datetime import datetime
from typing import Optional
from pydantic import BaseModel
from app.models.autoresponder_rule import RuleTriggerType
class AutoresponderRuleBase(BaseModel):
    name: str
    trigger_type: str = RuleTriggerType.KEYWORD.value
    pattern: str
    response_template: str
    is_active: bool = True
    send_telegram_alert: bool = False
    priority: int = 0
class AutoresponderRuleCreate(AutoresponderRuleBase):
    pass
class AutoresponderRuleUpdate(BaseModel):
    name: Optional[str] = None
    trigger_type: Optional[str] = None
    pattern: Optional[str] = None
    response_template: Optional[str] = None
    is_active: Optional[bool] = None
    send_telegram_alert: Optional[bool] = None
    priority: Optional[int] = None
class AutoresponderRuleOut(AutoresponderRuleBase):
    id: int
    created_at: datetime
    updated_at: datetime
    class Config:
        from_attributes = True