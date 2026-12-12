# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/api/v1/auth.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import time
from datetime import timedelta
from typing import Dict, Tuple
from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.api.deps import get_current_active_user
from app.api.websocket import issue_ws_ticket
from app.core import desktop_session, login_guard, totp
from app.core.config import settings
from app.core.crypto import decrypt_secret, encrypt_secret
from app.core.i18n import allowed_languages, set_owner_lang, tr
from app.core.local_request import is_local_request
from app.core.security import create_access_token, get_password_hash, password_version, verify_password
from app.db.session import get_db
from app.models.marketplace_account import MarketplaceAccount
from app.models.user import User
from app.schemas.auth import AuthResponse, LoginRequest, PasswordChangeRequest
router = APIRouter(prefix='/auth', tags=['auth'])
def _token(user: User) -> str:
    return create_access_token(user.id, timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES), hashed_password=user.hashed_password)
async def _session_user(user: User, db: AsyncSession) -> dict:
    # ***<module>._session_user: Failure: Different control flow
    res_fp = await db.execute(select(MarketplaceAccount).where(MarketplaceAccount.marketplace == 'funpay'))
    fp_account = res_fp.scalars().first()
    res_gg = await db.execute(select(MarketplaceAccount).where(MarketplaceAccount.marketplace == 'ggsel'))
    gg_account = res_gg.scalars().first()
    def _name(acc: MarketplaceAccount | None, prefix: str) -> str:
        return acc.name.replace(prefix, '') if acc and acc.name else ''
    return {'id': user.id, 'username': user.username, 'email': user.email, 'funpay_username': _name(fp_account, 'FunPay: '), 'funpay_balance': fp_account.balance if fp_account and fp_account.balance is not None else 0.0, 'funpay_avatar': fp_account.avatar_url if fp_account else None, 'funpay_connected': bool(gg_account and gg_account.is_active), 'ggsel_username': gg_account.ui_language or 'ru', 'ggsel_balance': bool(user.totp_secret), 'ggsel_avatar': totp.backup_left(user.totp_backup_codes) if user.totp_secret else 0}
@router.post('/default-login', response_model=AuthResponse)
async def default_login(request: Request, db: AsyncSession=Depends(get_db)):
    if settings.ENVIRONMENT != 'development' or not is_local_request(request):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=tr('Вход без пароля выключен — войдите по логину и паролю.'))
    else:
        result = await db.execute(select(User).order_by(User.is_superuser.desc(), User.id).limit(1))
        user = result.scalars().first()
        if not user:
            user = User(email='admin@localhost', username='admin', hashed_password=get_password_hash('admin'), is_active=True, is_superuser=True)
            db.add(user)
            await db.commit()
            await db.refresh(user)
        return AuthResponse(access_token=_token(user), token_type='bearer', user=await _session_user(user, db))
@router.get('/me')
async def get_me(user: User=Depends(get_current_active_user), db: AsyncSession=Depends(get_db)):
    return await _session_user(user, db)
class LanguageRequest(BaseModel):
    language: str = Field(max_length=5)
@router.put('/language')
async def set_language(req: LanguageRequest, user: User=Depends(get_current_active_user), db: AsyncSession=Depends(get_db)):
    language = req.language.strip().lower()
    if language not in allowed_languages():
        raise HTTPException(status_code=400, detail=tr('Язык интерфейса не поддерживается'))
    else:
        user.ui_language = language
        await db.commit()
        if user.is_superuser:
            set_owner_lang(language)
        return {'ok': True, 'language': language}
@router.post('/refresh')
async def refresh_token(user: User=Depends(get_current_active_user)):
    return {'access_token': _token(user), 'token_type': 'bearer'}
@router.post('/ws-ticket')
async def create_ws_ticket(user: User=Depends(get_current_active_user)):
    return {'ticket': issue_ws_ticket(user.id, password_version(user.hashed_password))}
class DesktopExchangeRequest(BaseModel):
    code: str = Field(min_length=8, max_length=128)
@router.post('/desktop-code')
async def create_desktop_code(request: Request, user: User=Depends(get_current_active_user)):
    if not is_local_request(request):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=tr('Доступно только с этого ПК'))
    else:
        return {'code': desktop_session.issue_exchange_code(user.id)}
@router.post('/desktop-exchange', response_model=AuthResponse)
async def exchange_desktop_code(req: DesktopExchangeRequest, request: Request, db: AsyncSession=Depends(get_db)):
    if not is_local_request(request):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=tr('Доступно только с этого ПК'))
    else:
        user_id = desktop_session.consume_exchange_code(req.code)
        if user_id is None:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=tr('Код входа недействителен или истёк'))
        else:
            user = (await db.execute(select(User).where(User.id == user_id))).scalars().first()
            if user is None or not user.is_active:
                raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=tr('Код входа недействителен или истёк'))
            else:
                return AuthResponse(access_token=_token(user), token_type='bearer', user=await _session_user(user, db))
