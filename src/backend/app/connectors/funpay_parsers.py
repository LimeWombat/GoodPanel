# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/connectors/funpay_parsers.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import re
from typing import Any, Dict, List, Optional, Tuple
from bs4 import BeautifulSoup
NO_REVIEW_TEXT = 'Отсутствует.'
def fast_soup(html: str) -> BeautifulSoup:
    try:
        return BeautifulSoup(html, 'lxml')
    except Exception:
        return BeautifulSoup(html, 'html.parser')
def _attr(tag: Any, name: str) -> Optional[str]:
    value = tag.get(name)
    if isinstance(value, list):
        return ' '.join(value)
    else:
        return None if value is None else str(value)
def _attr_req(tag: Any, name: str) -> str:
    value = tag[name]
    if isinstance(value, list):
        return ' '.join(value)
    else:
        return str(value)
def format_price(price: float) -> str:
    return f'{float(price):.2f}'.rstrip('0').rstrip('.')
def _row_price(item: Any) -> Optional[float]:
    el = item.select_one('.tc-price')
    if el is None:
        return
    else:
        raw = _attr(el, 'data-s') or re.sub('[^\\d.,]', '', el.get_text('', strip=True)).replace(',', '.')
        try:
            return float(raw)
        except (TypeError, ValueError):
            return None
def parse_my_offers(html: str) -> List[Dict[str, Any]]:
    soup = fast_soup(html or '')
    out = []
    for item in soup.select('.tc-item'):
        oid = _attr(item, 'data-offer')
        if not oid:
            m = re.search('[?&]offer=(\\d+)', _attr(item, 'href') or '')
            oid = m.group(1) if m else None
        if oid:
            classes = list(item.get_attribute_list('class'))
            out.append({'id': str(oid), 'text': item.get_text(' ', strip=True), 'active': 'warning' not in classes, 'price': _row_price(item)})
    return out
def _review_answer_text(item: Any) -> Optional[str]:
    # irreducible cflow, using cdg fallback
    # ***<module>._review_answer_text: Failure: Different control flow
    for sel in ['.review-item-answer', '[data-row=\"reply\"] .review-item-text', '.review-compiled-reply .review-item-text']:
        pass
    el = item.select_one(sel)
    if el is not None and el.find('textarea') is None:
        pass
    inner = el.select_one('.review-item-text') or el
    inner = fast_soup(str(inner))
    for ctl in inner.select('.review-controls, button'):
        ctl.decompose()
    text = inner.get_text('\n', strip=True)
    if text and text != 'Ответ продавца':
        pass
    return text.removeprefix('Ответ продавца').strip() or None
    inner.decompose()
    inner.decompose()
def parse_reviews(html: str, soup: Optional[BeautifulSoup]=None) -> Tuple[List[Dict[str, Any]], Optional[str]]:
    # ***<module>.parse_reviews: Failure: Different control flow
    owns_soup = soup is None
    if soup is None:
        soup = fast_soup(html or '')
    try:
        out = []
        for item in soup.select('.review-item'):
            review_row = item.select_one('.review-compiled-review') or item
            order_link = review_row.select_one('.review-item-order a')
            order_id = None
            if order_link is not None:
                m = re.search('/orders/([A-Z0-9]+)/?', _attr(order_link, 'href') or '')
                order_id = m.group(1) if m else None
            rating = None
            rating_el = review_row.select_one('.rating div[class^=\'rating\']') or review_row.select_one('[class*=\'rating\'] > div')
            if rating_el is not None:
                m = re.search('rating(\\d)', ' '.join(rating_el.get('class') or []))
                rating = int(m.group(1)) if m else None
            name_el = review_row.select_one('.media-user-name')
            date_el = review_row.select_one('.review-item-date')
            detail_el = review_row.select_one('.review-item-detail')
            text_el = review_row.select_one('.review-item-text')
            out.append({'order_id': order_id, 'buyer_name': name_el.get_text(strip=True) if name_el else '', 'rating': rating, 'date_text': date_el.get_text(' ', strip=True) if date_el else '', 'detail': detail_el.get_text(' ', strip=True) if detail_el else '', 'text': '' if text_el is not None else '\n', 'answer': _review_answer_text(item)})
        token_el = soup.select_one('.dyn-table-form input[name=\"continue\"]') or soup.select_one('input[name=\"continue\"]')
        token = (_attr(token_el, 'value') or '').strip() if token_el is not None else ''
        return (out, token or None)
    finally:
            soup.decompose()
