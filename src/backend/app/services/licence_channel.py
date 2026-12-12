# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/licence_channel.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import asyncio
import logging
from typing import Any, Dict
import httpx
from app.core.config import settings
from app.core.i18n import tr
from app.core.shared_transport import get_shared_client
from app.services import licence
from app.services.licence_bonus import clean_channel
logger = logging.getLogger(__name__)
STATES = ('off', 'need_link', 'unknown', 'not_subscribed', 'granted', 'pending', 'done')
FINAL = ('granted', 'pending', 'done', 'off')
_lock = asyncio.Lock()
def _answer(state: str, text: str='', link: str='') -> Dict[str, Any]:
    return {'state': state, 'text': text[:400], 'link': link if link.startswith('https://t.me/') else ''}
def _unknown(text: str='') -> Dict[str, Any]:
    return _answer('unknown', text or tr('Сервер Sellerist сейчас не ответил — подождите минуту и нажмите «Проверить» ещё раз.'))
def _settle(state: str) -> None:
    st = licence._read_state()
    bonus = st.get('bonus')
    if not isinstance(bonus, dict):
        return
    else:
        now = bonus.get('channel')
        if state == 'pending' and isinstance(now, dict) and (now.get('state') == 'offer'):
            bonus['channel'] = clean_channel({**now, **{'state': 'waiting'}})
        else:
            bonus['channel'] = {'state': 'off'}
        licence._write_state(st)
async def check() -> Dict[str, Any]:
    # irreducible cflow, using cdg fallback
    # ***<module>.check: Failure: Compilation Error
    key = str(settings.LICENCE_KEY or '').strip()
    if not key:
        return _answer('off')
    else:
        async with _lock:
            res = await get_shared_client().post(f"{settings.HUB_URL.rstrip('/')}/v1/channel/check", json={'key': key}, headers=licence.hub_headers(), timeout=licence.TIMEOUT)
            data = res.json() if res.status_code == 200 else {}
                if not isinstance(data, dict) or data.get('state') not in STATES:
                    return _unknown(licence._hub_detail(res) if res.status_code != 200 else '')
                    out = _answer(data['state'], str(data.get('text') or ''), str(data.get('link') or ''))
                    if out['state'] in FINAL:
                        _settle(out['state'])
                        if out['state'] == 'granted':
                            try:
                                await licence.check_in()
                            except licence.LicenceError:
                                pass
                    return out
                except (httpx.HTTPError, ValueError) as e:
                        logger.warning(f'[Licence] channel check: {type(e).__name__}')
                        return _unknown()