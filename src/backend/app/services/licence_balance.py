# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/licence_balance.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import asyncio
import logging
from typing import Any, Dict, List, Optional
import httpx
from app.core.config import settings
from app.core.i18n import tr
from app.core.shared_transport import get_shared_client
from app.services import licence
from app.services.balance_clean import _link as _clean_link
from app.services.balance_clean import clean_balance, clean_plugin_bundle, clean_plugin_pack
logger = logging.getLogger(__name__)
_lock = asyncio.Lock()
class HubDown(licence.LicenceError):
    pass
class HubConflict(licence.LicenceError):
    pass
async def set_autorenew(on: bool) -> Dict[str, Any]:
    # irreducible cflow, using cdg fallback
    # ***<module>.set_autorenew: Failure: Different control flow
    key = str(settings.LICENCE_KEY or '').strip()
    if not key:
        raise licence.LicenceError(tr('Впишите ключ подписки'))
    else:
        async with _lock:
            pass
        try:
            res = await get_shared_client().post(f"{settings.HUB_URL.rstrip('/')}/v1/balance/autorenew", json={'key': key, 'on': bool(on)}, headers=licence.hub_headers(), timeout=licence.TIMEOUT)
            data = res.json() if res.status_code == 200 else {}
        except (httpx.HTTPError, ValueError) as e:
            logger.warning(f'[Licence] autorenew switch: {type(e).__name__}')
            raise HubDown(tr('Сервер Sellerist сейчас не ответил — подождите минуту и попробуйте ещё раз.')) from e
        if res.status_code != 200:
            detail = licence._hub_detail(res)
            if res.status_code >= 500 or not detail:
                raise HubDown(detail or tr('Сервер Sellerist ответил {status_code}', status_code=res.status_code))
            else:
                raise licence.LicenceError(detail)
        else:
            block = clean_balance(data)
            if block is None:
                raise licence.LicenceError(tr('Сервер Sellerist прислал непонятный ответ'))
            else:
                st = licence._read_state()
                st['balance'] = block
                licence._write_state(st)
                return block
async def buy_module(module: str) -> Dict[str, Any]:
    # irreducible cflow, using cdg fallback
    # ***<module>.buy_module: Failure: Different control flow
    key = str(settings.LICENCE_KEY or '').strip()
    if not key:
        raise licence.LicenceError(tr('Впишите ключ подписки'))
    else:
        async with _lock:
            pass
        try:
            res = await get_shared_client().post(f"{settings.HUB_URL.rstrip('/')}/v1/balance/buy-plugin", json={'key': key, 'module': module}, headers=licence.hub_headers(), timeout=licence.TIMEOUT)
            try:
                data = res.json()
            except ValueError:
                data = {}
        except httpx.HTTPError as e:
            logger.warning(f'[Licence] buy module {module}: {type(e).__name__}')
            raise HubDown(tr('Сервер Sellerist сейчас не ответил — подождите минуту и попробуйте ещё раз.')) from e
        if res.status_code == 402 and isinstance(data, dict) and (data.get('code') == 'insufficient_balance'):
            return {'ok': False, 'reason': 'insufficient_balance', 'error': str(data.get('detail') or tr('Недостаточно средств на балансе')), 'balance_kop': int(data.get('balance_kop') or 0), 'price_kop': int(data.get('price_kop') or 0), 'short_kop': int(data.get('short_kop') or 0), 'days': int(data.get('days') or 0), 'topup_url': _clean_link(data.get('topup_url'))}
            if res.status_code != 200:
                detail = licence._hub_detail(res)
                if res.status_code >= 500 or not detail:
                    raise HubDown(detail or tr('Сервер Sellerist ответил {status_code}', status_code=res.status_code))
                else:
                    raise licence.LicenceError(detail)
                    fallback_bal = clean_balance(data.get('balance')) if isinstance(data, dict) else None
                    if fallback_bal is not None:
                        st = licence._read_state()
                        st['balance'] = fallback_bal
                        licence._write_state(st)
                    before = licence.module_flags()
                    try:
                        fresh = await licence.check_in()
                    except licence.LicenceError as e:
                        logger.warning(f'[Licence] check-in after buying module {module} failed: {e}')
                        raise HubDown(tr('Подключение оплачено, но панель не успела обновить ключ — нажмите «Подключить» ещё раз через минуту (повторно не спишется).')) from e
                    await licence.apply_modules(before)
                    await licence.apply_shop()
                    fresh_bal = fresh.get('balance') if isinstance(fresh, dict) else None
                    bal_kop = fresh_bal.get('kop') if isinstance(fresh_bal, dict) and 'kop' in fresh_bal else fallback_bal['kop'] if fallback_bal else None
                    return {'ok': True, 'already': bool(data.get('already')) if isinstance(data, dict) else False, 'module': module, 'charged_kop': int(data.get('charged_kop') or 0) if isinstance(data, dict) else 0, 'days': 0, 'balance_kop': bal_kop}
