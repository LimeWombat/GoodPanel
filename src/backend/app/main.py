"""Patched entry point: the panel runs as an owner build — no licence, no vendor hub."""

import importlib
import sys

from app.core.config import settings

# No subscription anywhere: the middleware and the UI see "not required".
settings.LICENCE_REQUIRED = False
settings.SUPPLIERS_AVAILABLE = False
settings.HUB_URL = ""
settings.MARKET_STATS_URL = ""
settings.SUPPORT_URL = ""
settings.LICENCE_KEY = ""
settings.MARKET_STATS_KEY = ""
settings.SUPPORT_URL = ""

sys.modules[__name__] = importlib.import_module("app._main")
