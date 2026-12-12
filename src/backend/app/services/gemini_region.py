# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/gemini_region.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from __future__ import annotations
from app.core.config import settings
from app.core.i18n import tr
def region_message() -> str:
    if settings.EDITION == 'source':
        return tr('Google не работает из региона сервера — нужен релей (GEMINI_API_BASE) или сервер в другой стране.')
    else:
        return tr('Google не обслуживает регион сервера — используйте VPN/прокси на сервере или обратитесь в поддержку.')