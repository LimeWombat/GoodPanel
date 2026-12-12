# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/core/http_tape.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from __future__ import annotations
import contextlib
import gzip
import json
import re
from collections import defaultdict, deque
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Deque, Dict, Iterator, List, Optional
from urllib.parse import urlsplit
import httpx
try:
    from curl_cffi import requests as curl_requests
except ImportError:
    curl_requests = None
MAX_BODY = 600000
class TapeMiss(AssertionError):
    pass
@dataclass
class Tape:
    entries: List[Dict[str, Any]] = field(default_factory=list)
def _key(method: str, url: str) -> str:
    parts = urlsplit(str(url))
    return f'{method.upper()} {parts.netloc}{parts.path}'
_SECRET_QUERY = re.compile('(?i)([?&](?:token|api_key|apikey|key|sign|signature|golden_key)=)[^&#\\s\\\"\']+')
_SCRUB = [(re.compile('[\\w.+-]+@[\\w-]+\\.[\\w.-]+'), 'buyer@example.com'), (re.compile('(?<!\\d)\\+?[78][\\s(-]*9\\d{2}[\\s)-]*\\d{3}[\\s-]*\\d{2}[\\s-]*\\d{2}(?!\\d)'), '+70000000000'), (re.compile('(?i)(\"(?:token|access_token|refresh_token|api_key|golden_key|csrf[-_]token|password)\"\\s*:\\s*\")[^\"]*'), '\\1***'), (re.compile('(?i)(data-app-data=\"[^\"]*?csrf-token&quot;:&quot;)[^&]*'), '\\1***'), (re.compile('(?i)(name=\"csrf_token\"\\s+value=\")[^\"]*'), '\\1***'), (re.compile('(?i)(golden_key|PHPSESSID)=[^;\\s\\\"\']+'), '\\1=***')]
def scrub(text: str) -> str:
    text = _SECRET_QUERY.sub('\\1***', text)
    for pattern, repl in _SCRUB:
        text = pattern.sub(repl, text)
    return text
def _entry(method: str, url: str, status: int, content_type: str, body: str) -> Dict[str, Any]:
    return {'key': _key(method, url), 'url': scrub(str(url)), 'status': status, 'content_type': content_type, 'body': body[:MAX_BODY]}
@contextlib.contextmanager
def record() -> Iterator[Tape]:
    tape = Tape()
    orig_send = httpx.AsyncClient.send
    async def send(self: httpx.AsyncClient, request: httpx.Request, *args: Any, **kwargs: Any) -> httpx.Response:
        response = await orig_send(self, request, *args, **kwargs)
        await response.aread()
        tape.entries.append(_entry(request.method, str(request.url), response.status_code, response.headers.get('content-type', ''), response.text))
        return response
    patches = [(httpx.AsyncClient, 'send', send)]
    if curl_requests is not None:
        orig_request = curl_requests.AsyncSession.request
        async def request(self: Any, method: str, url: str, *args: Any, **kwargs: Any) -> Any:
            response = await orig_request(self, method, url, *args, **kwargs)
            tape.entries.append(_entry(method, url, response.status_code, response.headers.get('content-type', ''), response.text))
            return response
        patches.append((curl_requests.AsyncSession, 'request', request))
    with _patched(patches):
        yield tape
class _CurlLikeResponse:
    def __init__(self, entry: Dict[str, Any], url: str) -> None:
        self.status_code = int(entry['status'])
        self.text = entry['body']
        self.content = self.text.encode('utf-8')
        self.headers = {'content-type': entry.get('content_type', '')}
        self.url = url
        self.cookies = {}
        self.ok = 200 <= self.status_code < 400
    def json(self) -> Any:
        return json.loads(self.text)
    def raise_for_status(self) -> None:
        if not self.ok:
            raise RuntimeError(f'HTTP {self.status_code}')
REUSABLE = ('/apilogin',)
@contextlib.contextmanager
def replay(tape: Tape) -> Iterator[Tape]:
    queues = defaultdict(deque)
    for entry in tape.entries:
        queues[entry['key']].append(entry)
    last = {}
    reusable = {e['key'] for e in tape.entries if e['key'].endswith(REUSABLE)}
    def take(method: str, url: str) -> Dict[str, Any]:
        key = _key(method, url)
        if not queues.get(key):
            if key in reusable:
                return last.get(key) or next((e for e in tape.entries if e['key'] == key))
            else:
                raise TapeMiss(f'not on the tape: {key}')
        else:
            last[key] = queues[key].popleft()
            return last[key]
    async def send(self: httpx.AsyncClient, request: httpx.Request, *args: Any, **kwargs: Any) -> httpx.Response:
        entry = take(request.method, str(request.url))
        return httpx.Response(entry['status'], content=entry['body'].encode('utf-8'), headers={'content-type': entry.get('content_type') or 'text/plain'}, request=request)
    patches = [(httpx.AsyncClient, 'send', send)]
    if curl_requests is not None:
        async def request(self: Any, method: str, url: str, *args: Any, **kwargs: Any) -> Any:
            return _CurlLikeResponse(take(method, url), url)
        patches.append((curl_requests.AsyncSession, 'request', request))
    with _patched(patches):
        yield tape
@contextlib.contextmanager
def _patched(patches: List[tuple[Any, str, Any]]) -> Iterator[None]:
    saved = [(owner, name, getattr(owner, name)) for owner, name, _ in patches]
    for owner, name, new in patches:
        setattr(owner, name, new)
    try:
        yield
    finally:
        for owner, name, old in saved:
            setattr(owner, name, old)
def save(tape: Tape, path: Path, meta: Optional[Dict[str, Any]]=None) -> None:
    data = {'meta': meta or {}, 'entries': [{**e, 'body': scrub(e['body'])} for e in tape.entries]}
    path.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(path, 'wt', encoding='utf-8') as fh:
        json.dump(data, fh, ensure_ascii=False, indent=0)
def load(path: Path) -> Tape:
    with gzip.open(path, 'rt', encoding='utf-8') as fh:
        return Tape(entries=json.load(fh)['entries'])