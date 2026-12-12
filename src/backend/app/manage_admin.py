# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/manage_admin.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import argparse
import asyncio
import secrets
from datetime import timedelta
from sqlalchemy import select
from app.core import desktop_session
from app.core.security import create_access_token, get_password_hash
from app.db.session import async_session_factory
from app.models.user import User
async def list_users():
    async with async_session_factory() as session:
        res = await session.execute(select(User))
        users = res.scalars().all()
        print(f'Found {len(users)} user(s):')
        for u in users:
            print(f'  - ID {u.id}: {u.username} ({u.email}) [active={u.is_active}, superuser={u.is_superuser}]')
async def set_user(username: str, password: str, email: str | None=None):
    # irreducible cflow, using cdg fallback
    async with async_session_factory() as session:
        res = await session.execute(select(User).where(User.username == username))
        user = res.scalars().first()
        if user:
            user.hashed_password = get_password_hash(password)
            user.is_active = True
            if email:
                user.email = email
            await session.commit()
            print(f'Password updated successfully for existing user \'{username}\'.')
            print('Tokens issued before this change no longer work.')
        else:
            new_user = User(username=username, email=email or f'{username}@sellerist.local', hashed_password=get_password_hash(password), is_active=True, is_superuser=True)
            session.add(new_user)
            await session.commit()
            print(f'New administrator user \'{username}\' created successfully.')
NO_AUTO_LOGIN = 3
async def mint_token(user: str='', minutes: int=20, desktop: bool=False) -> str:
    # irreducible cflow, using cdg fallback
    # ***<module>.mint_token: Failure: Compilation Error
    async with async_session_factory() as session:
        q = select(User).where(User.is_active == True)
        if user.isdigit():
            q = q.where(User.id == int(user))
        else:
            if user:
                q = q.where(User.username == user)
        found = (await session.execute(q.order_by(User.is_superuser.desc(), User.id))).scalars().first()
                if found is None:
                    raise SystemExit(f'Нет активного пользователя {user!r}')
                else:
                    if desktop and (found.totp_secret or desktop_session.signed_out()):
                        raise SystemExit(NO_AUTO_LOGIN)
                    else:
                        return create_access_token(found.id, timedelta(minutes=minutes), found.hashed_password)
async def reset_2fa(username: str):
    # irreducible cflow, using cdg fallback
    # ***<module>.reset_2fa: Failure: Compilation Error
    async with async_session_factory() as session:
        user = (await session.execute(select(User).where(User.username == username))).scalars().first()
        if user is None:
            raise SystemExit(f'Нет пользователя {username!r}')
        else:
            user.totp_secret = None
            user.totp_backup_codes = None
            await session.commit()
                print(f'2FA for \'{username}\' is off: the login asks only for the password now.')
async def reset_login() -> None:
    # irreducible cflow, using cdg fallback
    # ***<module>.reset_login: Failure: Compilation Error
    from app.services import onboarding
    async with async_session_factory() as session:
        users = (await session.execute(select(User).order_by(User.is_superuser.desc(), User.id))).scalars().all()
        if not users:
            raise SystemExit('В панели ещё нет пользователей')
        else:
            for u in users:
                u.totp_secret = None
                u.totp_backup_codes = None
            first = users[0]
            first.hashed_password = get_password_hash(secrets.token_urlsafe(18))
            first.is_active = True
            await session.commit()
                onboarding.mark('password_reset')
                desktop_session.signed_in()
                print(f'Login of \'{first.username}\' is reset: 2FA is off, the old password no longer works.')
def main():
    parser = argparse.ArgumentParser(description='Sellerist account manager')
    subparsers = parser.add_subparsers(dest='command', required=True)
    subparsers.add_parser('list', help='List all accounts')
    set_parser = subparsers.add_parser('set', help='Create or reset password for user')
    set_parser.add_argument('--username', required=True, help='Username')
    set_parser.add_argument('--password', required=True, help='New password')
    set_parser.add_argument('--email', default=None, help='Email (optional)')
    token_parser = subparsers.add_parser('token', help='Print a login token for scripts (default: first admin)')
    token_parser.add_argument('--user', default='', help='Username or id')
    token_parser.add_argument('--minutes', type=int, default=20)
    token_parser.add_argument('--desktop', action='store_true', help='exit 3 instead of a token when 2FA is on')
    subparsers.add_parser('reset-login', help='2FA off, new random password for the first admin (Windows edition)')
    reset_parser = subparsers.add_parser('reset-2fa', help='Turn 2FA off for a user (lost phone)')
    reset_parser.add_argument('--username', required=True)
    args = parser.parse_args()
    if args.command == 'list':
        asyncio.run(list_users())
    else:
        if args.command == 'set':
            asyncio.run(set_user(args.username, args.password, args.email))
        else:
            if args.command == 'token':
                print(asyncio.run(mint_token(args.user, args.minutes, args.desktop)))
            else:
                if args.command == 'reset-login':
                    asyncio.run(reset_login())
                else:
                    if args.command == 'reset-2fa':
                        asyncio.run(reset_2fa(args.username))
if __name__ == '__main__':
    main()