# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/api/v1/backups.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import asyncio
from typing import Any, Dict, Optional
from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel
from app.core.i18n import tr
from app.services import offsite_backup
from app.services import panel_backup as pb
router = APIRouter(prefix='/backups', tags=['Backups'])
class BackupSettingsRequest(BaseModel):
    values: Dict[str, Any]
@router.get('')
async def get_backups():
    return await asyncio.to_thread(pb.PanelBackup.status)
@router.post('/settings')
async def save_backup_settings(req: BackupSettingsRequest):
    # irreducible cflow, using cdg fallback
    try:
        await asyncio.to_thread(pb.save_config, req.values)
    except pb.BackupError as e:
        raise HTTPException(status_code=400, detail=str(e)) from None
    return await asyncio.to_thread(pb.PanelBackup.status)
@router.post('/run')
async def run_backup():
    started = pb.PanelBackup.trigger('manual')
    return {'started': started, 'message': tr('Бэкап делается') if started else tr('Бэкап уже делается')}
class OffsiteRequest(BaseModel):
    endpoint: str = ''
    region: str = ''
    bucket: str = ''
    prefix: str = ''
    key_id: str = ''
    secret: str = ''
    keep: int = 14
    internal: Optional[bool] = None
    password: Optional[str] = None
class PasswordRequest(BaseModel):
    password: str
@router.post('/offsite')
async def save_offsite(req: OffsiteRequest):
    # irreducible cflow, using cdg fallback
    try:
        await asyncio.to_thread(offsite_backup.save, req.model_dump(exclude={'password'}), req.password or None)
    except offsite_backup.OffsiteError as e:
        raise HTTPException(status_code=400, detail=str(e)) from None
    return await asyncio.to_thread(pb.PanelBackup.status)
@router.delete('/offsite')
async def disable_offsite():
    await asyncio.to_thread(offsite_backup.disable)
    return await asyncio.to_thread(pb.PanelBackup.status)
@router.get('/offsite/items')
async def offsite_items():
    # irreducible cflow, using cdg fallback
    try:
        return {'items': await asyncio.to_thread(offsite_backup.list_remote)}
    except offsite_backup.OffsiteError as e:
        raise HTTPException(status_code=400, detail=str(e)) from None
@router.post('/offsite/check-password')
async def offsite_check_password(req: PasswordRequest):
    # irreducible cflow, using cdg fallback
    # ***<module>.offsite_check_password: Failure: Different control flow
    try:
        await asyncio.to_thread(offsite_backup.check_password, req.password)
        return {'ok': True}
    except offsite_backup.OffsiteError as e:
        raise HTTPException(status_code=400, detail=str(e)) from None
@router.get('/{name}/download')
async def download_backup(name: str):
    # irreducible cflow, using cdg fallback
    try:
        path = await asyncio.to_thread(pb.backup_file, name)
    except pb.BackupError as e:
        raise HTTPException(status_code=404, detail=str(e)) from None
    media = 'application/gzip' if name.endswith('.gz') else 'application/octet-stream'
    return FileResponse(path, media_type=media, filename=name)
@router.delete('/{name}')
async def delete_backup(name: str):
    # irreducible cflow, using cdg fallback
    try:
        await asyncio.to_thread(pb.delete_backup, name)
    except pb.BackupError as e:
        raise HTTPException(status_code=404, detail=str(e)) from None
    return await asyncio.to_thread(pb.PanelBackup.status)