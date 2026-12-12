# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/api/v1/webhooks_mount.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from __future__ import annotations
from fastapi import APIRouter
from app.api.v1 import panel_probe, webhooks
router = APIRouter()
router.include_router(webhooks.router)
router.include_router(panel_probe.router)