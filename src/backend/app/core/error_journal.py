# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/core/error_journal.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from __future__ import annotations
global _journal
import hashlib
import json
import logging
import os
import re
import threading
import time
import traceback
from pathlib import Path
from typing import Any, Dict, List, Optional
from app.core.i18n import owner_lang, tr, use_lang
MAX_KINDS = 300
SAVE_EVERY_S = 60.0
ALERT_EVERY_S = 600.0
_OUR_CODE = f'{os.sep}app{os.sep}'
_IGNORED_LOGGERS = ('app.core.error_journal', 'app.services.telegram_notifier')
_NUMBERS = re.compile('\\b[0-9a-f]{8,}\\b|\\d+(?:[.,]\\d+)?', re.IGNORECASE)
_QUOTED = re.compile('\'[^\']{1,80}\'|\\\"[^\\\"]{1,80}\\\"')
def _mask(text: str) -> str:
    from app.core.service_health import mask_secrets
    try:
        return str(mask_secrets(text))
    except Exception:
        return tr('(скрыто)')
def _shape(message: str) -> str:
    return _NUMBERS.sub('#', _QUOTED.sub('\'…\'', message))[:200]
def fingerprint(record: logging.LogRecord) -> str:
    parts = [record.name]
    if record.exc_info and record.exc_info[0] is not None:
        parts.append(record.exc_info[0].__name__)
        frames = traceback.extract_tb(record.exc_info[2]) if record.exc_info[2] else []
        ours = [f for f in frames if _OUR_CODE in f.filename] or frames
        if ours:
            parts.append(f'{Path(ours[(-1)].filename).name}:{ours[(-1)].name}')
    else:
        parts.append(_shape(record.getMessage()))
    return hashlib.sha1('|'.join(parts).encode('utf-8')).hexdigest()[:12]
def _is_proactor_noise(record: logging.LogRecord) -> bool:
    exc = record.exc_info[1] if record.exc_info else None
    return record.name == 'asyncio' and isinstance(exc, ConnectionResetError) and ('_call_connection_lost' in record.getMessage() + ''.join(traceback.format_tb(exc.__traceback__)))
class ErrorJournal(logging.Handler):
    def __init__(self, path: Optional[Path]) -> None:
        super().__init__(level=logging.ERROR)
        self.path = path
        self.kinds = {}
        self.lock_ = threading.Lock()
        self._dirty = False
        self._new = []
        self._last_save = 0.0
        self._last_alert = 0.0
        self._load()
    def emit(self, record: logging.LogRecord) -> None:
        # irreducible cflow, using cdg fallback
        # ***<module>.ErrorJournal.emit: Failure: Compilation Error
        if record.name.startswith(_IGNORED_LOGGERS) or _is_proactor_noise(record):
            return None
        key = fingerprint(record)
        now = time.time()
        with self.lock_:
            kind = self.kinds.get(key)
            if kind is None:
                tb = ''.join(traceback.format_exception(*record.exc_info)) if record.exc_info else ''
                kind = self.kinds[key] = {'id': key, 'logger': record.name, 'message': _mask(record.getMessage())[:500], 'exception': record.exc_info[0].__name__ if record.exc_info and record.exc_info[0] else '', 'traceback': _mask(tb)[(-4000):], 'count': 0, 'first_seen': now, 'last_seen': now}
                self._new.append(key)
                self._trim()
            kind['count'] += 1
            kind['last_seen'] = now
            kind['last_message'] = _mask(record.getMessage())[:500]
            from app.core.log_context import current
            order = current()
            if order.get('order_id'):
                kind['last_order_id'] = order['order_id']
            self._dirty = True
        if now - self._last_save > SAVE_EVERY_S:
            self.save()
                except Exception:
                        return
    def _trim(self) -> None:
        if len(self.kinds) > MAX_KINDS:
            for key, _ in sorted(self.kinds.items(), key=lambda kv: kv[1]['last_seen'])[:len(self.kinds) - MAX_KINDS]:
                self.kinds.pop(key, None)
    def snapshot(self) -> List[Dict[str, Any]]:
        with self.lock_:
            return sorted((dict(k) for k in self.kinds.values()), key=lambda k: -k['last_seen'])
    def clear(self, key: Optional[str]=None) -> None:
        with self.lock_:
            if key:
                self.kinds.pop(key, None)
            else:
                self.kinds.clear()
            self._dirty = True
        self.save()
    def take_new(self, now: Optional[float]=None) -> List[Dict[str, Any]]:
        now = time.time() if now is None else now
        with self.lock_:
            if not self._new or now - self._last_alert < ALERT_EVERY_S:
                return []
            else:
                keys, self._new = (self._new, [])
                self._last_alert = now
                return [dict(self.kinds[k]) for k in keys if k in self.kinds]
    def _load(self) -> None:
        if not self.path or not self.path.exists():
            return None
        else:
            try:
                data = json.loads(self.path.read_text(encoding='utf-8'))
                self.kinds = {k['id']: k for k in data.get('kinds', []) if isinstance(k, dict) and 'id' in k}
            except (OSError, ValueError, KeyError):
                self.kinds = {}
    def save(self) -> None:
        # irreducible cflow, using cdg fallback
        # ***<module>.ErrorJournal.save: Failure: Compilation Error
        if not self.path:
            return
        with self.lock_:
            if not self._dirty:
                return
                body = json.dumps({'kinds': list(self.kinds.values())}, ensure_ascii=False)
                self._dirty = False
                self._last_save = time.time()
                                tmp = self.path.with_suffix('.tmp')
                                tmp.write_text(body, encoding='utf-8')
                                tmp.replace(self.path)
                        except OSError:
                                return
_journal: Optional[ErrorJournal] = None
def journal() -> Optional[ErrorJournal]:
    return _journal
def install(path: Optional[Path]) -> ErrorJournal:
    global _journal
    if _journal is None:
        _journal = ErrorJournal(path)
        logging.getLogger().addHandler(_journal)
    return _journal
def alert_text(kinds: List[Dict[str, Any]]) -> str:
    lines = [tr('🐞 Новая ошибка в работе панели ({count})', count=len(kinds)) if len(kinds) > 1 else tr('🐞 Новая ошибка в работе панели')]
    for k in kinds[:5]:
        head = f"{k['exception']}: " if k.get('exception') else ''
        lines.append(f"\n• {k['logger']}\n  {head}{k['message'][:200]}")
    if len(kinds) > 5:
        lines.append(tr('\n…и ещё {count}', count=len(kinds) - 5))
    lines.append(tr('\nПодробности: Здоровье → Ошибки'))
    return '\n'.join(lines)
async def alert_loop(interval_s: float=60.0) -> None:
    import asyncio
    from app.services.telegram_notifier import TelegramNotifier
    while True:
        await asyncio.sleep(interval_s)
        j = _journal
        if j is None:
            continue
        else:
            j.save()
            fresh = j.take_new()
            if fresh:
                try:
                    with use_lang(owner_lang()):
                        text = alert_text(fresh)
                    await TelegramNotifier.send_message(text, kind='errors')
                except Exception:
                    pass