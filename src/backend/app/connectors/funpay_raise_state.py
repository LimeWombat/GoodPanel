# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/connectors/funpay_raise_state.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import json
import logging
import threading
from pathlib import Path
from typing import Any, Dict
logger = logging.getLogger(__name__)
_write_lock = threading.Lock()
def write_raise_state(path: Path, state: Dict[str, Any]) -> None:
    text = json.dumps(state, ensure_ascii=False)
    with _write_lock:
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp = path.with_suffix('.tmp')
            tmp.write_text(text, encoding='utf-8')
            tmp.replace(path)
        except OSError as e:
            logger.warning(f'FunPay raise state not saved: {e}')