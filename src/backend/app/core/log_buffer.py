# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/core/log_buffer.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

global _seq
import logging
import threading
from collections import deque
from datetime import datetime, timezone
from typing import Any, Deque, Dict
from app.core.service_health import mask_secrets
BUFFER_SIZE = 2000
_APP_PREFIX = 'app'
_lock = threading.Lock()
_seq = 0
LOG_BUFFER: Deque[Dict[str, Any]] = deque(maxlen=BUFFER_SIZE)
def add_entry(level: str, tag: str, text: str) -> None:
    global _seq
    now = datetime.now(timezone.utc)
    with _lock:
        _seq += 1
        LOG_BUFFER.append({'id': _seq, 'time': now.strftime('%H:%M:%S'), 'timestamp': now.isoformat(), 'level': level.upper(), 'tag': tag.upper(), 'text': mask_secrets(text)})
class BufferHandler(logging.Handler):
    def __init__(self) -> None:
        super().__init__(level=logging.INFO)
    def emit(self, record: logging.LogRecord) -> None:
        # irreducible cflow, using cdg fallback
        # ***<module>.BufferHandler.emit: Failure: Compilation Error
        own = record.name == _APP_PREFIX or record.name.startswith(_APP_PREFIX + '.')
        if not own and record.levelno < logging.WARNING:
                return
                text = record.getMessage()
                if record.exc_info and record.exc_info[1] is not None:
                        text += f' | {type(record.exc_info[1]).__name__}: {record.exc_info[1]}'
                tag = record.name.rsplit('.', 1)[(-1)] if own else record.name
                add_entry(record.levelname, tag, text)
                except (TypeError, ValueError, KeyError, IndexError, AttributeError):
                    self.handleError(record)
def install() -> None:
    root = logging.getLogger()
    if not any((isinstance(h, BufferHandler) for h in root.handlers)):
        root.addHandler(BufferHandler())