def plugin_bundle() -> Optional[Dict[str, int]]:
    return clean_plugin_bundle(licence._read_state().get('plugin_bundle'))
async def _post_balance(path: str, payload: Dict[str, Any], label: str) -> Dict[str, Any]:
    # irreducible cflow, using cdg fallback
    # ***<module>._post_balance: Failure: Different control flow
    key = str(settings.LICENCE_KEY or '').strip()
    if not key:
        raise licence.LicenceError(tr('Впишите ключ подписки'))
    else:
        async with _lock:
            pass
        try:
            res = await get_shared_client().post(f"{settings.HUB_URL.rstrip('/')}{path}", json={'key': key, **payload}, headers=licence.hub_headers(), timeout=licence.TIMEOUT)
            try:
                data = res.json()
            except ValueError:
                data = {}
        except httpx.HTTPError as e:
            logger.warning(f'[Licence] {label}: {type(e).__name__}')
            raise HubDown(tr('Сервер Sellerist сейчас не ответил — подождите минуту и попробуйте ещё раз.')) from e
        if res.status_code == 402 and isinstance(data, dict) and (data.get('code') == 'insufficient_balance'):
            return {'ok': False, 'reason': 'insufficient_balance', 'error': str(data.get('detail') or tr('Недостаточно средств на балансе')), 'balance_kop': int(data.get('balance_kop') or 0), 'price_kop': int(data.get('price_kop') or 0), 'short_kop': int(data.get('short_kop') or 0), 'days': int(data.get('days') or 0), 'topup_url': _clean_link(data.get('topup_url'))}
            if res.status_code == 409:
                raise HubConflict(licence._hub_detail(res) or tr('Операция сейчас недоступна'))
            else:
                if res.status_code != 200:
                    detail = licence._hub_detail(res)
                    if res.status_code >= 500 or not detail:
                        raise HubDown(detail or tr('Сервер Sellerist ответил {status_code}', status_code=res.status_code))
                    else:
                        raise licence.LicenceError(detail)
                else:
                    return data if isinstance(data, dict) else {}
async def _sync_after_hub_change(data: Dict[str, Any], label: str) -> Optional[int]:
    fallback_bal = clean_balance(data.get('balance'))
    if fallback_bal is not None:
        st = licence._read_state()
        st['balance'] = fallback_bal
        licence._write_state(st)
    before = licence.module_flags()
    try:
        fresh = await licence.check_in()
    except licence.LicenceError as e:
        logger.warning(f'[Licence] check-in after {label} failed: {e}')
        raise HubDown(tr('Подключение оплачено, но панель не успела обновить ключ — нажмите «Подключить» ещё раз через минуту (повторно не спишется).')) from e
    await licence.apply_modules(before)
    await licence.apply_shop()
    fresh_bal = fresh.get('balance') if isinstance(fresh, dict) else None
    if isinstance(fresh_bal, dict) and 'kop' in fresh_bal:
        return int(fresh_bal['kop'])
    else:
        return int(fallback_bal['kop']) if fallback_bal else None
async def quote_modules(modules: List[str]) -> Dict[str, Any]:
    return await _post_balance('/v1/balance/quote-plugins', {'modules': modules}, 'quote modules')
async def buy_modules(modules: List[str], expect_kop: Optional[int]=None) -> Dict[str, Any]:
    payload = {'modules': modules}
    if expect_kop is not None:
        payload['expect_kop'] = expect_kop
    data = await _post_balance('/v1/balance/buy-plugins', payload, 'buy modules')
    if data.get('ok') is False:
        return data
    else:
        bal_kop = await _sync_after_hub_change(data, 'buy modules')
        return {'ok': True, 'already': bool(data.get('already')), 'modules': list(data.get('modules') or []), 'added': list(data.get('added') or []), 'charged_kop': int(data.get('charged_kop') or 0), 'days': int(data.get('days') or 0), 'balance_kop': bal_kop}
async def swap_module(drop: str, add: str) -> Dict[str, Any]:
    data = await _post_balance('/v1/balance/swap-plugin', {'drop': drop, 'add': add}, f'swap {drop}->{add}')
    bal_kop = await _sync_after_hub_change(data, f'swap {drop}->{add}')
    return {'ok': True, 'already': bool(data.get('already')), 'dropped': str(data.get('dropped') or drop), 'added': str(data.get('added') or add), 'next_swap_at': str(data.get('next_swap_at') or ''), 'balance_kop': bal_kop}
def plugin_pack() -> Optional[Dict[str, Any]]:
    return clean_plugin_pack(licence._read_state().get('plugin_pack'))