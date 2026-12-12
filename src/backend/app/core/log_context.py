# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/core/log_context.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from __future__ import annotations
import contextlib
import contextvars
import json
import logging
from datetime import UTC, datetime
from types import MappingProxyType
from typing import Any, Dict, Iterator, Mapping, Optional
_EMPTY: Mapping[str, str] = MappingProxyType({})
_CONTEXT: contextvars.ContextVar[Mapping[str, str]] = contextvars.ContextVar('log_context', default=_EMPTY)
TEXT_FORMAT = '%(asctime)s [%(levelname)s] %(name)s%(ctx)s: %(message)s'
@contextlib.contextmanager
def log_context(**fields: Any) -> Iterator[None]:
    merged = {**_CONTEXT.get(), **{k: str(v) for k, v in fields.items() if v is not None and v != ''}}
    token = _CONTEXT.set(merged)
    try:
        yield
    finally:
        _CONTEXT.reset(token)
def current() -> Dict[str, str]:
    return dict(_CONTEXT.get())
class ContextFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        ctx = _CONTEXT.get()
        record.log_context = ctx
        if ctx:
            order = ctx.get('order_id')
            rest = ' '.join((v for k, v in ctx.items() if k != 'order_id'))
            record.ctx = ' [' + ' '.join((p for p in (f'order={order}' if order else '', rest) if p)) + ']'
            return True
        else:
            record.ctx = ''
            return True
class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        data = {'ts': datetime.fromtimestamp(record.created, UTC).isoformat(timespec='milliseconds'), 'level': record.levelname, 'logger': record.name, 'msg': record.getMessage()}
        data.update(getattr(record, 'log_context', None) or {})
        if record.exc_info:
            data['exc'] = self.formatException(record.exc_info)
        return json.dumps(data, ensure_ascii=False, default=str)
def configure_logging(log_format: Optional[str]=None, level: int=logging.INFO) -> None:
    from app.core import log_buffer
    root = logging.getLogger()
    log_buffer.install()
    if any((not isinstance(h, log_buffer.BufferHandler) for h in root.handlers)):
        for h in root.handlers:
            if isinstance(h, log_buffer.BufferHandler):
                continue
            else:
                if not any((isinstance(f, ContextFilter) for f in h.filters)):
                    h.addFilter(ContextFilter())
    else:
        handler = logging.StreamHandler()
        handler.addFilter(ContextFilter())
        if (log_format or '').strip().lower() == 'json':
            handler.setFormatter(JsonFormatter())
        else:
            handler.setFormatter(logging.Formatter(TEXT_FORMAT))
        root.addHandler(handler)
        root.setLevel(level)