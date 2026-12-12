# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/connectors/funpay_chat_parse.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from __future__ import annotations
import json
import re
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple
from app.connectors import funpay_parsers
from app.connectors.funpay_chat_author import chat_author_element, chat_message_id
from app.connectors.funpay_dates import is_funpay_notice, parse_funpay_date
from app.connectors.funpay_parsers import _attr, _attr_req
def parse_chats_list_html(html: str, base_url: str) -> Tuple[Optional[str], Optional[str], List[Dict[str, Any]]]:
    soup = funpay_parsers.fast_soup(html)
    try:
        return _extract_chats_list(soup, base_url)
    finally:
        soup.decompose()
def _extract_chats_list(soup: Any, base_url: str) -> Tuple[Optional[str], Optional[str], List[Dict[str, Any]]]:
    username = None
    u_elem = soup.select_one('.user-link-name, .user-name')
    if u_elem:
        username = u_elem.get_text(strip=True)
    user_id = None
    u_link = soup.select_one('a.user-link, a[href*=\'/users/\']')
    if u_link and _attr(u_link, 'href'):
            m_uid = re.search('/users/(\\d+)', _attr_req(u_link, 'href'))
            if m_uid:
                user_id = m_uid.group(1)
    chats = []
    for item in soup.select('.contact-item'):
        node_id = None
        href = (_attr(item, 'href') or '') or ''
        m_node = re.search('[?&]node=(\\d+)', href)
        if m_node:
            node_id = m_node.group(1)
        else:
            if 'node=' in href:
                node_id = href.split('node=')[(-1)].split('&')[0]
        if not node_id:
            node_id = _attr(item, 'data-id') or _attr(item, 'data-node')
        if node_id:
            name_elem = item.find('div', class_='media-user-name')
            buyer_name = name_elem.get_text(strip=True) if name_elem else 'Покупатель FunPay'
            avatar_url = None
            avatar_elem = item.find('div', class_='avatar-photo')
            if avatar_elem and _attr(avatar_elem, 'style'):
                    style_str = _attr(avatar_elem, 'style') or ''
                    m = re.search('url\\(([\'\\\"]?)(.*?)\\1\\)', style_str)
                    if m:
                        avatar_url = m.group(2)
                        if avatar_url.startswith('/'):
                            avatar_url = f'{base_url}{avatar_url}'
            msg_elem = item.find('div', class_='contact-item-message')
            last_msg = msg_elem.get_text(strip=True) if msg_elem else ''
            time_elem = item.find('div', class_='contact-item-time')
            time_str = time_elem.get_text(strip=True) if time_elem else ''
            classes = list(item.get_attribute_list('class'))
            if isinstance(classes, str):
                classes = classes.split()
            style_attr = (_attr(item, 'style') or '').lower()
            is_unread = 'unread' in classes or '#f5a623' in style_attr or '245, 166, 35' in style_attr
            chats.append({'node_id': str(node_id), 'buyer_name': buyer_name, 'avatar_url': avatar_url, 'last_message': last_msg, 'time_str': time_str, 'unread': is_unread})
    return (username, user_id, chats)
def _clean_chat_text(body_elem: Any) -> str:
    if not body_elem:
        return ''
    else:
        for br in body_elem.find_all(['br', 'p']):
            br.replace_with('\n')
        raw_text = body_elem.get_text(' ', strip=True)
        content = re.sub('[ \\t]+', ' ', raw_text)
        content = re.sub('\\s+\\.', '.', content)
        content = re.sub('\\s+,', ',', content)
        return re.sub('\\n{3,}', '\n\n', content).strip()
def _extract_attachments(root: Any) -> List[Dict[str, str]]:
    attachments = []
    for img in root.select('img.chat-img, .chat-msg-image, a.chat-img-link img'):
        src = _attr(img, 'src')
        parent_a = img.find_parent('a')
        href = _attr(parent_a, 'href') if parent_a else src
        if src and (not src.startswith('data:')):
                attachments.append({'url': href or src, 'preview': src})
    return attachments
