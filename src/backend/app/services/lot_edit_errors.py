# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/lot_edit_errors.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import json
import re
from typing import Any, List
from app.core.i18n import tr, tr_key
from app.services.ggsel_refusals import BELOW_MIN_MARK, PARENT_CATEGORY_MARK
MAX_LEN = 300
BELOW_MIN_HELP = tr_key('GGSel не принимает цену ниже минимальной для категории лота. Повысьте цену и сохраните ещё раз')
PARENT_CATEGORY_HELP = tr_key('GGSel разбил категорию лота на подкатегории, пока лот не перенесён в подкатегорию, изменения не сохраняются. Перенесите лот в подкатегорию на GGSel')
_KNOWN = ((BELOW_MIN_MARK, BELOW_MIN_HELP), (PARENT_CATEGORY_MARK, PARENT_CATEGORY_HELP))
_SECRET_PATTERNS = ((re.compile('(?i)\\bbearer\\s+[\\w.~+/=-]+'), 'Bearer ***'), (re.compile('(?i)([\"\\\']?(?:set-cookie|cookie)[\"\\\']?\\s*:\\s*)(?:\"[^\"]*\"|\\\'[^\\\']*\\\'|[^\\r\\n]+)'), '\\1***'), (re.compile('(?i)([\"\\\']?authorization[\"\\\']?\\s*:\\s*)(?:\"[^\"]*\"|\\\'[^\\\']*\\\'|[^\\r\\n,}\\]]+)'), '\\1***'), (re.compile('(?i)(golden_key|x-api-key|api[_-]?key|apikey|token|access_token|password|passwd|secret|sign|cookie|phpsessid)(\\s*[=:]\\s*|[\\\"\']\\s*:\\s*[\\\"\'])[^\\s&;,\\\"\'}]+'), '\\1\\2***'), (re.compile('([?&][^=&\\s\\\"\'<>]+=)[^&\\s\\\"\'<>]+'), '\\1***'), (re.compile('(?i)\\b([a-z][a-z0-9+.-]*://)[^\\s/@:]+:[^\\s/@]*@'), '\\1***@'))
_HTML_RE = re.compile('(?i)(<!doctype|<html|<head|<body|</?(?:div|p|h[1-6]|title|script|style|span|center|meta|link|b|pre|br|hr|table|tr|td)\\b)')
def _descriptions(raw: str) -> List[str]:
    start = raw.find('{')
    if start < 0:
        return []
    else:
        try:
            data = json.loads(raw[start:])
        except ValueError:
            return []
        found = []
        def walk(node: Any) -> None:
            if isinstance(node, dict):
                for key in ['description', 'message', 'error', 'retdesc']:
                    if isinstance(node.get(key), str) and node[key].strip():
                            found.append(node[key].strip())
                for value in node.values():
                    if isinstance(value, (dict, list)):
                        walk(value)
            else:
                if isinstance(node, list):
                    for item in node:
                        walk(item)
        walk(data)
        return list(dict.fromkeys(found))
def scrub(text: str) -> str:
    for pattern, repl in _SECRET_PATTERNS:
        text = pattern.sub(repl, text)
    return text
def _html_summary(raw: str) -> str:
    m = re.match('^\\[(\\d{3})\\]', raw) or re.search('(?i)<title[^>]*>[^<]*\\b([45]\\d{2})\\b', raw) or re.search('(?i)\\bHTTP[/\\s\\d.]+\\b([45]\\d{2})\\b', raw)
    if m:
        return tr('площадка ответила {code}', code=m.group(1))
    else:
        return tr('площадка вернула страницу ошибки')
def explain_lot_error(raw: object) -> str:
    text = str(raw or '').strip()
    if not text or text == 'None':
        return ''
    else:
        for mark, help_text in _KNOWN:
            if mark in text:
                return tr(help_text)
        parts = _descriptions(text)
        joined = '; '.join(parts) if parts else text
        if _HTML_RE.search(joined):
            return _html_summary(text)
        else:
            cleaned = ' '.join(scrub(joined).split())
            if len(cleaned) <= MAX_LEN:
                return cleaned
            else:
                return cleaned[:MAX_LEN - 1].rstrip() + '…'
def ggsel_refusal(client: Any) -> str:
    return explain_lot_error(getattr(client, 'last_patch_error', '')) or tr('GGSel не принял изменения лота')
def refusal_detail(error: object) -> str:
    return tr('Площадка не приняла изменения лота: {error}', error=explain_lot_error(error) or tr('нет ответа'))
async def plati_edit_base(client: Any, product_id: int, payload: dict) -> bool:
    request = getattr(client, '_request', None)
    if request is None:
        return bool(await client.edit_base(product_id, payload))
    else:
        res = await request('POST', f'/product/edit/base/{int(product_id)}', json=payload)
        ok = bool(client._ok(res))
        if ok or res is None:
            client.last_error = ''
            return ok
        else:
            client.last_error = f'[{res.status_code}] {res.text[:2000]}'
            return ok