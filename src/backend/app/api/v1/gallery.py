# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/api/v1/gallery.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import logging
from typing import Any, Dict, List, Optional
from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from app.core.i18n import tr
from app.services.gallery_service import gallery_service
logger = logging.getLogger('hub.api.gallery')
router = APIRouter(prefix='/gallery', tags=['gallery'])
from app.schemas.gallery import Base64UploadRequest, CoverItemResponse, CoverPoolResponse, DeleteResponse, LogoItemResponse, PoolsUpdateRequest, PresetItemResponse
@router.get('/presets', response_model=List[PresetItemResponse])
async def get_presets() -> List[Dict[str, Any]]:
    return gallery_service.list_presets()
@router.post('/presets/upload', response_model=PresetItemResponse)
async def upload_preset_base64(body: Base64UploadRequest) -> Dict[str, Any]:
    # irreducible cflow, using cdg fallback
    try:
        if not body.base64_data:
            raise HTTPException(status_code=400, detail=tr('Нет картинки: загрузите файл ещё раз.'))
        else:
            return gallery_service.save_preset_base64(body.base64_data, body.title)
    except HTTPException:
        raise
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error(f'Error uploading preset base64: {e}', exc_info=True)
        raise HTTPException(status_code=500, detail=tr('Не удалось сохранить картинку пресета.'))
@router.post('/presets/upload-file', response_model=PresetItemResponse)
async def upload_preset_file(file: UploadFile=File(...), title: Optional[str]=Form(None)) -> Dict[str, Any]:
    # irreducible cflow, using cdg fallback
    try:
        content = await file.read()
        return gallery_service.save_preset_image(content, file.filename or 'preset.png', title)
    except HTTPException:
        raise
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error(f'Error uploading preset file: {e}', exc_info=True)
        raise HTTPException(status_code=500, detail=tr('Не удалось сохранить файл пресета.'))
@router.delete('/presets/{filename}', response_model=DeleteResponse)
async def delete_preset_file(filename: str) -> Dict[str, Any]:
    success = gallery_service.delete_preset(filename)
    if not success:
        raise HTTPException(status_code=404, detail=tr('Пресет не найден или встроенный — встроенные не удаляются.'))
    else:
        return {'status': 'ok', 'deleted': filename}
@router.get('/logos', response_model=List[LogoItemResponse])
async def get_logos() -> List[Dict[str, Any]]:
    return gallery_service.list_logos()
@router.post('/logos/upload', response_model=LogoItemResponse)
async def upload_logo_base64(body: Base64UploadRequest) -> Dict[str, Any]:
    # irreducible cflow, using cdg fallback
    try:
        if not body.base64_data:
            raise HTTPException(status_code=400, detail=tr('Нет картинки: загрузите файл ещё раз.'))
        else:
            return gallery_service.save_logo_base64(body.base64_data, body.title)
    except HTTPException:
        raise
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error(f'Error uploading logo base64: {e}', exc_info=True)
        raise HTTPException(status_code=500, detail=tr('Не удалось сохранить логотип.'))
@router.post('/logos/upload-file', response_model=LogoItemResponse)
async def upload_logo_file(file: UploadFile=File(...), title: Optional[str]=Form(None)) -> Dict[str, Any]:
    # irreducible cflow, using cdg fallback
    try:
        content = await file.read()
        return gallery_service.save_logo_image(content, file.filename or 'logo.png', title)
    except HTTPException:
        raise
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error(f'Error uploading logo file: {e}', exc_info=True)
        raise HTTPException(status_code=500, detail=tr('Не удалось сохранить файл логотипа.'))
@router.delete('/logos/{filename}', response_model=DeleteResponse)
async def delete_logo_file(filename: str) -> Dict[str, Any]:
    success = gallery_service.delete_logo(filename)
    if not success:
        raise HTTPException(status_code=404, detail=tr('Логотип не найден.'))
    else:
        return {'status': 'ok', 'deleted': filename}
@router.post('/covers/upload', response_model=CoverItemResponse)
async def upload_cover(body: Base64UploadRequest) -> Dict[str, Any]:
    # irreducible cflow, using cdg fallback
    try:
        if not body.base64_data:
            raise HTTPException(status_code=400, detail=tr('Нет картинки: загрузите файл ещё раз.'))
        else:
            return gallery_service.save_cover_base64(body.base64_data, body.pool_id, body.title)
    except HTTPException:
        raise
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error(f'Error saving cover: {e}', exc_info=True)
        raise HTTPException(status_code=500, detail=tr('Не удалось сохранить обложку.'))
@router.delete('/covers/{filename}', response_model=DeleteResponse)
async def delete_cover_file(filename: str) -> Dict[str, Any]:
    success = gallery_service.delete_cover(filename)
    if not success:
        raise HTTPException(status_code=404, detail=tr('Обложка не найдена.'))
    else:
        return {'status': 'ok', 'deleted': filename}
@router.get('/pools', response_model=List[CoverPoolResponse])
async def get_pools() -> List[Dict[str, Any]]:
    return gallery_service.get_cover_pools()
@router.put('/pools', response_model=List[CoverPoolResponse])
async def update_pools(body: PoolsUpdateRequest) -> List[Dict[str, Any]]:
    success = gallery_service.save_cover_pools(body.pools)
    if not success:
        raise HTTPException(status_code=500, detail=tr('Не удалось сохранить наборы обложек.'))
    else:
        return gallery_service.get_cover_pools()