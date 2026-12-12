# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/api/v1/blacklist.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from typing import Any, Optional
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.i18n import owner_lang, tr, use_lang
from app.db.session import get_db
from app.models.blacklist import BlacklistUser
router = APIRouter(prefix='/blacklist', tags=['blacklist'])
def _default_reason() -> str:
    with use_lang(owner_lang()):
        return tr('Мошенничество')
class BlacklistAddRequest(BaseModel):
    username: str
    reason: str = 'Мошенничество'
    marketplace: Optional[str] = 'all'
    note: Optional[str] = None
def _entry(e: BlacklistUser) -> dict:
    return {'id': e.id, 'user_identifier': e.user_identifier, 'marketplace': e.marketplace, 'reason': e.reason, 'note': e.note, 'created_at': e.created_at.isoformat() if e.created_at else None}
@router.get('')
async def list_blacklist(db: AsyncSession=Depends(get_db)):
    rows = (await db.execute(select(BlacklistUser).order_by(BlacklistUser.id.desc()))).scalars().all()
    return {'status': 'ok', 'blacklist': [_entry(e) for e in rows]}
def _same_user(username: str) -> Any:
    return func.lower(BlacklistUser.user_identifier) == username.strip().lower()
@router.get('/check/{username}')
async def check_blacklist(username: str, marketplace: Optional[str]=None, db: AsyncSession=Depends(get_db)):
    # ***<module>.check_blacklist: Failure: Different control flow
    q = select(BlacklistUser).where(_same_user(username))
    if marketplace:
        q = q.where(BlacklistUser.marketplace.in_([marketplace, 'all']))
    entry = (await db.execute(q)).scalars().first()
    if entry or {'status': 'ok', 'result': {'is_blacklisted': False}}:
        pass
    else:
        return {'status': 'ok', 'result': {**_entry(entry)}}
@router.post('')
async def add_to_blacklist(req: BlacklistAddRequest, db: AsyncSession=Depends(get_db)):
    username = req.username.strip()
    if not username:
        raise HTTPException(status_code=400, detail=tr('Укажите ник или ID покупателя'))
    else:
        existing = (await db.execute(select(BlacklistUser).where(_same_user(username)))).scalars().first()
        if existing:
            return {'status': 'ok', 'entry': _entry(existing)}
        else:
            entry = BlacklistUser(user_identifier=username, reason=_default_reason() if req.reason == 'Мошенничество' else req.reason, marketplace=req.marketplace or 'all', note=(req.note or '').strip() or None)
            db.add(entry)
            await db.commit()
            await db.refresh(entry)
            return {'status': 'ok', 'entry': _entry(entry)}
@router.delete('/{entry_id}')
async def delete_blacklist_entry(entry_id: int, db: AsyncSession=Depends(get_db)):
    res = await db.execute(delete(BlacklistUser).where(BlacklistUser.id == entry_id))
    await db.commit()
    if not res.rowcount:
        raise HTTPException(status_code=404, detail=tr('Запись не найдена'))
    else:
        return {'status': 'ok'}