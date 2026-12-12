# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/fx_rate_service.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

global _last_successful_time
global _last_successful_rate
global _cbr_failed_at
global _nova_rate
global _nova_rate_time
global _cached_rate
global _last_fetch_time
global _nova_failed_at
import logging
import time
from typing import Optional
from app.constants import DEFAULT_USD_RUB_RATE
from app.core.shared_transport import get_shared_client
from app.services import supplier_modules
logger = logging.getLogger(__name__)
CBR_DAILY_JSON_URL = 'https://www.cbr-xml-daily.ru/daily_json.js'
CACHE_TTL_SECONDS = 3600.0
MAX_STALE_TTL_SECONDS = 86400.0
FAILED_RETRY_SECONDS = 300.0
_cached_rate: Optional[float] = None
_last_fetch_time: float = 0.0
_last_successful_rate: Optional[float] = None
_last_successful_time: float = 0.0
_cbr_failed_at: float = 0.0
_nova_failed_at: float = 0.0
def reset_fx_cache() -> None:
    global _last_successful_time
    global _last_successful_rate
    global _cbr_failed_at
    global _nova_rate
    global _nova_rate_time
    global _cached_rate
    global _last_fetch_time
    global _nova_failed_at
    _cbr_failed_at = _nova_failed_at = 0.0
    _cached_rate = None
    _last_fetch_time = 0.0
    _last_successful_rate = None
    _last_successful_time = 0.0
    _nova_rate = None
    _nova_rate_time = 0.0
async def _fetch_cbr(now: float) -> Optional[float]:
    # irreducible cflow, using cdg fallback
    global _last_fetch_time
    global _cached_rate
    global _last_successful_time
    global _last_successful_rate
    # ***<module>._fetch_cbr: Failure: Compilation Error
    raw_rate = None
        client = get_shared_client()
        resp = await client.get(CBR_DAILY_JSON_URL, timeout=5.0)
        if resp.status_code == 200:
            data = resp.json()
            val = data.get('Valute', {}).get('USD', {}).get('Value')
            if val is not None:
                parsed_val = float(val)
                if parsed_val > 0:
                    raw_rate = parsed_val
                    _cached_rate = raw_rate
                    _last_fetch_time = now
                    _last_successful_rate = raw_rate
                    _last_successful_time = now
                        return raw_rate
            logger.warning(f'[FxRateService] CBR returned non-200 status: {resp.status_code}')
                    return raw_rate
                        except Exception as e:
                                logger.warning(f'[FxRateService] Network error fetching CBR USD/RUB rate: {e}')
async def get_usd_rub_for_margin() -> float:
    global _cbr_failed_at
    now = time.time()
    if _cached_rate is not None and now - _last_fetch_time < CACHE_TTL_SECONDS:
        return max(_cached_rate, DEFAULT_USD_RUB_RATE)
    else:
        raw_rate = None
        if now - _cbr_failed_at >= FAILED_RETRY_SECONDS:
            raw_rate = await _fetch_cbr(now)
            if raw_rate is None:
                _cbr_failed_at = now
        if raw_rate is not None:
            return max(raw_rate, DEFAULT_USD_RUB_RATE)
        else:
            if _last_successful_rate is not None and now - _last_successful_time < MAX_STALE_TTL_SECONDS:
                age_hours = (now - _last_successful_time) / 3600.0
                logger.warning(f'[FxRateService] Using stale CBR USD/RUB rate {_last_successful_rate} ({age_hours:.1f}h old) due to current fetch failure.')
                return max(_last_successful_rate, DEFAULT_USD_RUB_RATE)
            else:
                fallback_rate = DEFAULT_USD_RUB_RATE * 1.15
                logger.warning(f'[FxRateService] No CBR USD/RUB rate available and no valid cache (<24h). Using conservative fallback rate {fallback_rate:.2f} (DEFAULT * 1.15).')
                return max(fallback_rate, DEFAULT_USD_RUB_RATE)
async def get_usd_rub_quote() -> dict:
    from datetime import datetime, timezone
    await get_usd_rub_for_margin()
    if _last_successful_rate is not None:
        fresh = time.time() - _last_successful_time < CACHE_TTL_SECONDS
        return {'usd_rub': round(_last_successful_rate, 4), 'as_of': datetime.fromtimestamp(_last_successful_time, tz=timezone.utc).isoformat(), 'source': 'cbr' if fresh else 'cbr_stale'}
    else:
        return {'usd_rub': float(DEFAULT_USD_RUB_RATE), 'as_of': None, 'source': 'default'}
_nova_rate: Optional[float] = None
_nova_rate_time: float = 0.0
async def _nova_usd_rub() -> Optional[float]:
    global _nova_rate
    global _nova_rate_time
    global _nova_failed_at
    now = time.time()
    if _nova_rate is not None and now - _nova_rate_time < CACHE_TTL_SECONDS:
        return _nova_rate
    else:
        if now - _nova_failed_at < FAILED_RETRY_SECONDS:
            return _nova_rate if _nova_rate is not None and now - _nova_rate_time < MAX_STALE_TTL_SECONDS else None
        else:
            if not supplier_modules.available():
                return
            else:
                try:
                    from app.connectors.nova_gifts_client import NovaGiftsClient
                    res = await NovaGiftsClient().get_steam_rates()
                    rate = float((res.get('rates') or {}).get('RUB') or 0.0) if not res.get('fallback') else 0.0
                except Exception as e:
                    logger.warning(f'[FxRateService] Nova USD/RUB rate unavailable: {e}')
                    rate = 0.0
                if rate > 0:
                    _nova_rate, _nova_rate_time = (rate, now)
                    return rate
                else:
                    _nova_failed_at = now
                    if _nova_rate is not None and now - _nova_rate_time < MAX_STALE_TTL_SECONDS:
                        return _nova_rate
                    else:
                        return None
async def get_usd_rub_for_cost() -> float:
    from app.core.config import settings
    margin = max(0.0, float(getattr(settings, 'NOVA_TOPUP_MARGIN_RUB', 0.0) or 0.0))
    fallback = await get_usd_rub_for_margin()
    cbr = _last_successful_rate if _last_successful_rate is not None and time.time() - _last_successful_time < MAX_STALE_TTL_SECONDS else None
    rates = [r for r in [cbr, await _nova_usd_rub()] if r]
    return round(max(rates) + margin, 4) if rates else fallback