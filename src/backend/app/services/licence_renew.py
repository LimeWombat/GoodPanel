# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/licence_renew.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

global _lock
import asyncio
import time
from typing import Any, Dict, List, Tuple
import httpx
from app.core.config import settings
from app.core.i18n import tr
from app.core.shared_transport import get_shared_client
from app.services import licence, licence_topup
from app.services.balance_clean import _link as _clean_link
from app.services.balance_clean import clean_breakdown, hub_detail
from app.services.licence_topup import PROVIDER, RECENT_S, TOKEN, TopupError, providers_from
PERIODS = (1, 3, 12)
MAX_RUB = 10000000
_recent: Dict[Tuple[str, int, int], Tuple[float, Dict[str, str]]] = {}
_lock = asyncio.Lock()
def reset_recent() -> None:
    global _lock
    _recent.clear()
    _lock = asyncio.Lock()
_REASONS = {'tier': lambda: tr('Этот ключ не для панели — продлить его здесь нельзя'), 'blocked': lambda: tr('Подписка заблокирована — напишите в поддержку'), 'unlimited': lambda: tr('Подписка бессрочная — платить не нужно')}
def _hub(path: str) -> str:
    return licence_topup._hub(path)
def _num(value: Any) -> int:
    return value if type(value) is int and value >= 0 else 0
async def _post(path: str, body: Dict[str, Any]) -> Dict[str, Any]:
    # irreducible cflow, using cdg fallback
    try:
        res = await get_shared_client().post(_hub(path), json=body, headers=licence.hub_headers(), timeout=licence_topup.INVOICE_TIMEOUT if path == '/v1/pay/create' else licence.TIMEOUT)
        data = res.json() if res.status_code == 200 else {}
    except (httpx.HTTPError, ValueError) as e:
        raise licence_topup._down(e, f'renew {path}') from e
    if res.status_code == 409:
        raise TopupError(hub_detail(res) or tr('Цена изменилась — проверьте новую и оплатите ещё раз'), 409)
    else:
        if res.status_code != 200:
            raise licence_topup._refusal(res)
        else:
            if not isinstance(data, dict):
                raise TopupError(tr('Сервер Sellerist прислал непонятный ответ'), 503)
            else:
                return data
def _key() -> str:
    return licence_topup._key()
async def _lookup(key: str) -> Dict[str, Any]:
    return await _post('/v1/pay/lookup', {'key': key})
def _modules(summary: Dict[str, Any]) -> List[str]:
    return [m for m in summary.get('modules') or [] if isinstance(m, str) and PROVIDER.fullmatch(m)]
async def _quote(key: str, months: int, modules: List[str]) -> Dict[str, Any]:
    return await _post('/v1/pay/quote', {'key': key, 'months': months, 'modules': modules})
def _period(q: Dict[str, Any], months: int) -> Dict[str, Any]:
    out = {'months': months, 'days': _num(q.get('days')), 'total': _num(q.get('total')), 'monthly': _num(q.get('monthly')), 'discount': _num(q.get('discount')), 'lapsed': bool(q.get('lapsed'))}
    if (bd := clean_breakdown(q.get('breakdown'))) is not None:
        out['breakdown'] = bd
    return out
def _not_renewable(summary: Dict[str, Any]) -> str:
    if summary.get('tier') != 'panel':
        return 'tier'
    else:
        if summary.get('blocked'):
            return 'blocked'
        else:
            if summary.get('unlimited'):
                return 'unlimited'
            else:
                return ''
async def options() -> Dict[str, Any]:
    # irreducible cflow, using cdg fallback
    empty = {'available': False, 'periods': [], 'providers': [], 'modules': [], 'expires_at': None}
    if not str(settings.LICENCE_KEY or '').strip():
        return empty
    else:
        key = _key()
        summary = await _lookup(key)
        reason = _not_renewable(summary)
        if reason:
            return {**empty, 'reason': reason, 'unlimited': bool(summary.get('unlimited'))}
        else:
            modules = _modules(summary)
            try:
                config_res = await get_shared_client().get(_hub('/v1/pay/config'), headers=licence.hub_headers(), timeout=licence.TIMEOUT)
                config = config_res.json() if config_res.status_code == 200 else {}
            except (httpx.HTTPError, ValueError) as e:
                raise licence_topup._down(e, 'renew config') from e
            if config_res.status_code != 200:
                raise licence_topup._refusal(config_res)
            else:
                quotes = await asyncio.gather(*[_quote(key, m, modules) for m in PERIODS])
                return {'available': True, 'periods': [_period(q, m) for q, m in zip(quotes, PERIODS, strict=True)], 'providers': providers_from(config) if isinstance(config, dict) else [], 'modules': modules, 'expires_at': summary.get('expires_at') if isinstance(summary.get('expires_at'), str) else None, 'unlimited': bool(summary.get('unlimited'))}
async def create(provider: Any, months: Any, expect_total: Any) -> Dict[str, str]:
    # irreducible cflow, using cdg fallback
    # ***<module>.create: Failure: Different control flow
    if type(months) is not int or months not in PERIODS:
        raise TopupError(tr('Срок — 1, 3 или 12 месяцев'), 400)
    if not isinstance(provider, str) or not PROVIDER.fullmatch(provider):
        raise TopupError(tr('Выберите способ оплаты'), 400)
    if type(expect_total) is not int or not 1 <= expect_total <= MAX_RUB:
                raise TopupError(tr('Не видно цену, которую вы подтверждаете — откройте окно продления ещё раз'), 400)
                key = _key()
                async with _lock:
                    now = time.monotonic()
                    for k in [k for k, (at, _) in _recent.items() if now - at > RECENT_S]:
                        del _recent[k]
                    hit = _recent.get((provider, months, expect_total))
                    if hit:
                        return dict(hit[1])
                        summary = await _lookup(key)
                        reason = _not_renewable(summary)
                        if reason:
                            raise TopupError(_REASONS[reason](), 400)
                        else:
                            modules = _modules(summary)
                            fresh = _num((await _quote(key, months, modules)).get('total'))
                            if fresh != expect_total:
                                raise TopupError(tr('Цена изменилась — теперь {total} ₽. Проверьте и оплатите ещё раз', total=fresh), 409)
                            else:
                                data = await _post('/v1/pay/create', {'key': key, 'months': months, 'modules': modules, 'provider': provider, 'expect_total': expect_total})
                                token = str(data.get('token') or '')
                                url = _clean_link(data.get('url'))
                                if not TOKEN.fullmatch(token) or not url:
                                    raise TopupError(tr('Платёжная система прислала непонятную ссылку — попробуйте другой способ'), 502)
                                else:
                                    out = {'token': token, 'url': url}
                                    _recent[provider, months, expect_total] = (time.monotonic(), out)
                                    return dict(out)
                                pass
async def status(token: Any) -> Dict[str, Any]:
    out = await licence_topup.status(token, kind='renew')
    if out['status'] != 'pending':
        for k in [k for k, (_, inv) in _recent.items() if inv.get('token') == token]:
            _recent.pop(k, None)
    return out