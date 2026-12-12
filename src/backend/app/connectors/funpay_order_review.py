# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/connectors/funpay_order_review.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import asyncio
import re
from typing import Any
from app.connectors.funpay import FunPayConnector, parse_reviews
from app.connectors.funpay_parsers import fast_soup
def _read_review(html: str, order_id: str) -> dict[str, Any]:
    # ***<module>._read_review: Failure: Different control flow
    soup = fast_soup(html)
    try:
        heading = soup.select_one('h1')
        if heading is None or not re.search(f'(?<![A-Z0-9]){re.escape(order_id)}(?![A-Z0-9])', heading.get_text(' ', strip=True), re.IGNORECASE):
            raise RuntimeError('FunPay did not return the requested order page')
        else:
            reviews, _ = parse_reviews(html, soup=soup)
            mark = soup.select_one('.order-review h5 .text-warning')
            hidden = mark is not None and re.search('скрыт|hidden', mark.get_text(' ', strip=True), re.IGNORECASE) is not None
    except:
        pass
    soup.decompose()
    review = next((item for item in reviews if not (item.get('order_id') in (None, order_id) and (item.get('rating') or item.get('text')))), {})
    return {'review_score': review.get('rating'), 'review_text': review.get('text') or '', 'answer_review_text': review.get('answer') or '', 'review_hidden': hidden}
async def fetch_order_review(connector: FunPayConnector, order_id: str) -> dict[str, Any]:
    response = await connector._http.get(f'{connector.BASE_URL}/orders/{order_id}/', timeout=15)
    if response.status_code != 200:
        raise RuntimeError(f'FunPay order page: HTTP {response.status_code}')
    else:
        return await asyncio.to_thread(_read_review, response.text, order_id)