def parse_chat_history_json_items(raw_messages: List[Dict[str, Any]], seller_name: str, my_uid: str) -> List[Dict[str, Any]]:
    # ***<module>.parse_chat_history_json_items: Failure: Different control flow
    if not raw_messages:
        return []
    else:
        parsed_messages = []
        current_date_divider = None
        last_valid_dt = None
        joined = ''.join((f"<fp-msg data-batch=\"{i}\">{m.get('html') or ''}</fp-msg>" for i, m in enumerate(raw_messages)))
        root_soup = funpay_parsers.fast_soup(joined)
        try:
            batches = {_attr(el, 'data-batch'): el for el in root_soup.find_all('fp-msg')}
            for idx, m in enumerate(raw_messages):
                m_id = m.get('id')
                author_id = m.get('author')
                soup = batches.get(str(idx))
                if soup is None:
                    continue
                else:
                    date_divider_elem = soup.select_one('.chat-message-list-date, .chat-date')
                    if date_divider_elem:
                        current_date_divider = date_divider_elem.get_text(strip=True)
                    date_elem = soup.select_one('.chat-msg-date')
                    date_str = None
                    msg_dt = None
                    if date_elem:
                        title = _attr(date_elem, 'title')
                        text = date_elem.get_text(strip=True)
                        date_str = title or text
                        if not title and current_date_divider and text:
                                    date_str = f'{current_date_divider}, {text}'
                        msg_dt = parse_funpay_date(date_str, default_dt=None)
                    if not msg_dt:
                        if last_valid_dt:
                            msg_dt = last_valid_dt + timedelta(seconds=1)
                        else:
                            if current_date_divider:
                                msg_dt = parse_funpay_date(current_date_divider, default_dt=None)
                            else:
                                msg_dt = datetime.now(timezone.utc)
                    if last_valid_dt and msg_dt < last_valid_dt:
                            msg_dt = last_valid_dt + timedelta(seconds=1)
                    last_valid_dt = msg_dt
                    attachments = _extract_attachments(soup)
                    body_elem = soup.select_one('.chat-msg-text') or soup.select_one('.alert') or soup.select_one('.chat-msg-body')
                    content = _clean_chat_text(body_elem)
                    if not content and attachments:
                            content = '[Изображение]'
                    if content or attachments:
                        author_elem = soup.select_one('.media-user-name')
                        raw_author = 'Покупатель'
                        if author_elem:
                            link = author_elem.select_one('.chat-msg-author-link')
                            raw_author = link.get_text(strip=True) if link else author_elem.get_text(strip=True)
                            if date_elem and date_elem.get_text(strip=True) in raw_author:
                                    raw_author = raw_author.replace(date_elem.get_text(strip=True), '').strip()
                        a_low = raw_author.lower()
                        is_sys = is_funpay_notice(author_id, raw_author, content)
                        if is_sys:
                            sender_type, sender_name = ('system', 'FunPay')
                        else:
                            if my_uid and str(author_id) == my_uid or (seller_name and a_low == seller_name):
                                sender_type, sender_name = ('seller', 'Вы')
                            else:
                                sender_type, sender_name = ('buyer', raw_author)
                        m_order = re.search('#([A-Z0-9]{8})\\b', content)
                        parsed_messages.append({'external_message_id': f'fp_{m_id}' if m_id else None, 'sender_type': sender_type, 'sender_name': sender_name, 'author_id': str(author_id) if author_id else None, 'content': content, 'date_str': date_str, 'created_at': msg_dt, 'order_snippet': json.dumps(attachments) if attachments else None, 'attachments': attachments})
        finally:
            root_soup.decompose()
        return parsed_messages
