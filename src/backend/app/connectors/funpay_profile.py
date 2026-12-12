# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/connectors/funpay_profile.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import json
import re
from typing import Any, Dict, Optional
from app.connectors.funpay_parsers import _attr, _attr_req, fast_soup
_AVATAR_URL = re.compile('url\\(([\'\\\"]?)(.*?)\\1\\)')
def _avatar(elem: Any) -> Optional[str]:
    if elem is None:
        return
    else:
        if elem.name == 'img':
            return _attr(elem, 'src')
        else:
            m = _AVATAR_URL.search(_attr(elem, 'style') or '')
            return m.group(2) if m else None
def parse_home(html: str) -> Dict[str, Any]:
    soup = fast_soup(html)
    out = {}
    body = soup.find('body')
    if body and _attr(body, 'data-app-data'):
            try:
                app_data = json.loads(_attr_req(body, 'data-app-data'))
                out['app_user_id'] = str(app_data.get('userId'))
                out['app_csrf'] = app_data.get('csrf-token')
            except (ValueError, TypeError, AttributeError):
                pass
    user_link = soup.find('a', class_='user-link-name') or soup.find('div', class_='user-link-name')
    if user_link:
        out['link_name'] = user_link.text.strip()
        out['link_href'] = _attr(user_link, 'href') or ''
    csrf_tag = soup.find('meta', {'name': 'csrf-token'})
    if csrf_tag:
        out['meta_csrf'] = _attr(csrf_tag, 'content')
    balance_elem = soup.find('span', class_='badge-balance') or soup.select_one('.badge-balance')
    if balance_elem:
        raw = balance_elem.text.strip()
        if '$' in raw or 'USD' in raw:
            out['currency'] = 'USD'
        else:
            if '€' in raw or 'EUR' in raw:
                out['currency'] = 'EUR'
            else:
                out['currency'] = 'RUB'
        num = re.search('[\\d\\s\\.,]+', raw)
        if num:
            try:
                out['balance'] = float(num.group().replace(' ', '').replace(',', '.'))
            except ValueError:
                out['balance'] = 0.0
    sales_badge = soup.find('span', class_='badge-trade') or soup.select_one('.badge-trade')
    if sales_badge:
        try:
            out['active_sales_count'] = int(re.sub('\\D', '', sales_badge.text))
        except ValueError:
            out['active_sales_count'] = 0
    header_av = soup.select_one('.user-link-photo') or soup.select_one('.avatar-photo')
    if header_av is not None and (header_av.name == 'img' or _avatar(header_av)):
            out['avatar_url'] = _avatar(header_av)
    soup.decompose()
    return out
def parse_public_profile(html: str) -> Dict[str, Optional[str]]:
    soup = fast_soup(html)
    out = {}
    name = soup.select_one('.mr4') or soup.select_one('.media-user-name') or soup.select_one('.user-link-name')
    if name and name.text.strip():
            out['username'] = name.text.strip()
    av = soup.select_one('.avatar-photo') or soup.select_one('.user-link-photo') or soup.select_one('.user-avatar')
    if av:
        avatar = _avatar(av)
        if avatar:
            out['avatar_url'] = avatar
    soup.decompose()
    return out