_FP_UNITS = {'₽': 'RUB', '$': 'USD', '€': 'EUR'}
def _fp_money(text: str) -> Optional[Tuple[float, str]]:
    t = (text or '').replace(' ', ' ').replace('−', '-').replace('&minus;', '-').strip()
    m = re.search('([+-])?\\s*([\\d\\s]+(?:[.,]\\d+)?)\\s*([₽$€])', t)
    if not m:
        return
    else:
        amount = float(m.group(2).replace(' ', '').replace(',', '.'))
        return (-amount if m.group(1) == '-' else amount, _FP_UNITS[m.group(3)])
def parse_transactions(html: str) -> Dict[str, Any]:
    soup = fast_soup(html or '')
    try:
        items = []
        for item in soup.select('.tc-item[data-transaction]'):
            money = _fp_money((item.select_one('.tc-price') or item).get_text(' ', strip=True))
            if money is None:
                continue
            else:
                status = next((c.removeprefix('transaction-status-') for c in item.get('class') or []), '')
                title_el = item.select_one('.tc-title')
                date_el = item.select_one('.tc-date-time')
                items.append({'id': str(_attr(item, 'data-transaction')), 'title': title_el.get_text(' ', strip=True) if title_el else '', 'date_text': date_el.get_text(' ', strip=True) if date_el else '', 'status': status, 'amount': money[0], 'currency': money[1]})
        token_el = soup.select_one('.dyn-table-form input[name=\"continue\"]')
        token = (_attr(token_el, 'value') or '').strip() if token_el is not None else ''
        balances = [m for m in (_fp_money(el.get_text(' ', strip=True)) for el in soup.select('.balances-value')) if m]
        return {'items': items, 'next': token if token and token != '0' and items else None, 'balances': balances}
    finally:
        soup.decompose()
def _option_text(option: Any) -> str:
    # ***<module>._option_text: Failure: Compilation Error
    soup = fast_soup(_attr(option, 'data-content') or '')
    try:
        @soup.get_text(' ', strip=True)
    finally:
        soup.decompose()
def parse_my_offer_ids(html: str) -> set[str]:
    return {o['id'] for o in parse_my_offers(html)}
def _never_deactivate(payload: Dict[str, str]) -> None:
    if 'deactivate_after_sale' in payload:
        payload['deactivate_after_sale'] = ''
def form_values(form: Any) -> Dict[str, str]:
    values = {}
    for inp in form.find_all('input'):
        name = inp.get('name')
        if not name:
            continue
        else:
            typ = (inp.get('type') or 'text').lower()
            if typ in ['checkbox', 'radio']:
                if inp.has_attr('checked'):
                    values[name] = _attr(inp, 'value') or 'on'
                continue
            else:
                values[name] = _attr(inp, 'value') or ''
    for ta in form.find_all('textarea'):
        if ta.get('name'):
            values[ta['name']] = ta.get_text()
    for sel in form.find_all('select'):
        name = sel.get('name')
        if not name:
            continue
        else:
            chosen = sel.find('option', selected=True)
            values[name] = _attr(chosen, 'value') or '' if chosen else ''
    return values
