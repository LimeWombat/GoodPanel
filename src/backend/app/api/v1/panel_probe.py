# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/api/v1/panel_probe.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from __future__ import annotations
from typing import Dict
from fastapi import APIRouter, HTTPException
from app.services import public_url_check
router = APIRouter(prefix='/webhooks', tags=['Webhooks'])
@router.get('/panel-probe/{nonce}')
async def panel_probe(nonce: str) -> Dict[str, str]:
    if not public_url_check.consume_probe(nonce):
        raise HTTPException(status_code=404, detail='Not Found')
    else:
        return {'probe': nonce}