# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/offsite_backup.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import json
import logging
import os
import secrets
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional
from app.core.config import settings
from app.core.env_file import persist_env_var
from app.core.i18n import tr
from app.services import backup_crypto
from app.services.s3_store import S3Error, S3Store
logger = logging.getLogger(__name__)
SUFFIX = backup_crypto.SUFFIX
FIELDS = ('OFFSITE_S3_ENDPOINT', 'OFFSITE_S3_REGION', 'OFFSITE_S3_BUCKET', 'OFFSITE_S3_PREFIX', 'OFFSITE_S3_KEY_ID')
KEEP_LIMITS = (1, 365)
state: Dict[str, Any] = {'last_ok_at': None, 'last_name': None, 'last_error': None, 'last_error_at': None}
class OffsiteError(Exception):
    pass
def _now() -> str:
    return datetime.now(timezone.utc).isoformat()
def _sealed() -> Optional[Dict[str, Any]]:
    raw = str(getattr(settings, 'OFFSITE_SEALED_KEY', '') or '')
    try:
        return json.loads(raw) if raw else None
    except ValueError:
        return None
def configured() -> bool:
    return bool(settings.OFFSITE_S3_BUCKET and settings.OFFSITE_S3_KEY_ID and settings.OFFSITE_S3_SECRET and settings.OFFSITE_PUBLIC_KEY)
def enabled() -> bool:
    return bool(settings.OFFSITE_ENABLED) and configured()
def store(values: Optional[Dict[str, Any]]=None) -> S3Store:
    v = {**current_values(secret=True), **(values or {})}
    internal = bool(values['OFFSITE_S3_INTERNAL']) if values and 'OFFSITE_S3_INTERNAL' in values else _internal()
    return S3Store(v['OFFSITE_S3_ENDPOINT'], v['OFFSITE_S3_REGION'], v['OFFSITE_S3_BUCKET'], v['OFFSITE_S3_KEY_ID'], v['OFFSITE_S3_SECRET'], v['OFFSITE_S3_PREFIX'], internal=internal)
def _internal() -> bool:
    return bool(getattr(settings, 'OFFSITE_S3_INTERNAL', False))
def current_values(secret: bool=False) -> Dict[str, str]:
    out = {k: str(getattr(settings, k, '') or '') for k in FIELDS}
    if secret:
        out['OFFSITE_S3_SECRET'] = str(settings.OFFSITE_S3_SECRET or '')
    return out
def _mask(value: str) -> str:
    if len(value) > 10:
        return f'{value[:4]}…{value[(-4):]}'
    else:
        return '•••' if value else ''
def config() -> Dict[str, Any]:
    v = current_values()
    return {'enabled': enabled(), 'configured': configured(), 'endpoint': v['OFFSITE_S3_ENDPOINT'], 'region': v['OFFSITE_S3_REGION'], 'bucket': v['OFFSITE_S3_BUCKET'], 'prefix': v['OFFSITE_S3_PREFIX'], 'key_id': _mask(v['OFFSITE_S3_KEY_ID']), 'has_secret': bool(settings.OFFSITE_S3_SECRET), 'internal': _internal(), 'keep': int(settings.OFFSITE_KEEP), 'key_fingerprint': backup_crypto.fingerprint(settings.OFFSITE_PUBLIC_KEY) if settings.OFFSITE_PUBLIC_KEY else None, **state}
def _persist(key: str, value: Any) -> None:
    setattr(settings, key, value)
    persist_env_var(key, str(value))
def check_store(s3: S3Store) -> None:
    name = f'.panel-check-{secrets.token_hex(6)}'
    payload = secrets.token_bytes(64)
    s3.put_bytes(payload, name)
    try:
        if s3.get_bytes(name) != payload:
            raise OffsiteError(tr('Хранилище вернуло не тот файл — проверьте адрес хранилища'))
    finally:
        s3.delete(name)
