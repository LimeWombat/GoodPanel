# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/connectors/rbxcrate_client.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from __future__ import annotations
import logging
import math
from typing import Any, Dict, Optional
import httpx
from app.core.shared_transport import get_shared_client
logger = logging.getLogger(__name__)
DEFAULT_RBXCRATE_URL = 'https://rbxcrate.com/api'
DEFAULT_TIMEOUT = 15.0
class RbxCrateError(Exception):
    pass
class RbxCrateRefused(RbxCrateError):
    pass
class RbxCrateNotFound(RbxCrateRefused):
    pass
class RbxCrateTemporaryError(RbxCrateError):
    pass
def _usd(raw: Any) -> float:
    try:
        val = float(raw)
    except (TypeError, ValueError):
        return 0.0
    return val if math.isfinite(val) else 0.0
def _error_text(resp: httpx.Response) -> str:
    try:
        data = resp.json()
    except ValueError:
        data = None
    if isinstance(data, dict) and data.get('message'):
        code = str(data.get('code') or '')
        text = str(data['message'])[:200]
        return f'{code}: {text}' if code else text
    else:
        return ''
class RbxCrateClient:
    def __init__(self, api_url: str, api_key: str, timeout: float=DEFAULT_TIMEOUT) -> None:
        self.api_url = (api_url or DEFAULT_RBXCRATE_URL).strip().rstrip('/')
        self.api_key = (api_key or '').strip()
        self.timeout = timeout
    async def _request(self, method: str, path: str, *, json_body: Optional[Dict[str, Any]]=None) -> Dict[str, Any]:
        if not self.api_key:
            raise RbxCrateRefused('RBXCrate API key is not configured')
        else:
            client = get_shared_client()
            try:
                resp = await client.request(method, f"{self.api_url}/{path.lstrip('/')}", json=json_body, headers={'api-key': self.api_key, 'Accept': 'application/json'}, timeout=self.timeout)
            except (httpx.TimeoutException, httpx.TransportError) as e:
                raise RbxCrateTemporaryError(f'RBXCrate network error: {type(e).__name__}') from e
            status = resp.status_code
            if status == 429 or status >= 500:
                raise RbxCrateTemporaryError(f'RBXCrate temporary HTTP {status} {_error_text(resp)}'.strip())
            else:
                if status == 404:
                    raise RbxCrateNotFound(f'RBXCrate HTTP 404 {_error_text(resp)}'.strip())
                else:
                    if status >= 400:
                        raise RbxCrateRefused(f'RBXCrate refused HTTP {status}: {_error_text(resp)}'.strip())
                    else:
                        try:
                            data = resp.json()
                        except ValueError as e:
                            raise RbxCrateTemporaryError('RBXCrate returned invalid JSON') from e
                        if not isinstance(data, dict):
                            raise RbxCrateTemporaryError('RBXCrate returned unexpected JSON type')
                        else:
                            return data
    async def get_availability(self) -> Dict[str, Any]:
        data = await self._request('GET', '/orders/instant/availability')
        wallet = data.get('wallet')
        if not isinstance(wallet, dict) or 'available' not in wallet:
            raise RbxCrateTemporaryError('RBXCrate availability has no wallet')
        else:
            packs = {}
            raw_packs = data.get('packs')
            for p in raw_packs if isinstance(raw_packs, list) else []:
                if isinstance(p, dict) and p.get('packId'):
                        packs[str(p['packId'])] = {'robux': int(p.get('robux') or 0), 'nominal_usd': _usd(p.get('nominalPrice')), 'max_charge_usd': _usd(p.get('estimatedMaxCharge')), 'available': bool(p.get('available')), 'reasons': [str(r) for r in p.get('reasons') or []]}
            return {'balance': _usd(wallet.get('balance')), 'reserved': _usd(wallet.get('reserved')), 'available': _usd(wallet.get('available')), 'packs': packs}
    async def get_balance(self) -> Dict[str, Any]:
        got = await self.get_availability()
        return {'balance': got['available'], 'currency': 'USD'}
    async def create_order(self, *, order_id: str, pack_id: str, recipient: str) -> Dict[str, Any]:
        data = await self._request('POST', '/orders/instant', json_body={'packId': pack_id, 'orderId': order_id, 'recipient': recipient.strip()})
        return self._order(data)
    async def get_order(self, order_id: str) -> Dict[str, Any]:
        data = await self._request('POST', '/orders/instant/info', json_body={'orderId': order_id})
        return self._order(data)
    async def continue_order(self, order_id: str, *, mode: str='remaining') -> Dict[str, Any]:
        data = await self._request('POST', '/orders/instant/continue', json_body={'orderId': order_id, 'mode': mode})
        return self._recovery(data)
    async def reissue_link(self, order_id: str) -> Dict[str, Any]:
        data = await self._request('POST', '/orders/instant/reissue-link', json_body={'orderId': order_id})
        return self._recovery(data)
    def _recovery(self, data: Dict[str, Any]) -> Dict[str, Any]:
        order_raw = data.get('order')
        if not isinstance(order_raw, dict):
            raise RbxCrateTemporaryError('RBXCrate recovery answer has no order')
        else:
            return {'accepted': bool(data.get('accepted')), 'order': self._order(order_raw)}
    @staticmethod
    def _order(data: Dict[str, Any]) -> Dict[str, Any]:
        # ***<module>.RbxCrateClient._order: Failure: Different control flow
        oid = str(data.get('orderId') or '').strip()
        status = str(data.get('status') or '').strip().lower()
        if not oid or not status:
            raise RbxCrateTemporaryError('RBXCrate order answer has no orderId or status')
        else:
            raw_err = data.get('error')
            err = raw_err if isinstance(raw_err, dict) else {}
            raw_nxt = data.get('nextAction')
            nxt = raw_nxt if isinstance(raw_nxt, dict) else {}
            return {'order_id': oid, 'status': status, 'robux': int(data.get('robux') or 0), 'delivered_robux': int(data.get('deliveredRobux') or 0), 'recipient_link': data.get('recipientLink') or None, 'link_expires_at': str(err.get('code') or ''), 'error_code': str(nxt.get('reason') or ''), 'error_message': [str(a) for a in data.get('availableActions') or []]}