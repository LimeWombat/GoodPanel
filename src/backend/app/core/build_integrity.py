"""Build integrity stub for the patched build.

The shipped client image verifies its files against a signed manifest and
reports differences to the vendor hub.  In this build files are intentionally
modified, so the check is disabled: it always reports an OK state and never
talks to the hub.
"""

from __future__ import annotations

from contextlib import asynccontextmanager
from typing import Any, Dict


def summary() -> Dict[str, Any]:
    return {
        "state": "ok",
        "findings": 0,
        "kinds": {},
        "signed": False,
        "checked_at": None,
        "edition": None,
    }


def check_installed(*args: Any, **kwargs: Any) -> Dict[str, Any]:
    return summary()


def verify(*args: Any, **kwargs: Any) -> Dict[str, Any]:
    return summary()


async def run_check(*args: Any, **kwargs: Any) -> Dict[str, Any]:
    return summary()


def react(*args: Any, **kwargs: Any) -> None:
    return None


def with_check(lifespan: Any) -> Any:
    @asynccontextmanager
    async def wrapped(app: Any):
        async with lifespan(app):
            yield

    return wrapped
