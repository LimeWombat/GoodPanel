# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/schemas/auth.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from datetime import datetime
from pydantic import BaseModel, Field
class LoginRequest(BaseModel):
    username: str = Field(max_length=100)
    password: str = Field(max_length=200)
    code: str | None = Field(default=None, max_length=20)
class Token(BaseModel):
    access_token: str
    token_type: str = 'bearer'
class UserCreate(BaseModel):
    email: str
    username: str
    password: str
class UserOut(BaseModel):
    id: int
    email: str
    username: str
    is_active: bool
    is_superuser: bool
    created_at: datetime
    funpay_golden_key: str | None = None
    ggsel_api_key: str | None = None
    plati_seller_id: str | None = None
    plati_api_key: str | None = None
    class Config:
        from_attributes = True
class AuthResponse(BaseModel):
    access_token: str
    token_type: str = 'bearer'
    user: dict
class PasswordChangeRequest(BaseModel):
    current_password: str = ''
    new_password: str
    new_username: str | None = None