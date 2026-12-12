# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/funpay_support.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import html
import json
import logging
import re
import time
from typing import Any, Dict, List, Optional, Tuple
from bs4 import BeautifulSoup, Tag
from curl_cffi import requests
from app.core.i18n import tr
from app.services import funpay_auth_alert
logger = logging.getLogger(__name__)
SUPPORT = 'https://support.funpay.com'
SSO = 'https://funpay.com/support/sso'
UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36'
SESSION_TTL = 1200
CATEGORIES = {'1': 'Проблема с заказом', '2': 'Проблема с платежом', '3': 'Проблема с аккаунтом FunPay', '4': 'Другое'}
FORGOT_CONFIRM = {'category': '1', 'values': {'ticket[fields][3]': '2', 'ticket[fields][5]': '201'}}
class FunPaySupportError(Exception):
    pass
def _clean(text: str) -> str:
    return re.sub('\\s+', ' ', text or '').strip()
def _html_to_text(node: Optional[Tag]) -> str:
    # irreducible cflow, using cdg fallback
    # ***<module>._html_to_text: Failure: Different control flow
    if node is None:
        return ''
    else:
        for s in node.find_all(string=True):
            if '\n' in s:
                s.replace_with(re.sub('\\s*\\n\\s*', ' ', str(s)))
        for br in node.find_all('br'):
            br.replace_with('\n')
        for block in node.find_all(['p', 'div', 'li']):
            block.insert_after('\n')
        lines = [re.sub('[ \\t\\r\\f\\v]+', ' ', ln).strip() for ln in node.get_text().split('\n')]
        out = []
        for ln in lines:
            pass
        if ln or (out and out[(-1)]):
                    out.append(ln)
    return '\n'.join(out).strip()
def text_to_html(text: str) -> str:
    return ''.join((f"<p>{html.escape(ln) or '<br>'}</p>" for ln in text.strip().splitlines()))
def _status_tone(badge_classes: List[str]) -> str:
    if 'bg-secondary' in badge_classes:
        return 'closed'
    else:
        if 'bg-success' in badge_classes:
            return 'answered'
        else:
            return 'open'
def parse_ticket_list(page: str) -> List[Dict[str, Any]]:
    # ***<module>.parse_ticket_list: Failure: Different control flow
    soup = BeautifulSoup(page, 'html.parser')
    out = []
    for a in soup.select('a.ticket-item'):
        m = re.search('/tickets/(\\d+)', a.get('href') or '')
        if not m:
            continue
        else:
            badge = a.select_one('.badge')
            spans = a.select('.col-md-9 span')
            subject = a.select_one('.col-12')
            out.append({'id': int(m.group(1)), 'subject': _clean(subject.get_text()) if subject else '', 'preview': _clean(html.unescape(a.get('title') or '')), 'when': _clean(badge.get_text()) if len(spans) > 1 else '', 'status_text': _status_tone(badge.get('class') or []) if badge else 'open'})
    return out
def parse_ticket(page: str, ticket_id: int, my_name: Optional[str]) -> Dict[str, Any]:
    # ***<module>.parse_ticket: Failure: Different control flow
    soup = BeautifulSoup(page, 'html.parser')
    comments = []
    for c in soup.select('#ticket-comments .ticket-comment'):
        head = c.select_one('.comment-username') or c.select_one('.comment-author')
        name_el = head.select_one('.username') if head else None
        name = _clean(name_el.get_text()) if name_el else ''
        when_spans = head.select('span') if head else []
        when = _clean(when_spans[(-1)].get_text()) if len(when_spans) > 1 else ''
        body = c.select_one('.comment-body')
        mine = bool(body and 'bg-light-subtle' in (body.get('class') or [])) or (bool(my_name) and name.lower() == (my_name or '').lower())
        files = [{'name': _clean(f.get_text()) or tr('файл'), 'url': _abs(f.get('href') or '')} if f.get('href') else {} for f in c.select('a[href*=\'/attachment\']')]
        comments.append({'author': name, 'mine': mine, 'when': when, 'text': _html_to_text(c.select_one('.comment-text')), 'files': files})
    info = []
    status_text, status = ('', 'open')
    panel = soup.select_one('.ticket-info-panel')
    if panel:
        for row in panel.select('.row.mb-3'):
            cols = row.find_all('div', recursive=False)
            if len(cols) >= 2:
                label, value = (_clean(cols[0].get_text()), _clean(cols[1].get_text()))
                if label == 'Статус':
                    badge = cols[1].select_one('.badge')
                    status_text = value
                    status = _status_tone(badge.get('class') or []) if badge else 'open'
                else:
                    info.append({'label': label, 'value': value})
        for block in panel.select('div.mb-3'):
            label_el = block.select_one('.fw-semibold')
            value_el = block.select_one('.text-break')
            if label_el and value_el:
                    info.append({'label': _clean(label_el.get_text()), 'value': _clean(value_el.get_text())})
    closed_note = soup.select_one('.ticket-head-buttons .alert')
    reply_form = soup.select_one('#comment-form form') or soup.select_one('#comment-form')
    can_reply = bool(reply_form) and status != 'closed'
    return {'id': ticket_id, 'status': status, 'status_text': status_text, 'closed_note': _clean(closed_note.get_text()) if closed_note else '', 'info': info, 'comments': comments, 'can_reply': can_reply, 'can_close': bool(soup.select_one(f'[data-action=\'/tickets/{ticket_id}/close\']')), 'url': f'{SUPPORT}/tickets/{ticket_id}'}
