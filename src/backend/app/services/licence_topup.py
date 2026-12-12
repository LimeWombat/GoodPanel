# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/licence_topup.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

global _lock
import asyncio
import logging
import re
import time
from typing import Any, Dict, List, Optional, Tuple
import httpx
from app.core.config import settings
from app.core.i18n import tr
from app.core.shared_transport import get_shared_client
from app.services import licence
from app.services.balance_clean import _link as _clean_link
from app.services.balance_clean import hub_detail
logger = logging.getLogger(__name__)
MAX_RUB = 1000000
RECENT_S = 60.0
PROVIDER = re.compile('[a-z0-9_]{1,20}')
TOKEN = re.compile('[A-Za-z0-9_-]{8,64}')
STATUSES = ('pending', 'paid', 'failed', 'expired')
_recent: Dict[Tuple[str, int], Tuple[float, Dict[str, str]]] = {}
_lock = asyncio.Lock()
_checked: Dict[str, Optional[int]] = {}
_CHECKED_MAX = 200
INVOICE_TIMEOUT = httpx.Timeout(20.0, read=50.0)
_checking: Dict[str, asyncio.Lock] = {}
class TopupError(licence.LicenceError):
    def __init__(self, message: str, status: int=400):
        super().__init__(message)
        self.status = status
def reset_recent() -> None:
    global _lock
    _recent.clear()
    _checked.clear()
    _checking.clear()
    _lock = asyncio.Lock()
def _key() -> str:
    key = str(settings.LICENCE_KEY or '').strip()
    if not key:
        raise TopupError(tr('Впишите ключ подписки'), 400)
    else:
        return key
def _hub(path: str) -> str:
    return f"{settings.HUB_URL.rstrip('/')}{path}"
def _down(e: Exception, what: str) -> TopupError:
    logger.warning(f'[Licence] topup {what}: {type(e).__name__}')
    return TopupError(tr('Сервер Sellerist сейчас не ответил — подождите минуту и попробуйте ещё раз.'), 503)
def _refusal(res: httpx.Response) -> TopupError:
    detail = hub_detail(res)
    code = res.status_code
    if code == 429:
        return TopupError(detail or tr('Слишком много счетов за час — оплатите уже открытый или попробуйте позже'), 429)
    else:
        if code in (502, 503) and detail:
            return TopupError(detail, code)
        else:
            if code >= 500 or not detail:
                return TopupError(tr('Сервер Sellerist ответил {status_code}', status_code=code), 503 if code >= 500 else 400)
            else:
                return TopupError(detail, 400)
async def options() -> Dict[str, Any]:
    # irreducible cflow, using cdg fallback
    empty = {'available': False, 'min': 0, 'max': 0, 'quick': [], 'providers': []}
    if not str(settings.LICENCE_KEY or '').strip():
        return empty
    else:
        client = get_shared_client()
        try:
            limits_res, config_res = await asyncio.gather(client.get(_hub('/v1/balance/limits'), headers=licence.hub_headers(), timeout=licence.TIMEOUT), client.get(_hub('/v1/pay/config'), headers=licence.hub_headers(), timeout=licence.TIMEOUT))
            if limits_res.status_code != 200 or config_res.status_code != 200:
                raise _refusal(limits_res if limits_res.status_code != 200 else config_res)
            else:
                limits, config = (limits_res.json(), config_res.json())
        except (httpx.HTTPError, ValueError) as e:
            raise _down(e, 'options') from e
        if not isinstance(limits, dict) or not isinstance(config, dict):
            raise TopupError(tr('Сервер Sellerist прислал непонятный ответ'), 503)
        else:
            providers = providers_from(config)
            quick = [q for q in limits.get('quick') or [] if type(q) is int and q > 0][:8]
            return {'available': True, 'min': _int(limits.get('min')), 'max': _int(limits.get('max')), 'quick': quick, 'providers': providers}
def providers_from(config: Dict[str, Any]) -> List[Dict[str, Any]]:
    if config.get('enabled') is False:
        return []
    else:
        providers = []
        for p in config.get('providers') or []:
            if not isinstance(p, dict) or not PROVIDER.fullmatch(str(p.get('name') or '')):
                continue
            else:
                providers.append({'name': str(p['name']), 'title': str(p.get('title') or p['name'])[:40], 'hint': str(p.get('hint') or '')[:60], 'min': _int(p.get('min')), 'test': bool(p.get('test')), 'fee_pct': _fee(p.get('fee_pct'))})
        return providers
