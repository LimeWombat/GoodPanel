"""Local licence shim — the patched build has no subscription at all.

The panel still imports this module from a few internal places, so it exists,
but it reports an owner build: no licence required, nothing locked, every
module open, and no calls to any vendor or payment server.
"""

from __future__ import annotations

import logging
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import httpx

from app.core.config import settings

logger = logging.getLogger(__name__)

TIMEOUT = httpx.Timeout(20.0)
SHOP_GRACE_DAYS = 3
CHECK_EVERY_S = 3600
LINKS_TTL_S = 3600
RETRY_AFTER_S = 600
LOCK_STATES = ("none",)
MODULE_TITLES: Dict[str, str] = {}
RELEASE_VERSION = __import__("re").compile(r"^\d{4}\.\d{2}\.\d{2}-[0-9a-f]{7,12}$")

_KEY_AT = 0.0
_LOCK_VALUE: Tuple[bool, bool] = (False, True)


class LicenceError(Exception):
    """Kept for API compatibility."""


def _now() -> float:
    return time.time()


def _time(value: Any) -> Optional[float]:
    return None


def install_id() -> str:
    return str(getattr(settings, "INSTALL_ID", "") or "")


def _status_dict() -> Dict[str, Any]:
    return {
        "required": False,
        "edition": str(getattr(settings, "EDITION", "docker")),
        "state": "off",
        "has_key": False,
        "expires_at": None,
        "days_left": None,
        "valid_until": None,
        "modules": [],
        "plugin_prices": {},
        "key_hint": "",
        "last_error": None,
        "last_error_at": None,
        "hub_unreachable": False,
        "frozen_until": None,
        "support_unread": 0,
        "share_sales": False,
        "balance": {"kop": 0, "topup_url": "", "autorenew": False},
        "announcements": [],
    }


def status() -> Dict[str, Any]:
    return _status_dict()


def allows(module: str) -> bool:
    return True


def module_flags() -> Dict[str, bool]:
    return {}


async def apply_modules(before: Dict[str, bool]) -> Dict[str, Any]:
    return status()


async def apply_shop() -> Dict[str, Any]:
    return status()


def shop_allowed() -> bool:
    return True


def shop_until() -> Optional[str]:
    return None


def locked_now() -> Tuple[bool, bool]:
    return (False, True)


def lock() -> Dict[str, Any]:
    return {
        "locked": False,
        "state": "off",
        "has_key": False,
        "expires_at": None,
        "days_left": None,
        "frozen_until": None,
        "pay_url": "",
        "support_url": "",
        "key_hint": "",
        "last_error": None,
        "hub_unreachable": False,
    }


def links() -> Dict[str, str]:
    return {"pay_url": "", "support_url": ""}


async def refresh_links() -> Dict[str, str]:
    return links()


def announcements() -> List[Dict[str, Any]]:
    return []


def offered_update() -> Optional[Dict[str, Any]]:
    return None


def plugin_prices() -> Dict[str, int]:
    return {}


def set_share_sales(sales: bool) -> Dict[str, Any]:
    return status()


def support_unread() -> int:
    return 0


def set_support_unread(count: int) -> None:
    return None


def hub_headers() -> Dict[str, str]:
    return {}


def relay_url() -> str:
    return ""


def answer_relay_id() -> str:
    return ""


def apply_public_url() -> None:
    return None


def forget() -> Dict[str, Any]:
    return status()


async def check_in(key: str) -> Dict[str, Any]:
    return status()


def _hub_detail(res: Any) -> str:
    return ""


def _public_key() -> str:
    return ""


def _clean_update(item: Any) -> Optional[Dict[str, Any]]:
    return None


def _read_state() -> Dict[str, Any]:
    return {}


def _write_state(state: Dict[str, Any]) -> None:
    return None


def _state_file() -> Path:
    return Path("/tmp/licence.json")


class LicenceWorker:
    _task: Optional[Any] = None

    @classmethod
    async def start(cls) -> None:
        return None

    @classmethod
    async def stop(cls) -> None:
        cls._task = None
        return None