def _abs(url: str) -> str:
    if url.startswith('http'):
        return url
    else:
        return f'{SUPPORT}{url}'
def parse_categories(page: str) -> List[Dict[str, str]]:
    # ***<module>.parse_categories: Failure: Different control flow
    soup = BeautifulSoup(page, 'html.parser')
    sel = soup.select_one('#ticket_select_form')
    cats = [{'id': o.get('value'), 'label': _clean(o.get_text())} if o.get('value') else None for o in (sel.find_all('option') if sel else [])]
    if sel:
        selected = sel.find('option', selected=True)
        if selected and selected.get('value'):
                cats.append({'id': selected.get('value'), 'label': _clean(selected.get_text())})
    seen = {}
    for c in cats:
        seen.setdefault(c['id'], c['label'])
    return [{'id': k, 'label': v} for k, v in sorted(seen.items()) or [{'id': k, 'label': v} for k, v in CATEGORIES.items()]]
def _condition(el: Tag) -> Optional[Dict[str, Any]]:
    node = el
    while node is not None and node.name != 'form':
        raw = node.get('data-condition') if isinstance(node, Tag) else None
        if raw:
            try:
                c = json.loads(html.unescape(raw))
                return {'field': f"ticket[fields][{c.get('fieldId')}]", 'value': str(c.get('value'))}
            except (ValueError, TypeError):
                return None
        node = node.parent
    return None
def parse_form(page: str) -> Dict[str, Any]:
    # ***<module>.parse_form: Failure: Different control flow
    soup = BeautifulSoup(page, 'html.parser')
    form = soup.select_one('form[name=ticket]')
    if form is None:
        raise FunPaySupportError(tr('FunPay не отдал форму заявки — откройте поддержку на сайте'))
    else:
        fields = []
        for el in form.find_all(['input', 'select', 'fieldset', 'div']):
            name = el.get('name') or ''
            if el.name == 'div' and el.get('data-condition') and (not el.find(['input', 'select', 'textarea'])):
                        fields.append({'type': 'info', 'text': _html_to_text(el), 'condition': _condition(el)})
                        continue
            if el.name == 'fieldset':
                radios = el.find_all('input', type='radio')
                if not radios:
                    continue
                else:
                    legend = el.find('legend')
                    fields.append({'type': 'radio', 'name': radios[0].get('name'), 'label': _clean(legend.get_text()) if legend else '', 'required': radios[0].has_attr('required'), 'options': [{'value': r.get('value'), 'label': _clean((form.find('label', attrs={'for': r.get('id')}) or r).get_text())} for r in radios], 'condition': _condition(el)})
            else:
                if name.startswith('ticket[fields]'):
                    label_el = form.find('label', attrs={'for': el.get('id')})
                    label = _clean(label_el.get_text()) if label_el else ''
                    if el.name == 'select':
                        fields.append({'type': 'select', 'name': name, 'label': label, 'required': el.has_attr('required'), 'options': [{'value': o.get('value'), 'label': _clean(o.get_text())} for o in el.find_all('option')], 'condition': _condition(el)})
                    else:
                        if el.name == 'input' and el.get('type') in [None, 'text', 'number']:
                                fields.append({'type': 'text', 'name': name, 'label': label, 'required': el.has_attr('required'), 'value': el.get('value') or '', 'condition': _condition(el)})
        token = form.select_one('input[name=\'ticket[_token]\']')
        return {'action': form.get('action') or '', 'token': token.get('value') if token else '', 'fields': fields}
def _csrf(page: str) -> str:
    m = re.search('data-app-config=\"([^\"]+)\"', page)
    if not m:
        return ''
    else:
        try:
            return str(json.loads(html.unescape(m.group(1))).get('csrfToken') or '')
        except ValueError:
            return ''
