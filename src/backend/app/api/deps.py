# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/api/deps.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from typing import Optional
from fastapi import Depends, HTTPException, Request, Security, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.config import settings
from app.core.local_request import is_local_request
from app.core.security import decode_access_token, password_version
from app.db.session import get_db
from app.models.user import User
security = HTTPBearer(auto_error=False)
async def get_current_user_optional(auth_header: Optional[HTTPAuthorizationCredentials]=Security(security), db: AsyncSession=Depends(get_db)) -> Optional[User]:
    if not auth_header:
        return
    else:
        token = auth_header.credentials
        payload = decode_access_token(token)
        if not payload or 'sub' not in payload:
            return None
        else:
            user_id = payload['sub']
            try:
                user_id_int = int(user_id)
            except (ValueError, TypeError):
                return
            res = await db.execute(select(User).where(User.id == user_id_int))
            user = res.scalars().first()
            if user is None or payload.get('pv') != password_version(user.hashed_password):
                return None
            else:
                return user
async def get_current_active_user(request: Request, auth_header: Optional[HTTPAuthorizationCredentials]=Security(security), db: AsyncSession=Depends(get_db)) -> User:
    user = await get_current_user_optional(auth_header=auth_header, db=db)
    if user and user.is_active:
        return user
    else:
        if auth_header:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail='Недействительный или истекший токен авторизации', headers={'WWW-Authenticate': 'Bearer'})
        else:
            if settings.ENVIRONMENT == 'production':
                raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail='Требуется авторизация', headers={'WWW-Authenticate': 'Bearer'})
            else:
                if settings.ENVIRONMENT == 'development' and is_local_request(request):
                    res = await db.execute(select(User).where(User.is_active == True).limit(1))
                    fallback_user = res.scalars().first()
                    if fallback_user:
                        return fallback_user
                raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail='Требуется авторизация', headers={'WWW-Authenticate': 'Bearer'})