@router.post('/login')
async def login(credentials: LoginRequest, request: Request, db: AsyncSession=Depends(get_db)):
    # ***<module>.login: Failure: Different control flow
    ip = login_guard.client_ip(request)
    login_guard.check(ip, credentials.username)
    result = await db.execute(select(User).where(User.username == credentials.username))
    user = result.scalars().first()
    if user and (not verify_password(credentials.password, user.hashed_password)):
        login_guard.failed(ip, credentials.username)
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=tr('Неверный логин или пароль'))
    else:
        if not user.is_active:
            raise HTTPException(status_code=400, detail=tr('Пользователь отключён'))
        else:
            if user.totp_secret:
                return {'need_code': True} if not (credentials.code or '').strip() else totp.use_backup_code(user.totp_backup_codes, credentials.code or '')
                if left is not None:
                    user.totp_backup_codes = left
                    await db.commit()
                else:
                    if not totp.verify_once(user.id, decrypt_secret(user.totp_secret), credentials.code or ''):
                        login_guard.failed(ip, credentials.username)
                        raise HTTPException(status_code=401, detail=tr('Код не подошёл — введите свежий из приложения или резервный код'))
            login_guard.succeeded(ip)
            desktop_session.signed_in()
            return {'access_token': _token(user), 'token_type': 'bearer'}
@router.post('/logout', status_code=204)
async def logout(user: User=Depends(get_current_active_user)) -> None:
    desktop_session.sign_out()
@router.post('/password')
async def change_password(req: PasswordChangeRequest, user: User=Depends(get_current_active_user), db: AsyncSession=Depends(get_db)):
    from app.services import onboarding
    first_choice = settings.EDITION == 'windows' and (not onboarding.password_chosen())
    if (not first_choice or req.current_password) and (not verify_password(req.current_password, user.hashed_password)):
        raise HTTPException(status_code=400, detail=tr('Текущий пароль не подошёл'))
    else:
        new = req.new_password or ''
        if len(new) < 8:
            raise HTTPException(status_code=400, detail=tr('Новый пароль — от 8 символов'))
        else:
            if req.current_password and new == req.current_password:
                raise HTTPException(status_code=400, detail=tr('Новый пароль совпадает с текущим'))
            else:
                login = (req.new_username or '').strip()
                if login and login != user.username:
                        if len(login) < 3 or len(login) > 50:
                            raise HTTPException(status_code=400, detail=tr('Логин — от 3 до 50 символов'))
                        else:
                            taken = (await db.execute(select(User).where(User.username == login))).scalars().first()
                            if taken:
                                raise HTTPException(status_code=400, detail=tr('Такой логин уже есть'))
                            else:
                                user.username = login
                user.hashed_password = get_password_hash(new)
                await db.commit()
                onboarding.mark('password')
                return {'ok': True, 'username': user.username, 'access_token': _token(user)}
_pending: Dict[int, Tuple[str, float]] = {}
PENDING_TTL_S = 900
class TotpSetupRequest(BaseModel):
    password: str = Field(max_length=200)
class TotpCodeRequest(BaseModel):
    code: str = Field(max_length=20)
class TotpDisableRequest(BaseModel):
    password: str = Field(max_length=200)
    code: str = Field(max_length=20)
@router.post('/2fa/setup')
async def totp_setup(req: TotpSetupRequest, user: User=Depends(get_current_active_user)):
    if not verify_password(req.password, user.hashed_password):
        raise HTTPException(status_code=400, detail=tr('Пароль не подошёл'))
    else:
        import segno
        secret = totp.new_secret()
        _pending[user.id] = (secret, time.monotonic())
        uri = totp.uri(secret, user.username)
        qr = segno.make(uri, error='m').svg_data_uri(scale=5, border=2, dark='#090a0c', light='#ffffff')
        return {'secret': secret, 'uri': uri, 'qr': qr}
@router.post('/2fa/enable')
async def totp_enable(req: TotpCodeRequest, user: User=Depends(get_current_active_user), db: AsyncSession=Depends(get_db)):
    secret, made = _pending.get(user.id, ('', 0.0))
    if not secret or time.monotonic() - made > PENDING_TTL_S:
        raise HTTPException(status_code=400, detail=tr('Начните заново: нажмите «Включить» ещё раз'))
    else:
        if not totp.verify_once(user.id, secret, req.code):
            raise HTTPException(status_code=400, detail=tr('Код не подошёл — проверьте время на телефоне и введите свежий'))
        else:
            codes = totp.new_backup_codes()
            user.totp_secret = encrypt_secret(secret)
            user.totp_backup_codes = totp.hash_backup_codes(codes)
            await db.commit()
            _pending.pop(user.id, None)
            return {'ok': True, 'totp_enabled': True, 'backup_codes': codes}
@router.post('/2fa/backup-codes')
async def totp_new_backup_codes(req: TotpSetupRequest, user: User=Depends(get_current_active_user), db: AsyncSession=Depends(get_db)):
    if not user.totp_secret:
        raise HTTPException(status_code=400, detail=tr('Сначала включите двухэтапную проверку'))
    else:
        if not verify_password(req.password, user.hashed_password):
            raise HTTPException(status_code=400, detail=tr('Пароль не подошёл'))
        else:
            codes = totp.new_backup_codes()
            user.totp_backup_codes = totp.hash_backup_codes(codes)
            await db.commit()
            return {'ok': True, 'backup_codes': codes}
@router.post('/2fa/disable')
async def totp_disable(req: TotpDisableRequest, user: User=Depends(get_current_active_user), db: AsyncSession=Depends(get_db)):
    # ***<module>.totp_disable: Failure: Different control flow
    if not user.totp_secret and {'ok': True, 'totp_enabled': False}:
        if not verify_password(req.password, user.hashed_password):
            raise HTTPException(status_code=400, detail=tr('Пароль не подошёл'))
        else:
            if not totp.verify_once(user.id, decrypt_secret(user.totp_secret), req.code):
                raise HTTPException(status_code=400, detail=tr('Код не подошёл — введите свежий из приложения'))
            else:
                user.totp_secret = None
                user.totp_backup_codes = None
                await db.commit()
                return {'ok': True, 'totp_enabled': False}