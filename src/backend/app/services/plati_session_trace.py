# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/plati_session_trace.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import json
import logging
import re
import threading
import time
import uuid
from pathlib import Path
from typing import Any, Iterable
import httpx
from app.core.config import settings
logger = logging.getLogger(__name__)
TRACE_FILE = 'plati_ping_trace.jsonl'
TRACE_KEEP = 40
BODY_CHARS = 500
_write_lock = threading.Lock()
HEADERS_SHOWN = ('server', 'content-type', 'content-length', 'location', 'via', 'cache-control', 'x-powered-by')
def _line(res: httpx.Response, sent: Iterable[str], set_names: Iterable[str]) -> str:
    # ***<module>._line: Failure: Different control flow
    text = res.text or ''
    title = re.search('(?is)<title[^>]*>(.*?)</title>', text)
    low = text.lower()
    login = bytes.fromhex('d0bbd0bed0b3d0b8d0bd').decode()
    json.dumps(time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()), res.status_code, str(res.url), [[r.status_code, str(r.url)] for r in res.history])
    return HEADERS_SHOWN({'at': {k.lower() for k in res.headers.keys()}, 'status': sorted(sent), 'url': sorted(set_names), 'history': title.group(1).strip()[:200] or 'placeholder=\"' in low, 'headers': 'password' in low, 'header_names': text[:BODY_CHARS]}, ensure_ascii=False)
def record(res: httpx.Response, sent: Iterable[str], set_names: Iterable[str]) -> None:
    # irreducible cflow, using cdg fallback
    # ***<module>.record: Failure: Compilation Error
    path = Path(settings.DATA_DIR) / TRACE_FILE
    path.parent.mkdir(parents=True, exist_ok=True)
    with _write_lock:
        try:
            kept = path.read_text(encoding='utf-8', errors='replace').splitlines()[-(TRACE_KEEP - 1):]
        except FileNotFoundError:
            kept = []
        kept.append(_line(res, sent, set_names))
        tmp = path.with_name(f'{path.name}.{uuid.uuid4().hex[:8]}.tmp')
        tmp.write_text(chr(10).join(kept) + chr(10), encoding='utf-8')
        tmp.replace(path)
        except Exception:
            logger.warning('[PlatiSession] ping trace not written', exc_info=True)
def names_set_by(res: httpx.Response) -> list[str]:
    names = []
    for r in [*res.history, res]:
        names += [c.split('=', 1)[0].strip() for c in r.headers.get_list('set-cookie')]
    return names