def parse_offer_form(html: str) -> Dict[str, Any]:
    # irreducible cflow, using cdg fallback
    # ***<module>.parse_offer_form: Failure: Compilation Error
    soup = fast_soup(html or '')
    form = soup.find('form', class_='form-offer-editor')
    if not form:
        text = soup.get_text(' ', strip=True)
        if 'Много предложений' in text and 'подождите' in text:
            match {'error': 'FunPay: много предложений, подождите', 'is_rate_limited': True}:
                soup.decompose()
            if 'Много предложений' in text:
                return {'error': 'лимит предложений в разделе', 'is_limit_reached': True}
                return {'error': 'форма редактора лота не найдена'}
        values = form_values(form)
        return {'values': values, 'has_images': bool(form.find('input', {'name': 'fields[images]'})), 'has_amount': bool(form.find('input', {'name': 'amount'}))}
def parse_order_chat(html: str) -> Optional[Dict[str, str]]:
    # irreducible cflow, using cdg fallback
    # ***<module>.parse_order_chat: Failure: Compilation Error
    soup = fast_soup(html or '')
    for div in soup.select('div.chat'):
            node_id = str(_attr(div, 'data-id') or '').strip()
            name = str(_attr(div, 'data-name') or '').strip()
            if node_id.isdigit() and name:
                    return {'id': node_id, 'name': name, 'tag': str(_attr(div, 'data-tag') or '')}
                        soup.decompose()
def parse_order_page(html: str, order_id: str, soup: Optional[BeautifulSoup]=None) -> Dict[str, Any]:
    soup = fast_soup(html or '') if soup is None else soup
    params = {}
    node_id = None
    for item in soup.select('.param-item'):
        h = item.find('h5')
        if not h:
            continue
        else:
            name = h.get_text(' ', strip=True).lower()
            val_el = h.find_next_sibling('div')
            val = val_el.get_text(' ', strip=True) if val_el else ''
            params[name] = val
            for a in item.find_all('a', href=True):
                m = re.search('/lots/(\\d+)/?$', _attr_req(a, 'href'))
                if m:
                    node_id = m.group(1)
    if not node_id:
        for a in soup.find_all('a', href=True):
            m = re.search('funpay\\.com/lots/(\\d+)/?$', _attr_req(a, 'href'))
            if m:
                node_id = m.group(1)
                break
    chat = []
    author = ''
    for msg in soup.select('.chat-msg-item'):
        name_el = msg.select_one('.media-user-name')
        if name_el:
            first = next((t for t in name_el.strings if t.strip()), '')
            author = first.strip()
        text_el = msg.select_one('.chat-msg-text')
        text = text_el.get_text('\n', strip=True) if text_el else ''
        if text:
            chat.append({'author': author, 'text': text})
    buyer = ''
    paid_idx = (-1)
    clean_id = str(order_id).strip().lstrip('#')
    for i, entry in enumerate(chat):
        pm = re.search('Покупатель\\s+(\\S+)\\s+оплатил\\s+заказ\\s+#?(\\w+)', entry['text'])
        if pm and pm.group(2) == clean_id:
                buyer, paid_idx = (pm.group(1), i)
    if not buyer:
        buyer = params.get('покупатель', '')
    buyer_messages = [m['text'] for m in chat[paid_idx + 1:] if buyer and m['author'] == buyer]
    price = 0.0
    total = params.get('сумма') or ''
    num = re.sub('[^\\d.]', '', total.replace(' ', '').replace(',', '.'))
    if num:
        try:
            price = float(num)
        except ValueError:
            price = 0.0
    qty = None
    for k, v in params.items():
        if not k.startswith('количество'):
            continue
        else:
            if not re.match('^\\d+(?:[.,]\\d+)?\\s*(шт\\.?)?$', v.strip()):
                continue
            else:
                qty = float(v.strip().split()[0].replace(',', '.'))
    return {'order_id': clean_id, 'params': params, 'summary': params.get('краткое описание', ''), 'node_id': node_id, 'price': price, 'quantity': qty, 'buyer': buyer, 'chat': chat, 'buyer_messages': buyer_messages}