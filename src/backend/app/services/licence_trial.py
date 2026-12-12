# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/licence_trial.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from typing import Any, Dict
import httpx
from app.core.config import settings
from app.core.i18n import tr
from app.core.shared_transport import get_shared_client
from app.services import licence
TIMEOUT = httpx.Timeout(20.0)
async def start() -> Dict[str, Any]:
    if licence.status()['has_key']:
        raise licence.LicenceError(tr('В этой панели уже есть ключ подписки — пробный срок не нужен'))
    else:
        edition = str(settings.EDITION or '')
        body = {'install_id': licence.install_id(), 'edition': edition if edition in ['windows', 'docker'] else '', 'version': str(settings.PANEL_VERSION or '')[:40]}
        try:
            res = await get_shared_client().post(f"{settings.HUB_URL.rstrip('/')}/v1/app-trial", json=body, headers=licence.hub_headers(), timeout=TIMEOUT)
        except httpx.HTTPError as e:
            raise licence.LicenceError(tr('Сервер Sellerist недоступен ({type_name})', type_name=type(e).__name__)) from e
        if res.status_code != 200:
            raise licence.LicenceError(licence._hub_detail(res) or tr('Сервер Sellerist ответил {status_code}', status_code=res.status_code))
        else:
            key = str(res.json().get('key') or '').strip()
            if not key:
                raise licence.LicenceError(tr('Сервер Sellerist прислал непонятный ответ'))
            else:
                return await licence.check_in(key)