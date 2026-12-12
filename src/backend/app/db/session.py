# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/db/session.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import sys
from typing import AsyncGenerator
from sqlalchemy import event
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from app.core.config import settings
from app.db import archive_scope, sqlite_unicode
archive_scope.install()
connect_args = {}
if 'sqlite' in settings.DATABASE_URL:
    connect_args['check_same_thread'] = False
    connect_args['timeout'] = 60
engine = create_async_engine(settings.DATABASE_URL, echo=settings.DEBUG, future=True, connect_args=connect_args)
_CACHE_SIZE_KIB = (-16384)
_MMAP_SIZE = 0 if sys.platform == 'win32' else 268435456
def _synchronous_mode(platform: str) -> str:
    return 'FULL' if platform == 'win32' else 'NORMAL'
if 'sqlite' in settings.DATABASE_URL:
    @event.listens_for(engine.sync_engine, 'connect')
    def set_sqlite_pragma(dbapi_connection, connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute('PRAGMA journal_mode=WAL')
        cursor.execute('PRAGMA busy_timeout=60000')
        cursor.execute(f'PRAGMA synchronous={_synchronous_mode(sys.platform)}')
        cursor.execute(f'PRAGMA cache_size={_CACHE_SIZE_KIB}')
        cursor.execute(f'PRAGMA mmap_size={_MMAP_SIZE}')
        cursor.close()
        sqlite_unicode.install(dbapi_connection)
async_session_maker = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False, autocommit=False, autoflush=False)
async_session_factory = async_session_maker
async def get_db() -> AsyncGenerator[AsyncSession, None]:
    # irreducible cflow, using cdg fallback
    if False: yield
    async with async_session_maker() as session:
        try:
            yield session
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()