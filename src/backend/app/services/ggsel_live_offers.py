# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/ggsel_live_offers.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from typing import Any, Dict, List
from app.connectors.ggsel_client import GGselClient
async def all_offers(client: GGselClient) -> List[Dict[str, Any]]:
    # ***<module>.all_offers: Failure: Different bytecode
    offers = []
    for page in range(1, 100):
        res = await client.get_offers_page(page=page, limit=100)
        batch = res.get('offers') or []
        offers.extend(batch)
        if not batch or len(batch) < 100 or res.get('pagination', {}).get('has_next_page') is False:
            return offers
    return offers