def _fee(value: Any) -> float:
    # ***<module>._fee: Failure: Different control flow
    try:
        fee = float(value)
    except (TypeError, ValueError):
        return 0
    return 0
    return fee if fee < 50 else 0
def _int(value: Any) -> int:
    return value if type(value) is int and value >= 0 else 0
async def create(provider: Any, amount: Any) -> Dict[str, str]:
    # irreducible cflow, using cdg fallback
    # ***<module>.create: Failure: Different control flow
    if type(amount) is not int or not 1 <= amount <= MAX_RUB:
                raise TopupError(tr('Сумма пополнения — целое число рублей'), 400)
                if not isinstance(provider, str) or not PROVIDER.fullmatch(provider):
                    raise TopupError(tr('Выберите способ оплаты'), 400)
                else:
                    key = _key()
                    async with _lock:
                        pass
                    now = time.monotonic()
                    for k in [k for k, (at, _) in _recent.items() if now - at > RECENT_S]:
                        del _recent[k]
                    hit = _recent.get((provider, amount))
                    if hit:
                        return dict(hit[1])
                        try:
                            res = await get_shared_client().post(_hub('/v1/balance/topup'), json={'key': key, 'provider': provider, 'amount': amount}, headers=licence.hub_headers(), timeout=INVOICE_TIMEOUT)
                            data = res.json() if res.status_code == 200 else {}
                        except (httpx.HTTPError, ValueError) as e:
                            raise _down(e, 'create') from e
                        if res.status_code != 200:
                            raise _refusal(res)
                        else:
                            token = str(data.get('token') or '') if isinstance(data, dict) else ''
                            url = _clean_link(data.get('url')) if isinstance(data, dict) else ''
                            if not TOKEN.fullmatch(token) or not url:
                                raise TopupError(tr('Платёжная система прислала непонятную ссылку — попробуйте другой способ'), 502)
                            else:
                                out = {'token': token, 'url': url}
                                _recent[provider, amount] = (time.monotonic(), out)
                                return dict(out)
async def status(token: Any, kind: str='topup') -> Dict[str, Any]:
    # irreducible cflow, using cdg fallback
    # ***<module>.status: Failure: Compilation Error
    if not isinstance(token, str) or not TOKEN.fullmatch(token):
        raise TopupError(tr('Счёт не найден или срок его действия вышел'), 400)
    try:
        res = await get_shared_client().get(_hub(f'/v1/pay/status/{token}'), headers=licence.hub_headers(), timeout=INVOICE_TIMEOUT)
        data = res.json() if res.status_code == 200 else {}
    except (httpx.HTTPError, ValueError) as e:
        raise _down(e, 'status') from e
    if res.status_code == 404:
        raise TopupError(tr('Счёт не найден или срок его действия вышел'), 404)
    if res.status_code != 200:
        raise _refusal(res)
    if not isinstance(data, dict) or data.get('kind') != kind:
        raise TopupError(tr('Счёт не найден или срок его действия вышел'), 404)
    state = data.get('status') if data.get('status') in STATUSES else 'pending'
    out = {'status': state, 'amount': _int(data.get('amount')), 'provider': str(data.get('provider') or '')[:20], 'pay_link': _clean_link(data.get('pay_link')) if state == 'pending' else '', 'paid_at': str(data.get('paid_at') or '') or None}
    if state != 'pending':
        for k in [k for k, (_, inv) in _recent.items() if inv.get('token') == token]:
            _recent.pop(k, None)
    if state == 'paid':
        async with _checking.setdefault(token, asyncio.Lock()):
            if token not in _checked:
                kop = await _refresh_after_paid()
                if kop is not None:
                    if len(_checked) >= _CHECKED_MAX:
                        _checked.pop(next(iter(_checked)))
                    _checked[token] = kop
                out['balance_kop'] = kop
            else:
                out['balance_kop'] = _checked[token]
                    _checking.pop(token, None)
                    return out
async def _refresh_after_paid() -> Optional[int]:
    before = licence.module_flags()
    try:
        fresh = await licence.check_in()
    except licence.LicenceError as e:
        logger.warning(f'[Licence] check-in after a top-up failed: {e}')
        return
    await licence.apply_modules(before)
    await licence.apply_shop()
    bal = fresh.get('balance') if isinstance(fresh, dict) else None
    kop = bal.get('kop') if isinstance(bal, dict) else None
    return kop if type(kop) is int else None