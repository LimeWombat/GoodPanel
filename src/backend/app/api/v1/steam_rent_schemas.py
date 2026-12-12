# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/api/v1/steam_rent_schemas.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from __future__ import annotations
from typing import List, Optional
from pydantic import BaseModel, Field, field_validator
from app.core.i18n import tr
class RentAccountIn(BaseModel):
    title: str = Field('', max_length=128)
    login: str = Field(..., min_length=1, max_length=128)
    password: str = Field(..., min_length=1, max_length=256)
    games: str = Field('', max_length=255)
    note: str = Field('', max_length=2000)
    mafile_json: Optional[str] = Field(None, max_length=20000)
    proxy: str = Field('', max_length=500)
    product_ids: List[int] = Field(default_factory=list)
    @field_validator('login')
    @classmethod
    def _login_not_blank(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError(tr('Укажите логин аккаунта Steam'))
        else:
            return v
class RentAccountUpdate(BaseModel):
    title: Optional[str] = Field(None, max_length=128)
    login: Optional[str] = Field(None, max_length=128)
    password: Optional[str] = Field(None, max_length=256)
    games: Optional[str] = Field(None, max_length=255)
    note: Optional[str] = Field(None, max_length=2000)
    mafile_json: Optional[str] = Field(None, max_length=20000)
    proxy: Optional[str] = Field(None, max_length=500)
    product_ids: Optional[List[int]] = None
class ReadyIn(BaseModel):
    password: Optional[str] = Field(None, max_length=256)