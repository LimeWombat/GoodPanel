# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/connectors/funpay_orders_parse.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import re
from typing import Any, Dict, List, Optional, Tuple
from app.connectors.funpay_dates import parse_funpay_date
from app.connectors.funpay_parsers import _attr, fast_soup
_QTY_RE = re.compile('(\\d+)\\s*(?:шт|pcs|x)', re.IGNORECASE)
def _price(item: Any) -> float:
    price_elem = item.find('div', class_='tc-price')
    price_text = price_elem.text.strip() if price_elem else '0'
    price_clean = re.sub('[^\\d.]', '', price_text.replace(' ', '').replace(',', '.'))
    try:
        return float(price_clean) if price_clean else 0.0
    except ValueError:
        return 0.0
def _order(item: Any, order_id: str, currency: str) -> Dict[str, Any]:
    desc_container = item.find('div', class_='order-desc')
    title = 'Товар FunPay'
    subcategory = None
    if desc_container:
        inner_divs = desc_container.find_all('div', recursive=False)
        if inner_divs:
            title = inner_divs[0].text.strip()
            if len(inner_divs) > 1:
                subcategory = inner_divs[1].text.strip()
        else:
            title = desc_container.text.strip()
    if not subcategory:
        muted_elem = item.find('div', class_='text-muted')
        if muted_elem:
            subcategory = muted_elem.text.strip()
    classname = item.get_attribute_list('class')
    if 'warning' in classname:
        status, raw_status = ('refunded', 'Возврат')
    else:
        if 'info' in classname:
            status, raw_status = ('paid', 'Оплачен')
        else:
            status, raw_status = ('completed', 'Закрыт')
    date_elem = item.find('div', class_='tc-date-time') or item.find('div', class_='tc-date')
    order_date_str = re.sub('\\s+', ' ', date_elem.text).strip() if date_elem else None
    buyer_elem = item.find('div', class_='media-user-name') or item.find('div', class_='tc-user')
    qty_match = _QTY_RE.search(title)
    return {'id': order_id, 'external_order_id': order_id, 'title': title, 'subcategory': subcategory, 'order_date_str': order_date_str, 'created_at': parse_funpay_date(order_date_str, default_dt=None), 'price': _price(item), 'currency': currency, 'status': status, 'raw_status': raw_status, 'customer_name': buyer_elem.text.strip() if buyer_elem else 'Покупатель', 'quantity': int(qty_match.group(1)) if qty_match else 1}
def parse_orders_page(html: str, currency: str) -> Tuple[List[Dict[str, Any]], Optional[str], bool]:
    soup = fast_soup(html)
    items = soup.find_all('a', class_='tc-item')
    orders = []
    for item in items:
        order_id_elem = item.find('div', class_='tc-order')
        if order_id_elem:
            orders.append(_order(item, order_id_elem.text.strip().lstrip('#'), currency))
    next_elem = soup.find('input', {'type': 'hidden', 'name': 'continue'})
    token = _attr(next_elem, 'value') if next_elem else None
    soup.decompose()
    return (orders, token, bool(items))