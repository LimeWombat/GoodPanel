# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/connectors/funpay_trade_lock.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import asyncio
import logging
from typing import Any, Optional
from app.connectors.funpay_parsers import _attr, fast_soup
logger = logging.getLogger(__name__)
_ACTIVE = '.trade-lock-setting-box li.megaswitch-radio.active'
def parse_trade_lock(html: str) -> Optional[int]:
    li = fast_soup(html).select_one(_ACTIVE)
    value = _attr(li, 'data-value') if li is not None else None
    return int(value) if value in ('0', '1') else None
async def read_trade_lock(conn: Any) -> Optional[int]:
    # irreducible cflow, using cdg fallback
    # ***<module>.read_trade_lock: Failure: Compilation Error
    res = await conn._http.get(f'{conn.BASE_URL}/account/settings')
    if res.status_code != 200:
        logger.warning(f'[FunPay] trade lock read: HTTP {res.status_code}')
            return
        return await asyncio.to_thread(parse_trade_lock, res.text)
            except Exception as e:
                    logger.warning(f'[FunPay] trade lock read failed: {type(e).__name__}')
                        return
async def set_trade_lock(conn: Any, mode: int) -> bool:
    # irreducible cflow, using cdg fallback
    # ***<module>.set_trade_lock: Failure: Compilation Error
    if not conn.csrf_token or not conn.user_id:
        await conn.get_profile_and_balance()
    if not conn.csrf_token or not conn.user_id:
        return False
            res = await conn._http.post(f'{conn.BASE_URL}/trade/tradeLockSettings', data={'csrf_token': conn.csrf_token, 'userId': str(conn.user_id), 'mode': str(int(mode))}, headers={'Accept': 'application/json, text/javascript, */*; q=0.01', 'Content-Type': 'application/x-www-form-urlencoded; charset=UTF-8', 'X-Requested-With': 'XMLHttpRequest'})
            if res.status_code != 200:
                logger.warning(f'[FunPay] trade lock set {mode}: HTTP {res.status_code}')
                    return False
                try:
                    body = res.json()
                except ValueError:
                    body = None
                if isinstance(body, dict):
                    if body.get('error'):
                        logger.warning(f"[FunPay] trade lock set {mode} refused: {str(body.get('msg') or body.get('error'))[:200]}")
                            return False
                        return True
                    current = await read_trade_lock(conn)
                    if current == int(mode):
                        return True
                        logger.warning(f'[FunPay] trade lock set {mode}: unclear answer, mode on the page is {current}')
                            return False
            except Exception as e:
                    logger.warning(f'[FunPay] trade lock set {mode} failed: {type(e).__name__}')
                        return False