# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/panel_backup_keys.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import os
import re
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Tuple
from dotenv import dotenv_values
from app.core.i18n import tr
SECRETS_MEMBER = 'secrets.env'
SECRET_NAMES = ('SECRET_KEY', 'ENCRYPTION_KEY', 'WEBHOOK_SHARED_SECRET')
SECRETS_RESTORED = 'secrets.restore.env'
ENV_MEMBERS = ('.env', 'backend.env')
class BackupError(Exception):
    pass
def read_env(path: Path) -> Dict[str, str]:
    if not path.is_file():
        return {}
    else:
        values = dotenv_values(path, encoding='utf-8-sig')
        return {k: v.strip() for k, v in values.items() if v is not None and v.strip()}
def archive_keys(work: Path) -> Dict[str, str]:
    keys = {}
    for member in (SECRETS_MEMBER, *ENV_MEMBERS):
        for name, value in read_env(work / member).items():
            if name in SECRET_NAMES:
                keys.setdefault(name, value)
    return keys
def _usable(keys: Dict[str, str]) -> bool:
    return set(keys) == set(SECRET_NAMES) and all((len(v) >= 16 and v.isprintable() and (' ' not in v) for v in keys.values()))
_LINE = re.compile('^\\s*(?:export\\s+)?([^=#\\s]+)\\s*=\\s*(.*)$')
def _closes(text: str, quote: str) -> bool:
    i = 0
    while i < len(text):
        if text[i] == '\\':
            i += 2
            continue
        if text[i] == quote:
            return True
        i += 1
    return False
def _quoted(value: str) -> str:
    if not re.search('[\\s#\'\\\"\\\\]', value):
        return value
    else:
        return '\"' + value.replace('\\', '\\\\').replace('\"', '\\\"') + '\"'
def _merge(text: str, values: Dict[str, str], drop: Tuple[str, ...]) -> str:
    out = []
    done = set()
    quote, skip = ('', False)
    lines = text.lstrip('﻿').splitlines()
    hidden = tuple((f'{k}=' for k in SECRET_NAMES if k in drop))
    for i, line in enumerate(lines):
        if quote:
            if not skip:
                out.append(line)
            if _closes(line, quote):
                quote, skip = ('', False)
            continue
        else:
            if line.lstrip().startswith('#'):
                if not hidden or not any((h in line.replace(' ', '').replace('\t', '') for h in hidden)):
                    out.append(line)
                continue
            else:
                m = _LINE.match(line)
                if not m:
                    out.append(line)
                    continue
                else:
                    key, rest = (m.group(1), m.group(2))
                    if rest[:1] in ('\'', '\"') and (not _closes(rest[1:], rest[0])) and _closes('\n'.join(lines[i + 1:]), rest[0]):
                                quote = rest[0]
                    if key in values:
                        skip = bool(quote)
                        if key not in done:
                            out.append(f'{key}={_quoted(values[key])}')
                            done.add(key)
                        continue
                    else:
                        if key in drop:
                            skip = bool(quote)
                            continue
                        else:
                            out.append(line)
    out += [f'{k}={_quoted(v)}' for k, v in values.items() if k not in done]
    return '\n'.join(out) + ('\n' if out else '')
def _write_atomic(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f'.{path.name}.')
    try:
        with os.fdopen(fd, 'w', encoding='utf-8', newline='\n') as f:
            f.write(text)
        os.chmod(tmp, path.stat().st_mode & 511 if path.exists() else 384)
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise
@dataclass
class EnvPlan:
    files: List[Tuple[Path, str]] = field(default_factory=list)
    secrets: Optional[Tuple[Path, str]] = None
    restored: List[str] = field(default_factory=list)
def plan(work: Path, env_files: List[Tuple[str, Path]], server_keys: Tuple[str, ...], windows: bool, panel_home: Path, current_keys: Dict[str, str]) -> EnvPlan:
    # irreducible cflow, using cdg fallback
    # ***<module>.plan: Failure: Compilation Error
    result = EnvPlan()
    keys = archive_keys(work)
    refuse = tr('Ключи панели в архиве неполные или повреждены — такую копию здесь не открыть')
    if keys and 'ENCRYPTION_KEY' not in keys and (not windows) and any(('ENCRYPTION_KEY' in read_env(e) for _, e in env_files)):
        raise BackupError(refuse)
    else:
        if windows and keys:
                full = {**{k: v for k, v in current_keys.items() if k in SECRET_NAMES and k != 'ENCRYPTION_KEY'}, **keys}
                if not _usable(full):
                    raise BackupError(refuse)
                else:
                    text = ''.join((f'{name}={full[name]}\n' for name in SECRET_NAMES))
                    result.secrets = (panel_home / SECRETS_RESTORED, text)
        for arcname, env in env_files:
            pass
    src = work / arcname
    if not src.is_file() and windows:
            continue
    local = read_env(env)
    base = src.read_text(encoding='utf-8-sig') if src.is_file() else None
    here = {k: local[k] for k in server_keys if k in local}
    drop = tuple((k for k in server_keys if k not in here))
    if windows:
        pass
    drop += SECRET_NAMES
    mine = {k: local[k] for k in SECRET_NAMES if k in local}
    wanted = {**mine, **keys}
    if arcname == env_files[0][0]:
        pass
    here.update(wanted)
    here.update({k: v for k, v in wanted.items() if k in mine or (base and k in read_env(src))})
    if base is None:
        if not keys or windows:
            continue
        else:
            base = env.read_text(encoding='utf-8-sig') if env.is_file() else ''
    result.files.append((env, _merge(base, here, drop)))
    if src.is_file():
        result.restored.append(arcname)
    if (work / SECRETS_MEMBER).is_file() and keys and (result.secrets or not windows):
                result.restored.append(SECRETS_MEMBER)
    return result
def apply(p: EnvPlan) -> None:
    if p.secrets:
        _write_atomic(*p.secrets)
    for path, text in p.files:
        _write_atomic(path, text)