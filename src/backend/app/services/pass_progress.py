# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/pass_progress.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import json
import logging
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Sequence, TypeVar
from app.core.config import settings
logger = logging.getLogger(__name__)
T = TypeVar('T')
SAVE_EVERY = 25
def progress_dir() -> Path:
    return Path(settings.DATA_DIR) / 'pass_progress'
class PassProgress:
    def __init__(self, name: str):
        self.name = name
        self.path = progress_dir() / f'{name}.json'
        self.checked_at = {}
        self._unsaved = 0
        try:
            raw = json.loads(self.path.read_text(encoding='utf-8'))
            self.checked_at = {str(k): float(v) for k, v in (raw or {}).items()}
        except FileNotFoundError:
            return
        except (OSError, ValueError, TypeError, AttributeError) as e:
            logger.warning(f'[PassProgress] {name}: progress unreadable, starting over: {e}')
    def oldest_first(self, items: Sequence[T], key: Callable[[T], Any]) -> List[T]:
        return sorted(items, key=lambda it: self.checked_at.get(str(key(it)), 0.0))
    def mark(self, item_key: Any) -> None:
        self.checked_at[str(item_key)] = time.time()
        self._unsaved += 1
        if self._unsaved >= SAVE_EVERY:
            self.save()
    def save(self) -> None:
        self._unsaved = 0
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix('.tmp')
            tmp.write_text(json.dumps(self.checked_at), encoding='utf-8')
            tmp.replace(self.path)
        except OSError as e:
            logger.warning(f'[PassProgress] {self.name}: progress not saved: {e}')
            return