def parse_chat_history_html(html: str, seller_name: str) -> List[Dict[str, Any]]:
    soup = funpay_parsers.fast_soup(html)
    try:
        return _extract_chat_history_html(soup, seller_name)
    finally:
        soup.decompose()
def _extract_chat_history_html(soup: Any, seller_name: str) -> List[Dict[str, Any]]:
    parsed_messages = []
    last_valid_dt = None
    for msg_div in soup.select('.chat-message'):
        date_elem = msg_div.select_one('.chat-msg-date')
        msg_dt = None
        date_str = None
        if date_elem:
            date_str = _attr(date_elem, 'title') or date_elem.get_text(strip=True)
            msg_dt = parse_funpay_date(date_str, default_dt=None)
        if not msg_dt:
            msg_dt = last_valid_dt + timedelta(seconds=1) if last_valid_dt else datetime.now(timezone.utc)
        if last_valid_dt and msg_dt < last_valid_dt:
                msg_dt = last_valid_dt + timedelta(seconds=1)
        last_valid_dt = msg_dt
        m_id = chat_message_id(msg_div)
        attachments = _extract_attachments(msg_div)
        body_elem = msg_div.select_one('.chat-msg-text, .alert') or msg_div.select_one('.chat-msg-body')
        content = _clean_chat_text(body_elem)
        if not content and attachments:
                content = '[Изображение]'
        if content or attachments:
            system_alert = msg_div.select_one('.alert')
            author_elem = chat_author_element(msg_div)
            if author_elem is not None or m_id:
                raw_author = 'Покупатель'
                if author_elem:
                    author_link = author_elem.select_one('.chat-msg-author-link')
                    raw_author = author_link.get_text(strip=True) if author_link else author_elem.get_text(strip=True)
                    if date_elem and date_elem.get_text(strip=True) in raw_author:
                            raw_author = raw_author.replace(date_elem.get_text(strip=True), '').strip()
                a_low = raw_author.lower()
                link_author = author_elem.select_one('a[href*=\'/users/\']') if author_elem else None
                is_sys = bool(system_alert and 'оповещение' in system_alert.get_text(strip=True).lower()) or is_funpay_notice('user' if link_author else None, raw_author, content)
                if is_sys:
                    sender_type, sender_name = ('system', 'FunPay')
                else:
                    if seller_name and a_low == seller_name:
                        sender_type, sender_name = ('seller', 'Вы')
                    else:
                        sender_type, sender_name = ('buyer', raw_author)
                m_order = re.search('#([A-Z0-9]{8})\\b', content)
                parsed_messages.append({'external_message_id': f'fp_{m_id}' if m_id else None, 'sender_type': sender_type, 'sender_name': sender_name, 'content': content, 'date_str': date_str, 'created_at': msg_dt, 'order_snippet': m_order.group(1) if m_order else None, 'attachments': json.dumps(attachments) if attachments else None})
    return parsed_messages
def parse_chat_page_meta_html(html: str) -> Tuple[Optional[str], Optional[str], Dict[str, Any]]:
    soup = funpay_parsers.fast_soup(html)
    try:
        chat_div = soup.find('div', class_='chat')
        node_name = _attr(chat_div, 'data-name') if chat_div else None
        node_tag = _attr(chat_div, 'data-tag') if chat_div else None
        app_data = {}
        body = soup.find('body')
        if body and _attr(body, 'data-app-data'):
                app_data = json.loads(_attr(body, 'data-app-data') or '{}')
        return (node_name, node_tag, app_data)
    finally:
        soup.decompose()
def parse_buyer_looking_html(markup: str) -> Optional[Dict[str, str]]:
    # irreducible cflow, using cdg fallback
    # ***<module>.parse_buyer_looking_html: Failure: Compilation Error
    soup = funpay_parsers.fast_soup(markup)
    link = soup.find('a', href=True)
    if link and link.get_text(strip=True):
        return {'title': link.get_text(' ', strip=True), 'url': _attr_req(link, 'href')}
            soup.decompose()