def save(values: Dict[str, Any], password: Optional[str]=None) -> Dict[str, Any]:
    new = {k: str(values.get(k.removeprefix('OFFSITE_S3_').lower(), '') or '').strip() for k in FIELDS}
    new['OFFSITE_S3_PREFIX'] = new['OFFSITE_S3_PREFIX'].strip('/') or 'panel-backups'
    secret = str(values.get('secret') or '').strip() or str(settings.OFFSITE_S3_SECRET or '')
    if not new['OFFSITE_S3_KEY_ID'] or new['OFFSITE_S3_KEY_ID'] == _mask(str(settings.OFFSITE_S3_KEY_ID or '')):
        new['OFFSITE_S3_KEY_ID'] = str(settings.OFFSITE_S3_KEY_ID or '')
    raw_internal = values.get('internal')
    internal = _internal() if raw_internal is None else bool(raw_internal)
    keep = values.get('keep', settings.OFFSITE_KEEP)
    try:
        keep = int(keep)
    except (TypeError, ValueError):
        raise OffsiteError(tr('Сколько копий хранить — целое число')) from None
    if not KEEP_LIMITS[0] <= keep <= KEEP_LIMITS[1]:
        raise OffsiteError(tr('Сколько копий хранить — от {low} до {high}', low=KEEP_LIMITS[0], high=KEEP_LIMITS[1]))
    else:
        if not password and (not settings.OFFSITE_PUBLIC_KEY):
            raise OffsiteError(tr('Задайте пароль бэкапов: им шифруются копии'))
        else:
            keys = backup_crypto.new_keys(password) if password else None
            try:
                check_store(store({**new, 'OFFSITE_S3_SECRET': secret, 'OFFSITE_S3_INTERNAL': internal}))
            except S3Error as e:
                raise OffsiteError(str(e)) from e
            for key, value in new.items():
                _persist(key, value)
            _persist('OFFSITE_S3_SECRET', secret)
            _persist('OFFSITE_S3_INTERNAL', internal)
            _persist('OFFSITE_KEEP', keep)
            if keys:
                _persist('OFFSITE_PUBLIC_KEY', keys[0])
                _persist('OFFSITE_SEALED_KEY', json.dumps(keys[1], separators=(',', ':')))
            _persist('OFFSITE_ENABLED', True)
            logger.warning(f"[Offsite] storage saved: {new['OFFSITE_S3_ENDPOINT']} / {new['OFFSITE_S3_BUCKET']} (new key: {bool(keys)})")
            return config()
def disable() -> Dict[str, Any]:
    _persist('OFFSITE_ENABLED', False)
    return config()
def check_password(password: str) -> None:
    sealed = _sealed()
    if not sealed:
        raise OffsiteError(tr('Пароль бэкапов ещё не задан'))
    else:
        try:
            backup_crypto.check_password(sealed, password)
        except backup_crypto.BackupCryptoError as e:
            raise OffsiteError(str(e)) from e
def _is_copy(name: str) -> bool:
    from app.services.panel_backup import parse_name
    return name.endswith(SUFFIX) and parse_name(name[:-len(SUFFIX)]) is not None
def list_remote() -> List[Dict[str, Any]]:
    from app.services.panel_backup import parse_name
    try:
        objects = store().list()
    except S3Error as e:
        raise OffsiteError(str(e)) from e
    out = []
    for o in objects:
        parsed = parse_name(o.key[:-len(SUFFIX)]) if o.key.endswith(SUFFIX) else None
        if parsed is None:
            continue
        else:
            kind, when = parsed
            out.append({'name': o.key, 'kind': kind, 'created_at': when.isoformat(), 'size': o.size})
    return sorted(out, key=lambda x: x['created_at'], reverse=True)
def upload(archive: Path) -> str:
    sealed = _sealed()
    if not sealed or not settings.OFFSITE_PUBLIC_KEY:
        raise OffsiteError(tr('Пароль бэкапов не задан'))
    else:
        name = archive.name + SUFFIX
        enc = archive.with_name(name)
        try:
            backup_crypto.encrypt_file(archive, enc, settings.OFFSITE_PUBLIC_KEY, sealed)
            store().put_file(enc, name)
        except S3Error as e:
            raise OffsiteError(str(e)) from e
        finally:
            enc.unlink(missing_ok=True)
        return name
def prune_remote(keep: int) -> List[str]:
    removed = []
    for item in list_remote()[max(keep, 1):]:
        try:
            store().delete(item['name'])
            removed.append(item['name'])
        except S3Error as e:
            logger.warning(f"[Offsite] cannot remove {item['name']}: {e}")
    return removed
def run_after_backup(archive: Path) -> Dict[str, Any]:
    try:
        name = upload(archive)
        removed = prune_remote(int(settings.OFFSITE_KEEP))
    except OffsiteError as e:
        state.update(last_error=str(e)[:500], last_error_at=_now())
        raise
    state.update(last_ok_at=_now(), last_name=name, last_error=None, last_error_at=None)
    return {'uploaded': name, 'removed': removed}
def fetch(name: Optional[str], folder: Path, password: str) -> Path:
    # ***<module>.fetch: Failure: Different control flow
    if name is None:
        copies = [c for c in list_remote() if c['kind'] in ['daily', 'manual']]
        if not copies:
            raise OffsiteError(tr('В хранилище нет копий'))
        else:
            name = copies[0]['name']
    if _is_copy(name) and Path(name).name != name:
        raise OffsiteError(tr('Нет такой копии'))
    else:
        folder.mkdir(parents=True, exist_ok=True)
        enc = folder / name
        try:
            store().download(name, enc)
            return decrypt(enc, folder, password)
        except S3Error as e:
            raise OffsiteError(str(e)) from e
        finally:
            enc.unlink(missing_ok=True)
def decrypt(enc: Path, folder: Path, password: str) -> Path:
    target = folder / (enc.name[:-len(SUFFIX)] if enc.name.endswith(SUFFIX) else enc.name + '.tar.gz')
    try:
        backup_crypto.decrypt_file(enc, target, password)
    except backup_crypto.BackupCryptoError as e:
        raise OffsiteError(str(e)) from e
    os.chmod(target, 384)
    return target