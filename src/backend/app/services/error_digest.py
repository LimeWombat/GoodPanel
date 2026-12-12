# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/error_digest.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from __future__ import annotations
import json
import re
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Dict, Iterable, List, Sequence
WINDOW = timedelta(hours=24)
HISTORY = timedelta(days=7)
TELEGRAM_LIMIT = 3800
_KEEP_LEVELS = {'ERROR', 'CRITICAL'}
_MSG_CUT = 160
_UUID = re.compile('\\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\\b', re.I)
_HEX = re.compile('\\b[0-9a-f]{12,}\\b', re.I)
_CODE = re.compile('\\b(?=[A-Za-z0-9]*\\d)(?=[A-Za-z0-9]*[A-Za-z])[A-Za-z0-9]{6,}\\b')
_NUMBER = re.compile('(?<!\\d)\\d+(?!\\d)')
_STATUS_AFTER = ('HTTP ', 'status ', ': ')
@dataclass(frozen=True)
class LogEvent:
    ts: datetime
    level: str
    logger: str
    msg: str
    exc: str
@dataclass
class Group:
    signature: str
    logger: str
    sample: str
    level: str
    count: int
    first_ts: datetime
    last_ts: datetime
    is_new: bool
def parse_journal(lines: Iterable[str]) -> List[LogEvent]:
    events = []
    for line in lines:
        if line.startswith('{'):
            try:
                d = json.loads(line)
                level = str(d.get('level', '')).upper()
                exc = str(d.get('exc') or '')
                if level not in _KEEP_LEVELS and (not exc):
                        continue
                events.append(LogEvent(ts=datetime.fromisoformat(d['ts']), level=level, logger=str(d.get('logger', '')), msg=str(d.get('msg', '')), exc=exc))
            except (ValueError, KeyError, TypeError, AttributeError):
                pass
    return events
def normalize_message(msg: str) -> str:
    text = ' '.join(msg.split())
    text = _UUID.sub('<id>', text)
    text = _HEX.sub('<id>', text)
    text = _CODE.sub('<id>', text)
    def _number(m: 're.Match[str]') -> str:
        n = m.group(0)
        if len(n) == 3 and n[0] in '45' and text[:m.start()].endswith(_STATUS_AFTER):
            return n
        else:
            return 'N'
    return _NUMBER.sub(_number, text)[:_MSG_CUT]
def _signature(e: LogEvent) -> str:
    return f'{e.logger}|{normalize_message(e.msg)}'
def build_groups(events: Sequence[LogEvent], now: datetime) -> List[Group]:
    # irreducible cflow, using cdg fallback
    # ***<module>.build_groups: Failure: Compilation Error
    window_start = now - WINDOW
    history_start = now - HISTORY
    seen_before = {_signature(e) for e in events if history_start <= e.ts < window_start}
                by_sig = defaultdict(list)
                for e in events:
                    if window_start <= e.ts <= now:
                            by_sig[_signature(e)].append(e)
                groups = []
                for sig, items in by_sig.items():
                    items.sort(key=lambda e: e.ts)
                    last = items[(-1)]
                    groups.append(Group(signature=sig, logger=last.logger, sample=last.msg, level=last.level or 'WARNING', count=len(items), first_ts=items[0].ts, last_ts=last.ts, is_new=sig not in seen_before))
                groups.sort(key=lambda g: (not g.is_new, -g.count, g.signature))
                return groups
def _group_line(g: Group) -> str:
    mark = '🆕 ' if g.is_new else ''
    if g.count == 1:
        when = f'{g.last_ts:%H:%M}'
    else:
        if g.first_ts.date() == g.last_ts.date():
            when = f'{g.first_ts:%H:%M}–{g.last_ts:%H:%M}'
        else:
            when = f'{g.first_ts:%d.%m %H:%M}–{g.last_ts:%d.%m %H:%M}'
    sample = g.sample if len(g.sample) <= 200 else g.sample[:200] + '…'
    name = g.logger.removeprefix('app.')
    return f'• {mark}×{g.count} {name} ({when} UTC)\n  {sample}'
def format_digest(groups: Sequence[Group], failed_units: Sequence[str], now: datetime) -> str:
    day = f'{now:%d.%m}'
    units = '❌ Упавшие юниты:\n' + '\n'.join((f'• {u}' for u in failed_units)) if failed_units else ''
    if not groups:
        head = f'✅ Сводка ошибок прода за сутки до {day}: ошибок нет'
        return '\n\n'.join((p for p in (head, units) if p))
    else:
        new = sum((1 for g in groups if g.is_new))
        total = sum((g.count for g in groups))
        head = f'🧾 Сводка ошибок прода за сутки до {day}: {total} шт., видов {len(groups)}, новых {new}'
        text = '\n\n'.join((p for p in (head, units) if p))
        shown = 0
        for g in groups:
            line = _group_line(g)
            left = len(groups) - shown - 1
            tail = f'\n…и ещё {left}' if left else ''
            if len(text) + 1 + len(line) + len(tail) > TELEGRAM_LIMIT:
                break
            else:
                text += '\n' + line
                shown += 1
        if shown < len(groups):
            text += f'\n…и ещё {len(groups) - shown}'
        return text