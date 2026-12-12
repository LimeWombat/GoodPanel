# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/lot_mirror_io.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from __future__ import annotations
import contextlib
import json
import logging
import os
import tempfile
import threading
from pathlib import Path
from typing import Any, Dict, Optional, Tuple
from app.core.config import settings
logger = logging.getLogger('app.services.lot_mirror')
_seq_lock = threading.Lock()
_latest_seq: Dict[int, int] = {}
_written_seq: Dict[int, int] = {}
def next_seq(account_id: int) -> int:
    with _seq_lock:
        seq = _latest_seq.get(account_id, 0) + 1
        _latest_seq[account_id] = seq
        return seq
def prepare_write(account_id: int, data: Dict[str, Any]) -> Tuple[str, int]:
    return (json.dumps(data, ensure_ascii=False), next_seq(account_id))
def mirror_path(account_id: int) -> Path:
    return Path(settings.DATA_DIR) / 'lot_mirror' / f'{account_id}.json'
def unlink_mirror(path: Path) -> None:
    with contextlib.suppress(OSError):
        path.unlink()
def forget_mirror(account_id: int, path: Path) -> None:
    with _seq_lock:
        _written_seq[account_id] = _latest_seq.get(account_id, 0) + 1
        _latest_seq[account_id] = _written_seq[account_id]
        unlink_mirror(path)
def read_mirror_file(path: Path) -> Optional[Dict[str, Any]]:
    try:
        data = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return None
    if not isinstance(data, dict) or not isinstance(data.get('lots'), list):
        return None
    else:
        return data
def write_mirror_text(account_id: int, path: Path, payload: str, *, seq: Optional[int]=None) -> None:
    # irreducible cflow, using cdg fallback
    # ***<module>.write_mirror_text: Failure: Compilation Error
    tmp_path = None
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=path.parent, prefix=f'{path.stem}.', suffix='.tmp', delete=False) as fh:
        tmp_path = Path(fh.name)
        fh.write(payload)
    with _seq_lock:
        if seq is not None and _written_seq.get(account_id, (-1)) > seq:
            return
                    if tmp_path is not None:
                        with contextlib.suppress(OSError):
                            tmp_path.unlink()
            os.replace(tmp_path, path)
            tmp_path = None
            if seq is not None:
                _written_seq[account_id] = seq
                        if tmp_path is not None:
                            with contextlib.suppress(OSError):
                                tmp_path.unlink()
        except OSError as e:
                logger.warning(f'[LotMirror] #{account_id}: copy not written to disk: {e}')
def write_mirror_file(account_id: int, path: Path, data: Dict[str, Any]) -> None:
    payload, seq = prepare_write(account_id, data)
    write_mirror_text(account_id, path, payload, seq=seq)