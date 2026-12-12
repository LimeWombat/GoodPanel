# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/marketplace_fee.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

global _table
import json
import logging
import time
from pathlib import Path
from typing import Any, Dict, Optional, Tuple
from app.constants import FALLBACK_MARKETPLACE_FEE_SHARE
logger = logging.getLogger(__name__)
_CACHE_TTL = 3600.0
_cache: Dict[str, Tuple[float, float]] = {}
_TABLE_FILE = Path(__file__).with_name('ggsel_category_fees.json')
_table: Optional[Dict[str, float]] = None
def collected_ggsel_fee(category_id: Any) -> Optional[float]:
    global _table
    if _table is None:
        try:
            _table = {str(k): float(v) for k, v in json.loads(_TABLE_FILE.read_text(encoding='utf-8'))['fees'].items()}
        except (OSError, ValueError, KeyError) as e:
            logger.warning(f'[MarketplaceFee] collected GGSel fees unreadable: {e}')
            _table = {}
    return _table.get(str(category_id)) if category_id is not None else None
def fee_from_offer(offer: Optional[Dict[str, Any]]) -> Optional[float]:
    cat = (offer or {}).get('category') if isinstance(offer, dict) else None
    if not isinstance(cat, dict):
        return
    else:
        try:
            share = float(cat['fee']) + float(cat.get('payment_fee') or 0.0)
        except (KeyError, TypeError, ValueError):
            return collected_ggsel_fee(cat.get('id'))
        if 0.0 <= share < 0.9:
            return share
        else:
            return collected_ggsel_fee(cat.get('id'))
async def ggsel_fee_share(client: Any, offer_id: Any) -> float:
    oid = str(offer_id or '').strip()
    if not oid:
        return FALLBACK_MARKETPLACE_FEE_SHARE
    else:
        hit = _cache.get(oid)
        if hit and time.time() - hit[1] < _CACHE_TTL:
            return hit[0]
        else:
            try:
                share = fee_from_offer(await client.get_offer(oid))
            except Exception as e:
                logger.warning(f'[MarketplaceFee] GGSel offer #{oid} fee unreadable: {e}')
                share = None
            if share is None:
                return hit[0] if hit else FALLBACK_MARKETPLACE_FEE_SHARE
            else:
                _cache[oid] = (share, time.time())
                return share
def funpay_fee_share(paid_rub: float, our_price_rub: float, quantity: float=1) -> Optional[float]:
    try:
        paid = float(paid_rub or 0.0)
        ours = float(our_price_rub or 0.0) * max(1.0, float(quantity or 1))
    except (TypeError, ValueError):
        return None
    if paid <= 0.0 or ours <= 0.0:
        return None
    else:
        share = max(0.0, 1.0 - ours / paid)
        return share if share < 0.5 else None
def plati_fee_share(details: Optional[Dict[str, Any]]) -> Optional[float]:
    try:
        amount = float((details or {}).get('amount') or 0.0)
        profit = float((details or {}).get('profit') or 0.0)
    except (TypeError, ValueError):
        return None
    if amount <= 0.0 or profit <= 0.0:
        return None
    else:
        share = 1.0 - profit / amount
        return share if 0.0 <= share <= 0.5 else None
async def order_fee_share(db: Any, order: Any, our_price_rub: Optional[float]=None, quantity: float=1) -> float:
    # irreducible cflow, using cdg fallback
    # ***<module>.order_fee_share: Failure: Compilation Error
    marketplace = str(getattr(order, 'marketplace', '') or '').lower()
    if marketplace == 'funpay':
        share = funpay_fee_share(getattr(order, 'total_price', 0.0) or 0.0, our_price_rub or 0.0, quantity)
        return FALLBACK_MARKETPLACE_FEE_SHARE if share is None else share
    else:
        if marketplace == 'digiseller':
            return await _plati_order_fee_share(db, order)
        else:
            if marketplace != 'ggsel':
                return FALLBACK_MARKETPLACE_FEE_SHARE
        from app.connectors.ggsel_client import GGselClient
        from app.core.crypto import decrypt_secret
        from app.models.marketplace_account import MarketplaceAccount
        acc = await db.get(MarketplaceAccount, order.marketplace_account_id) if order.marketplace_account_id else None
        if not isinstance(acc, MarketplaceAccount) or not acc.credentials_encrypted:
            return FALLBACK_MARKETPLACE_FEE_SHARE
            client = GGselClient(api_key=decrypt_secret(acc.credentials_encrypted))
            return await ggsel_fee_share(client, getattr(order, 'external_product_id', None))
                except Exception as e:
                        logger.warning(f"[MarketplaceFee] Order #{getattr(order, 'external_order_id', '?')}: {e}")
                        return FALLBACK_MARKETPLACE_FEE_SHARE
async def _plati_order_fee_share(db: Any, order: Any) -> float:
    # irreducible cflow, using cdg fallback
    # ***<module>._plati_order_fee_share: Failure: Compilation Error
    from app.connectors.digiseller_client import DigisellerClient
    from app.core.crypto import decrypt_secret
    from app.models.marketplace_account import MarketplaceAccount
    acc = await db.get(MarketplaceAccount, order.marketplace_account_id) if order.marketplace_account_id else None
    if not isinstance(acc, MarketplaceAccount) or not acc.credentials_encrypted:
        return FALLBACK_MARKETPLACE_FEE_SHARE
        client = DigisellerClient(seller_id=int(acc.seller_id or 0), api_key=decrypt_secret(acc.credentials_encrypted))
        details = await client.fetch_order_info(getattr(order, 'external_order_id', ''))
        share = plati_fee_share(details)
        if share is None:
            return FALLBACK_MARKETPLACE_FEE_SHARE
            return share
            except Exception as e:
                    logger.warning(f"[MarketplaceFee] Plati order #{getattr(order, 'external_order_id', '?')}: {e}")
                    return FALLBACK_MARKETPLACE_FEE_SHARE