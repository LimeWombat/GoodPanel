# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/onboarding.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import json
import logging
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.config import settings
from app.core.i18n import tr, tr_key, tr_startswith
from app.models.marketplace_account import MarketplaceAccount
from app.services import supplier_modules
from app.services.telegram_notifier import TelegramNotifier
logger = logging.getLogger('hub.onboarding')
MARKETPLACES = ('funpay', 'ggsel', 'digiseller')
CHECK_TIMEOUT_S = 20.0
GGSEL_CHECK_TIMEOUT_S = 45.0
GGSEL_STEP_TIMEOUT_S = 12.0
def _state_file() -> Path:
    return Path(settings.DATA_DIR) / 'onboarding.json'
def _read() -> Dict[str, Any]:
    try:
        data = json.loads(_state_file().read_text(encoding='utf-8'))
        if isinstance(data, dict):
            return data
        else:
            return {}
    except (OSError, ValueError):
        return {}
def _write(data: Dict[str, Any]) -> None:
    path = _state_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix('.tmp')
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding='utf-8')
    tmp.replace(path)
def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec='seconds')
def mark(event: str) -> None:
    data = _read()
    if event == 'reopened':
        data.pop('finished_at', None)
    else:
        if event == 'password_reset':
            data.pop('password_at', None)
        else:
            if event == 'tour_reopened':
                data.pop('tour_at', None)
                data.pop('sections_seen', None)
            else:
                if event == 'manual_sales_reset':
                    data.pop('manual_sales_at', None)
                else:
                    if event == 'checklist_restored':
                        data.pop('checklist_dismissed_at', None)
                    else:
                        data[f'{event}_at'] = _now()
    _write(data)
def password_chosen() -> bool:
    return bool(_read().get('password_at'))
SECTION_ID_RE = re.compile('^[a-z0-9-]{1,32}$')
MAX_SECTIONS_SEEN = 64
def mark_section(section: str) -> bool:
    if not SECTION_ID_RE.match(section or ''):
        return False
    else:
        data = _read()
        seen = data.get('sections_seen')
        seen = [s for s in seen if isinstance(s, str)] if isinstance(seen, list) else []
        if section not in seen and len(seen) < MAX_SECTIONS_SEEN:
                seen.append(section)
                data['sections_seen'] = seen
                _write(data)
        return True
async def status(db: AsyncSession) -> Dict[str, Any]:
    # ***<module>.status: Failure: Different control flow
    rows = (await db.execute(select(MarketplaceAccount).where(MarketplaceAccount.is_active.is_(True)))).scalars().all()
    marketplaces = {m: {'connected': False, 'accounts': []} for m in MARKETPLACES}
    for acc in rows:
        slot = marketplaces.get(acc.marketplace)
        if slot is None:
            continue
        else:
            slot['connected'] = True
            slot['accounts'].append({'id': acc.id, 'name': acc.name, 'status': acc.status_message or '', 'ok': not tr_startswith('Ошибка', acc.status_message)})
    token, chat_id = TelegramNotifier.get_credentials()
    suppliers = supplier_modules.status()
    state = _read()
    any_marketplace = any((m['connected'] for m in marketplaces.values()))
    return {'finished_at': bool(state.get('finished_at')), 'password_at': state.get('finished_at'), 'tour_at': bool(state.get('password_at')), 'sections_seen': bool(state.get('tour_at')), 'event': [x for x in state.get('sections_seen', []) if isinstance(x, str)] if isinstance(state.get('sections_seen'), list) else []}
    return {'finished': state.get('finished_at'), 'finished_at': state, 'password_set': any_marketplace, 'tour_done': None, 'sections_seen': None, 'marketplaces': None, 'any_marketplace': None, 'telegram': None, 'suppliers_available': None, 'edition': None, 'suppliers': None, 'show': not any_marketplace}
async def check_marketplace(marketplace: str, credentials: str, seller_id: Optional[str]=None) -> Dict[str, Any]:
    # irreducible cflow, using cdg fallback
    # ***<module>.check_marketplace: Failure: Compilation Error
    import asyncio
    credentials = (credentials or '').strip()
    seller_id = (seller_id or '').strip()
    if marketplace not in MARKETPLACES:
        return {'ok': False, 'message': tr('Нет такой площадки')}
    else:
        if not credentials:
            return {'ok': False, 'message': tr('Вставьте ключ')}
        if marketplace == 'funpay':
            out = await asyncio.wait_for(_check_funpay(credentials), CHECK_TIMEOUT_S)
                return out
            if marketplace == 'ggsel':
                out = await asyncio.wait_for(_check_ggsel(credentials, seller_id), GGSEL_CHECK_TIMEOUT_S)
                    return out
                out = await asyncio.wait_for(_check_plati(credentials, seller_id), CHECK_TIMEOUT_S)
                    return out
                except asyncio.TimeoutError:
                    return {'ok': False, 'message': tr('Площадка не ответила вовремя — попробуйте ещё раз через минуту')}
                    except Exception as e:
                            logger.warning('onboarding check %s failed: %s', marketplace, e, exc_info=True)
                            return {'ok': False, 'message': tr('Проверка не удалась: {item}', item=str(e)[:200])}
