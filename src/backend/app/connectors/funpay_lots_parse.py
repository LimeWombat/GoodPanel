# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/connectors/funpay_lots_parse.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import re
from typing import Any, Dict, List, Optional, Set, Tuple
from urllib.parse import parse_qs, urlsplit
from app.connectors.funpay_parsers import _attr, fast_soup
def _price(item: Any) -> float:
    tc_price = item.find('div', class_='tc-price')
    if not tc_price:
        return 0.0
    else:
        data_s = _attr(tc_price, 'data-s')
        if data_s:
            try:
                return float(data_s)
            except ValueError:
                return 0.0
        else:
            price_clean = re.sub('[^\\d.]', '', tc_price.text.replace(' ', '').replace(',', '.'))
            try:
                return float(price_clean) if price_clean else 0.0
            except ValueError:
                return 0.0
def _lot(item: Any, lot_id: str, node_id: str, category: str, currency: str) -> Dict[str, Any]:
    title_elem = item.find('div', class_='tc-desc-text')
    description = title_elem.text.strip() if title_elem else 'Предложение'
    price = _price(item)
    auto = bool(item.find('i', class_='auto-dlv-icon') or item.find('div', class_='auto-delivery-icon'))
    server_elem = item.find('div', class_='tc-server')
    active = 'warning' not in item.get_attribute_list('class')
    return {'id': lot_id, 'lot_id': lot_id, 'node_id': node_id, 'title': description, 'description': description, 'price': price, 'raw_price': f'{price} {currency}', 'currency': currency, 'category': category, 'server': server_elem.text.strip() if server_elem else None, 'auto_delivery': auto, 'is_active': active, 'status': 'active' if active else 'paused'}
def parse_profile_lots(html: str, currency: str) -> Tuple[List[Dict[str, Any]], Set[str]]:
    soup = fast_soup(html)
    lots = []
    nodes = set()
    for cat_div in soup.find_all('div', class_='offer-list-title-container'):
        cat_h3 = cat_div.find('h3')
        cat_link = cat_h3.find('a') if cat_h3 else None
        if not cat_link:
            continue
        else:
            category = cat_link.text.strip()
            cat_href = _attr(cat_link, 'href') or ''
            node_id = cat_href.rstrip('/').split('/')[(-1)] if '/' in cat_href else None
            if node_id and node_id.isdigit():
                    nodes.add(node_id)
            parent = cat_div.parent
            for item in parent.find_all('a', class_='tc-item') if parent else []:
                href = _attr(item, 'href') or ''
                lot_id = href.split('id=')[(-1)] if 'id=' in href else None
                if lot_id:
                    lots.append(_lot(item, str(lot_id), str(node_id or ''), category, currency))
    soup.decompose()
    return (lots, nodes)
def parse_trade_page(html: str, node_id: str, currency: str, strict: bool=False) -> List[Dict[str, Any]]:
    soup = fast_soup(html)
    back_link = soup.find('div', class_='back-link') or soup.find('a', class_='js-back-link')
    category = back_link.text.strip() if back_link else f'Раздел #{node_id}'
    lots = []
    for item in soup.find_all('a', class_='tc-item'):
        offer_id = _attr(item, 'data-offer')
        href = _attr(item, 'href') or ''
        if not offer_id and 'offer=' in href:
                offer_id = href.split('offer=')[(-1)].split('&')[0]
        if not offer_id and 'id=' in href:
                offer_id = href.split('id=')[(-1)].split('&')[0]
        if offer_id:
            lots.append(_lot(item, str(offer_id), node_id, category, currency))
    if strict:
        links = (urlsplit(_attr(link, 'href') or '') for link in soup.select('a[href*=\"/lots/offerEdit\"]'))
        seller_page = any((link.path == '/lots/offerEdit' and parse_qs(link.query).get('node') == [node_id] for link in links))
        back = soup.select_one('a.js-back-link[href], .back-link a[href]')
        path = urlsplit(_attr(back, 'href') or '' if back is not None else '').path
        if not seller_page or (not lots and path.rstrip('/') != f'/lots/{node_id}'):
            soup.decompose()
            raise ValueError('Unrecognized FunPay seller trade page')
    soup.decompose()
    return lots