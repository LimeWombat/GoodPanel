# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/core/env_file.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import errno
import logging
import os
import shutil
import tempfile
from pathlib import Path
logger = logging.getLogger(__name__)
_BACKEND_DIR = Path(__file__).resolve().parent.parent.parent
_CODE_ENV_FILES = (_BACKEND_DIR / '.env', _BACKEND_DIR.parent / '.env')
def _write_atomically(env_path: Path, lines: list[str]) -> None:
    # ***<module>._write_atomically: Failure: Different control flow
    if env_path.exists() and (not os.access(env_path, os.W_OK)):
        raise PermissionError(errno.EACCES, 'the .env file is read-only', str(env_path))
    else:
        fd, tmp_name = tempfile.mkstemp(prefix=f'.{env_path.name}.', suffix='.tmp', dir=env_path.parent)
        tmp = Path(tmp_name)
        with os.fdopen(fd, 'w', encoding='utf-8') as f:
            f.writelines(lines)
            f.flush()
            os.fsync(f.fileno())
        if env_path.exists():
            shutil.copymode(env_path, tmp)
        try:
            os.replace(tmp, env_path)
        except OSError as err:
            if err.errno not in (errno.EBUSY, errno.EXDEV):
                raise
            else:
                with open(env_path, 'w', encoding='utf-8') as f:
                    f.writelines(lines)
        finally:
            tmp.unlink(missing_ok=True)
def persist_env_var(key: str, val: str) -> bool:
    val = str(val).replace('\r', '').replace('\n', '')
    pinned = os.environ.get('ENV_FILE_PATH', '').strip()
    panel_home = os.environ.get('PANEL_HOME', '').strip()
    if not pinned and panel_home:
            pinned = str(Path(panel_home) / '.env')
    candidates = [Path(pinned)] if pinned else [Path('backend/.env'), Path('.env'), *_CODE_ENV_FILES]
    existing = list(dict.fromkeys((p.resolve() for p in candidates if p.exists()))) or candidates[(-1):]
    ok = True
    for env_path in existing:
        try:
            lines = []
            found = False
            if env_path.exists():
                with open(env_path, 'r', encoding='utf-8') as f:
                    for line in f:
                        if line.startswith(f'{key}=') or line.startswith(f'{key} ='):
                            lines.append(f'{key}={val}\n')
                            found = True
                        else:
                            lines.append(line)
            if not found:
                lines.append(f'{key}={val}\n')
            _write_atomically(env_path, lines)
        except Exception as e:
            logger.warning(f'Could not persist {key} to {env_path}: {e}')
            ok = False
    return ok