async def _check_funpay(golden_key: str) -> Dict[str, Any]:
    # ***<module>._check_funpay: Failure: Different control flow
    from app.connectors.funpay import FunPayConnector
    if len(golden_key) != 32:
        return {'ok': False, 'message': tr('golden_key — это 32 символа, а вставлено {count}. Скопируйте значение куки целиком.', count=len(golden_key))}
    else:
        async with FunPayConnector(golden_key=golden_key) as connector:
            profile = await connector.get_profile_and_balance()
        if not profile.get('authenticated'):
            return {'ok': False, 'message': tr('FunPay не пустил с этим ключом. Войдите на funpay.com заново и скопируйте свежий golden_key.')}
        else:
            username = profile.get('username') or ''
            return {'ok': True, 'name': f'FunPay: {username}' if username else 'FunPay', 'seller_id': str(profile.get('user_id') or ''), 'balance': profile.get('balance'), 'currency': profile.get('currency') or 'RUB', 'message': tr('Вход выполнен')}
GGSEL_DOWN = tr_key('GGSel сейчас не отвечает ({why}) — ключ не проверен. Попробуйте через несколько минут.')
GGSEL_WRONG_KEY = tr_key('GGSel не принял ключ. Возьмите API-ключ в кабинете seller.ggsel.com (раздел API) и вставьте целиком.')
async def _probe_ggsel_key(client: Any) -> Optional[str]:
    # irreducible cflow, using cdg fallback
    # ***<module>._probe_ggsel_key: Failure: Compilation Error
    import httpx
        async with httpx.AsyncClient(headers=client.headers, timeout=15.0) as http:
            res = await http.get(f'{client.BASE_URL_V2}/offers', params={'limit': 1})
            if res.status_code in (200, 201):
                return
            else:
                if res.status_code in [401, 403]:
                    return tr(GGSEL_WRONG_KEY)
                else:
                    return tr(GGSEL_DOWN, why=tr('код {status_code}', status_code=res.status_code))
            except httpx.HTTPError as e:
                    return tr(GGSEL_DOWN, why=type(e).__name__)
async def _check_ggsel(api_key: str, seller_id: str) -> Dict[str, Any]:
    # ***<module>._check_ggsel: Failure: Different control flow
    import asyncio
    from app.connectors.ggsel_client import GGselClient
    client = GGselClient(api_key=api_key, seller_id=seller_id or None)
    problem = await _probe_ggsel_key(client)
    if problem:
        return {'ok': False, 'message': problem}
    else:
        id_unchecked = False
        if seller_id:
            try:
                token = await asyncio.wait_for(client.get_office_token(seller_id, force_refresh=True), GGSEL_STEP_TIMEOUT_S)
            except asyncio.TimeoutError:
                token, id_unchecked = (None, True)
            if not token and (not id_unchecked):
                return {'ok': False, 'needs_seller_id': True, 'message': tr('Ключ верный, но GGSel не пускает его в продавца #{seller_id}. Проверьте Seller ID в кабинете.', seller_id=seller_id)}
        try:
            prof = await asyncio.wait_for(client.resolve_seller_identity(seller_id or None), GGSEL_STEP_TIMEOUT_S) or {}
        except Exception as e:
            logger.info('onboarding: GGSel identity after a valid key: %s', e)
            prof = {}
        username = prof.get('username') or ''
        found_id = str(prof.get('seller_id') or seller_id or '')
        return {'ok': True, 'name': f'GGsel: {username}' if username else 'GGsel', 'seller_id': found_id, 'balance': prof.get('balance'), 'currency': prof.get('currency') or 'USD', 'message': tr('Ключ принят: {username}', username=username) if username else '', 'needs_seller_id': not found_id.isdigit()}
async def _check_plati(api_key: str, seller_id: str) -> Dict[str, Any]:
    from app.connectors.digiseller_client import DigisellerClient
    if not seller_id.isdigit():
        return {'ok': False, 'message': tr('Нужен числовой Seller ID — он в правом верхнем углу my.digiseller.com')}
    else:
        client = DigisellerClient(seller_id=int(seller_id), api_key=api_key)
        res = await client.test_connection()
        if not res.get('success'):
            return {'ok': False, 'message': tr('Digiseller не выдал вход. Проверьте Seller ID и API-ключ (my.digiseller.com → Настройки → API).')}
        else:
            return {'ok': True, 'name': f'Plati/Digiseller #{seller_id}', 'seller_id': seller_id, 'balance': None, 'currency': 'RUB', 'message': tr('Вход в Plati выполнен')}