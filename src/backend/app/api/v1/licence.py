"""Licence API for the patched build: nothing to sell, nothing to check.

Only the lock probe the frontend performs on boot stays (it always answers
"not locked"), plus the panel-update card.  Every subscription, payment,
renewal, top-up and freeze endpoint is gone and answers 404.
"""

from typing import Any, Dict, List

from fastapi import APIRouter, HTTPException

from app.services import licence, panel_update

router = APIRouter(prefix="/licence", tags=["licence"])


@router.get("/announcements")
async def get_announcements() -> List[Dict[str, Any]]:
    return []


@router.get("")
async def get_licence() -> Dict[str, Any]:
    return {**licence.status(), "lots_problems": [], "offers": []}


@router.get("/lock")
async def get_lock() -> Dict[str, Any]:
    return {**licence.lock(), "lots_problems": []}


@router.get("/update")
async def get_update() -> Dict[str, Any]:
    return panel_update.status()


@router.post("/update")
async def start_update() -> Dict[str, Any]:
    try:
        return panel_update.request()
    except panel_update.UpdateError as e:
        raise HTTPException(status_code=409, detail=str(e)) from None
