# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/plugins/builtin.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from __future__ import annotations
from app.plugins.discord_boosts import DiscordBoostsPlugin
from app.plugins.guard_codes import GuardCodesPlugin
from app.plugins.imap_codes import ImapCodesPlugin
from app.plugins.kosell_rent import KosellRentPlugin
from app.plugins.robux_rbxcrate import RobuxRbxcratePlugin
from app.plugins.seller import SellerPlugin
from app.plugins.smm import SmmPlugin
from app.plugins.steam_rent import SteamRentPlugin
from app.plugins.webhook_supplier import WebhookSupplierPlugin
__all__ = ['DiscordBoostsPlugin', 'GuardCodesPlugin', 'ImapCodesPlugin', 'KosellRentPlugin', 'RobuxRbxcratePlugin', 'SmmPlugin', 'SteamRentPlugin', 'WebhookSupplierPlugin', 'BUILTIN']
BUILTIN: tuple[SellerPlugin, ...] = (SmmPlugin(), SteamRentPlugin(), KosellRentPlugin(), GuardCodesPlugin(), ImapCodesPlugin(), WebhookSupplierPlugin(), RobuxRbxcratePlugin(), DiscordBoostsPlugin())