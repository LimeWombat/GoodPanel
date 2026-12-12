# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/plugins/__init__.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from app.core.config import settings
from app.plugins.base import BasePlugin, PluginRegistry
if settings.SUPPLIERS_AVAILABLE:
    from app.plugins.steam_topup_plugin import SteamTopupPlugin
    PluginRegistry.register(SteamTopupPlugin())
__all__ = ['BasePlugin', 'PluginRegistry']