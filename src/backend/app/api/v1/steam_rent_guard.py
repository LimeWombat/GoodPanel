# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/api/v1/steam_rent_guard.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from fastapi import HTTPException
from app.core.i18n import tr
def plugin_works() -> None:
    from app.plugins import catalog
    plugin = catalog.get('steam_rent')
    if plugin is None or not plugin.manifest.is_open():
        raise HTTPException(status_code=409, detail=tr('Плагин ещё в разработке'))
    else:
        if not catalog.licensed(plugin):
            raise HTTPException(status_code=409, detail=tr('Сначала купите плагин — кнопка «Купить» на его карточке'))