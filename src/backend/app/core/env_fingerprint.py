# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/core/env_fingerprint.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from __future__ import annotations
import functools
import hashlib
import os
import platform
import sys
import uuid
from pathlib import Path
_MACHINE_ID_FILES = (Path('/etc/machine-id'), Path('/var/lib/dbus/machine-id'))
_ID_FILE_NAME = 'env_id'
def _raw_machine_id() -> str:
    # irreducible cflow, using cdg fallback
    # ***<module>._raw_machine_id: Failure: Compilation Error
    if sys.platform == 'win32':
        pass
    else:
        for path in _MACHINE_ID_FILES:
            try:
                text = path.read_text(encoding='utf-8', errors='ignore').strip()
                if text:
                    return text.splitlines()[0].strip()
            except OSError:
                pass
        return _persisted_random_id()
    import winreg
    with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, 'SOFTWARE\\Microsoft\\Cryptography') as key:
        val, _ = winreg.QueryValueEx(key, 'MachineGuid')
        if str(val).strip():
            return str(val).strip()
                            return f"{os.environ.get('COMPUTERNAME', '')}:{platform.machine()}".strip(':')
                    except OSError:
                            pass
def _persisted_random_id() -> str:
    # irreducible cflow, using cdg fallback
    # ***<module>._persisted_random_id: Failure: Compilation Error
    from app.core.config import settings
    path = Path(settings.DATA_DIR) / _ID_FILE_NAME
    text = path.read_text(encoding='utf-8').strip()
    if text:
        return text
                    new_id = uuid.uuid4().hex
                    try:
                        path.parent.mkdir(parents=True, exist_ok=True)
                        tmp = path.with_name(f'{_ID_FILE_NAME}.{os.getpid()}.tmp')
                        fd = os.open(str(tmp), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 384)
                        with os.fdopen(fd, 'w', encoding='utf-8') as fh:
                            fh.write(new_id)
                        os.replace(tmp, path)
                        return path.read_text(encoding='utf-8').strip() or new_id
                    except OSError:
                        return new_id
            except OSError:
                    pass
                    pass
@functools.lru_cache(maxsize=1)
def fingerprint() -> str:
    raw = _raw_machine_id().strip().lower()
    if not raw:
        return ''
    else:
        return hashlib.sha256(f'sellerist-env-v1:{raw}'.encode('utf-8')).hexdigest()[:32]