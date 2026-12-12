# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/connectors/funpay_html_helpers.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from __future__ import annotations
import re
from typing import Any, Dict, List, Optional, Tuple
from app.connectors import funpay_parsers
from app.connectors.funpay_dates import parse_funpay_date
from app.connectors.funpay_parsers import _attr, _attr_req
def parse_order_details_html(html: str, clean_id: str, currency: str) -> Dict[str, Any]:
    soup = funpay_parsers.fast_soup(html)
    try:
        return _extract_order_details(soup, html, clean_id, currency)
    finally:
        soup.decompose()
def _extract_order_details(soup: Any, html: str, clean_id: str, currency: str) -> Dict[str, Any]:
    # ***<module>._extract_order_details: Failure: Different bytecode
    page = funpay_parsers.parse_order_page(html, clean_id, soup=soup)
    messages = page['buyer_messages']
    params = dict(page['params'])
    for row in soup.select('tr'):
        name_el = row.select_one('.param-name, th')
        val_el = row.select_one('.param-value, td')
        if name_el and val_el:
                params[name_el.text.strip().lower()] = val_el.text.strip()
    title = None
    for title_key in ['товар', 'описание', 'краткое описание', 'название']:
        if title_key in params:
            title = params[title_key]
            break
    if not title:
        title_elem = soup.select_one('.order-desc, .order-title, .tc-desc-text, .tc-desc, h1')
        if title_elem:
            title = title_elem.get_text(' ', strip=True)
            if re.match('^Заказ\\s*#', title, re.IGNORECASE):
                title = None
    if not title:
        title = f'Товар FunPay #{clean_id}'
    subcategory = None
    for cat_key in ['категория', 'раздел', 'игра', 'подкатегория']:
        if cat_key in params:
            subcategory = params[cat_key]
            break
    if not subcategory:
        sub_elem = soup.select_one('.text-muted, .breadcrumb, .order-subcategory')
        if sub_elem:
            subcategory = sub_elem.get_text(strip=True)
    price = 0.0
    price_text = None
    for price_key in ['цена', 'сумма', 'стоимость', 'к оплате', 'получено']:
        if price_key in params:
            price_text = params[price_key]
            break
    if not price_text:
        price_elem = soup.select_one('.tc-price, .order-price, .param-price, span.price')
        if price_elem:
            price_text = price_elem.get_text(strip=True)
    if price_text:
        price_clean = re.sub('[^\\d.]', '', price_text.replace(' ', '').replace(',', '.'))
        if price_clean:
            try:
                price = float(price_clean)
            except ValueError:
                price = 0.0
    raw_status = params.get('статус')
    if not raw_status:
        status_elem = soup.select_one('.order-status, .badge, .alert-info, .alert-success, .alert-warning')
        if status_elem:
            raw_status = status_elem.get_text(strip=True)
    raw_status_lower = (raw_status or '').lower()
    if any((s in raw_status_lower for s in ['возврат', 'отменен', 'refunded', 'cancelled'])):
        normalized_status = 'refunded'
    else:
        if any((s in raw_status_lower for s in ['оплачен', 'paid', 'в процессе', 'ждет выполнения', 'доставляется'])):
            normalized_status = 'paid'
        else:
            normalized_status = 'completed'
    customer_name = page['buyer'] or params.get('покупатель') or params.get('клиент')
    if not customer_name:
        buyer_elem = soup.select_one('.media-user-name, a.user-link, a[href*=\'/users/\']')
        if buyer_elem:
            customer_name = buyer_elem.get_text(strip=True)
    order_date_str = params.get('дата') or params.get('создан') or params.get('время')
    if not order_date_str:
        date_elem = soup.select_one('.tc-date-time, .tc-date, .order-date')
        if date_elem:
            order_date_str = date_elem.get_text(strip=True)
    return {'order_id': clean_id, 'title': title, 'subcategory': subcategory, 'price': price, 'currency': currency or 'RUB', 'status': normalized_status, 'raw_status': raw_status or 'Закрыт', 'customer_name': customer_name, 'order_date_str': order_date_str, 'created_at': parse_funpay_date(order_date_str, default_dt=None) if order_date_str else None, 'summary': page['summary'], 'node_id': page['node_id'], 'quantity': page['quantity'], 'buyer': page['buyer'], 'List[Dict[str, Any]]': List[Dict[str, Any]], 'List[Tuple[str, Optional[int]]]': List[Tuple[str, Optional[int]]], '__future__': __future__, 're': re, 'typing': typing, 'app.connectors': app.connectors}
def parse_promo_nodes_html(html: str, default_sec_title: str) -> List[Dict[str, Any]]:
    # ***<module>.parse_promo_nodes_html: Failure: Different control flow
    soup = funpay_parsers.fast_soup(html)
    try:
        nodes = []
        for g in soup.find_all('div', class_='promo-game-item'):
            title_elem = g.find('div', class_='game-title')
            game_title = title_elem.text.strip() if title_elem else ''
            for a in g.find_all('a', href=True):
                href = _attr_req(a, 'href')
                if '/lots/' in href:
                    node_id = href.rstrip('/').split('/')[(-1)]
                    sec_title = a.text.strip() or default_sec_title
                    full_title = f'{game_title} - {sec_title}' if game_title and sec_title != game_title else game_title or sec_title
                    nodes.append({'id': int(node_id) if node_id.isdigit() else node_id, 'node_id': node_id, 'title': full_title, 'tree': f'{game_title} > {sec_title}', 'url': f'https://funpay.com/lots/{node_id}/'})
        return nodes
    finally:
        pass
def parse_promo_games_keys_html(html: str) -> List[Tuple[str, Optional[int]]]:
    # ***<module>.parse_promo_games_keys_html: Failure: Different control flow
    soup = funpay_parsers.fast_soup(html)
    try:
        out = []
        for g in soup.select('.promo-game-item'):
            t = g.select_one('.game-title')
            if not t:
                continue
            else:
                node = None
                for a in g.select('.list-inline a'):
                    if a.get_text(strip=True) == 'Ключи':
                        m = re.search('/lots/(\\d+)', _attr(a, 'href') or '')
                        node = int(m.group(1)) if m else None
                out.append((t.get_text(strip=True), node))
        return out
    finally:
        pass