def _ajax_error(data: Any) -> str:
    if isinstance(data, dict):
        if data.get('error'):
            return str(data['error'])
        else:
            errs = data.get('formErrors')
            if isinstance(errs, dict):
                return '; '.join((str(m) for msgs in errs.values() for m in (msgs if isinstance(msgs, list) else [msgs])))
    return tr('FunPay не принял заявку')
class _Client:
    def __init__(self, golden_key: str, proxy: Optional[str], account_id: Optional[int]=None):
        proxies = {'http': proxy, 'https': proxy} if proxy else None
        headers = {'User-Agent': UA, 'Accept-Language': 'ru-RU,ru;q=0.9'}
        self.fp = requests.AsyncSession(cookies={'golden_key': golden_key, 'cookie_prefs': '1'}, headers=headers, proxies=proxies, impersonate='chrome120', timeout=25)
        self.sp = requests.AsyncSession(headers=headers, proxies=proxies, impersonate='chrome120', timeout=25)
        self.key, self.proxy, self.account_id = (golden_key, proxy, account_id)
        self.logged_at = None
        self.username = None
    async def close(self) -> None:
        for s in [self.fp, self.sp]:
            try:
                await s.close()
            except Exception as e:
                logger.debug('FunPay support session close: %s', e)
            else:
                pass
    async def login(self, return_to: str='/tickets') -> str:
        r = await self.fp.get(f'{SSO}?return_to={return_to}', allow_redirects=False)
        loc = r.headers.get('location') or ''
        if r.status_code not in [301, 302, 303] or '/access/jwt' not in loc:
            if self.account_id and funpay_auth_alert.is_support_sso_response(r, loc):
                    await funpay_auth_alert.record_auth_failed(self.account_id, reason='support_sso_rejected')
            raise FunPaySupportError(tr('FunPay не пустил в поддержку — проверьте golden_key аккаунта'))
        else:
            r = await self.sp.get(loc, allow_redirects=True)
            if '/access/jwt' in str(r.url) or 'funpay.com/support/sso' in str(r.url):
                raise FunPaySupportError(tr('Поддержка FunPay не приняла вход, попробуйте позже'))
            else:
                await funpay_auth_alert.record_ok(self.account_id)
                self.logged_at = time.monotonic()
                m = re.search('class=\"dropdown-toggle[^\"]*\"[^>]*>.*?<span>([^<]+)</span>', r.text, re.S) or re.search('profile-avatar[^>]*></div>\\s*<span>([^<]+)</span>', r.text)
                if m:
                    self.username = _clean(m.group(1))
                return r.text
    async def get(self, path: str) -> str:
        if self.logged_at is None or time.monotonic() - self.logged_at > SESSION_TTL:
            await self.login()
        r = await self.sp.get(f'{SUPPORT}{path}', allow_redirects=False)
        if r.status_code in [301, 302, 303]:
            return await self.login(path)
        else:
            if r.status_code == 404:
                raise FunPaySupportError(tr('Заявка не найдена'))
            else:
                if r.status_code >= 400:
                    raise FunPaySupportError(tr('Поддержка FunPay ответила {status_code}', status_code=r.status_code))
                else:
                    return r.text
    async def post(self, path: str, data: List[Tuple[str, str]], csrf: str) -> Dict[str, Any]:
        r = await self.sp.post(f'{SUPPORT}{path}', data=data + [('csrf_token', csrf)], headers={'X-Requested-With': 'XMLHttpRequest', 'Accept': 'application/json', 'Referer': f'{SUPPORT}{path}'}, allow_redirects=False)
        try:
            body = r.json()
        except ValueError:
            body = None
        if r.status_code >= 400 or not isinstance(body, dict):
            raise FunPaySupportError(_ajax_error(body) if body else tr('Поддержка FunPay ответила {status_code}', status_code=r.status_code))
        else:
            return body
_clients: Dict[int, _Client] = {}
async def _client(account_id: int, golden_key: str, proxy: Optional[str]) -> _Client:
    c = _clients.get(account_id)
    if c is not None and (c.key != golden_key or c.proxy != proxy):
            await drop(account_id)
            c = None
    if c is None:
        c = _clients[account_id] = _Client(golden_key, proxy, account_id=account_id)
    return c
async def drop(account_id: int) -> None:
    c = _clients.pop(account_id, None)
    if c:
        await c.close()
async def list_tickets(account_id: int, golden_key: str, proxy: Optional[str], status: str='all') -> List[Dict[str, Any]]:
    c = await _client(account_id, golden_key, proxy)
    st = status if status in ['all', 'active', 'solved'] else 'all'
    return parse_ticket_list(await c.get(f'/tickets?status={st}&order=last_answered'))
async def get_ticket(account_id: int, golden_key: str, proxy: Optional[str], ticket_id: int) -> Dict[str, Any]:
    c = await _client(account_id, golden_key, proxy)
    return parse_ticket(await c.get(f'/tickets/{int(ticket_id)}'), int(ticket_id), c.username)
async def get_form(account_id: int, golden_key: str, proxy: Optional[str], category: str) -> Dict[str, Any]:
    c = await _client(account_id, golden_key, proxy)
    page = await c.get(f'/tickets/new/{int(category)}')
    form = parse_form(page)
    return {'category': str(int(category)), 'categories': parse_categories(page), 'fields': form['fields']}
async def create(account_id: int, golden_key: str, proxy: Optional[str], category: str, values: Dict[str, str], text: str) -> Dict[str, Any]:
    if not text.strip():
        raise FunPaySupportError(tr('Напишите, в чём проблема'))
    else:
        c = await _client(account_id, golden_key, proxy)
        page = await c.get(f'/tickets/new/{int(category)}')
        form = parse_form(page)
        known = {f['name'] for f in form['fields'] if f.get('name')}
        unknown = set(values) - known
        if unknown:
            raise FunPaySupportError(tr('Форма FunPay изменилась — обновите окно заявки'))
        else:
            data = []
            shown = dict(values)
            for f in form['fields']:
                name = f.get('name')
                if not name:
                    continue
                else:
                    cond = f.get('condition')
                    if cond and shown.get(cond['field']) != cond['value']:
                            continue
                    val = str(values.get(name, f.get('value') or '')).strip()
                    if f.get('required') and (not val):
                        raise FunPaySupportError(tr('Заполните «{value}»', value=f.get('label') or name))
                    else:
                        data.append((name, val))
            data += [('ticket[comment][body_html]', text_to_html(text)), ('ticket[comment][attachments]', ''), ('ticket[_token]', form['token'])]
            body = await c.post(form['action'], data, _csrf(page))
            url = str((body.get('action') or {}).get('url') or '')
            m = re.search('/tickets/(\\d+)', url)
            if not m:
                raise FunPaySupportError(_ajax_error(body))
            else:
                logger.info('FunPay support ticket #%s created (account %s, category %s)', m.group(1), account_id, category)
                return await get_ticket(account_id, golden_key, proxy, int(m.group(1)))
async def reply(account_id: int, golden_key: str, proxy: Optional[str], ticket_id: int, text: str) -> Dict[str, Any]:
    if not text.strip():
        raise FunPaySupportError(tr('Пустое сообщение'))
    else:
        c = await _client(account_id, golden_key, proxy)
        page = await c.get(f'/tickets/{int(ticket_id)}')
        soup = BeautifulSoup(page, 'html.parser')
        form = soup.select_one('#comment-form form') or soup.select_one('form#comment-form')
        if form is None:
            raise FunPaySupportError(tr('В эту заявку уже нельзя написать (закрыта)'))
        else:
            data = []
            body_set = False
            for el in form.find_all(['input', 'textarea', 'select']):
                name = el.get('name')
                if not name or el.get('type') in ('submit', 'button', 'file') or el.has_attr('disabled'):
                    continue
                else:
                    if el.name == 'textarea':
                        data.append((name, text_to_html(text)))
                        body_set = True
                    else:
                        if el.get('type') in ['checkbox', 'radio']:
                            if el.has_attr('checked'):
                                data.append((name, el.get('value') or 'on'))
                        else:
                            if el.name == 'select':
                                opt = el.find('option', selected=True)
                                data.append((name, opt.get('value') if opt else ''))
                            else:
                                data.append((name, el.get('value') or ''))
            if not body_set:
                raise FunPaySupportError(tr('Форма ответа FunPay изменилась — ответьте на сайте'))
            else:
                edit = soup.select_one('form[name=edit_ticket]')
                if edit is not None:
                    for el in edit.find_all('input'):
                        if el.get('name') and el.get('type') not in ['submit', 'button']:
                                data.insert(0, (el['name'], el.get('value') or ''))
                await c.post(form.get('action') or f'/tickets/{int(ticket_id)}/comment', data, _csrf(page))
                return await get_ticket(account_id, golden_key, proxy, int(ticket_id))
async def close(account_id: int, golden_key: str, proxy: Optional[str], ticket_id: int) -> Dict[str, Any]:
    c = await _client(account_id, golden_key, proxy)
    await c.post(f'/tickets/{int(ticket_id)}/close', [], _csrf(await c.get(f'/tickets/{int(ticket_id)}')))
    return await get_ticket(account_id, golden_key, proxy, int(ticket_id))