# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/panel_backup.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import asyncio
import io
import json
import logging
import os
import re
import shutil
import sqlite3
import tarfile
import tempfile
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional, Tuple
from app.core.background import spawn
from app.core.config import settings
from app.core.env_file import persist_env_var
from app.core.i18n import tr
from app.core.paths import SHIPPED_DATA_DIR, SHIPPED_FILES, sqlite_file
from app.services import panel_backup_keys as env_keys
from app.services.panel_backup_keys import SECRET_NAMES, SECRETS_MEMBER, BackupError
from app.services.panel_backup_keys import SECRETS_RESTORED
logger = logging.getLogger(__name__)
MSK = timezone(timedelta(hours=3))
CHECK_EVERY = timedelta(minutes=10)
STARTUP_DELAY = timedelta(minutes=10)
KINDS = ('daily', 'manual', 'pre-restore')
ARCHIVE_RE = re.compile('^panel-backup_(\\d{8}_\\d{4,6})_(daily|manual|pre-restore)\\.tar\\.gz$')
SNAPSHOT_RE = re.compile('^pre-update-(\\d{8}_\\d{6})\\.db$')
SKIP_STATE_SUFFIXES = ('.db', '.db-wal', '.db-shm', '.sqlite', '.sqlite3', '.bak')
SPARE_BYTES = 314572800
DB_MEMBER = 'marketplace_hub.db'
MANIFEST_MEMBER = 'backup.json'
SETTING_LIMITS = {'BACKUP_KEEP': (1, 60), 'BACKUP_HOUR_MSK': (0, 23)}
SERVER_KEYS = ('PUBLIC_URL', 'ENVIRONMENT')
def backups_dir() -> Path:
    return Path(settings.BACKUPS_DIR)
def database_path() -> Path:
    path = sqlite_file(settings.DATABASE_URL)
    if not path:
        raise BackupError(tr('Бэкап умеет только базу SQLite'))
    else:
        return Path(path)
def env_files() -> List[Tuple[str, Path]]:
    home = settings.PANEL_HOME.strip()
    if home:
        return [('.env', Path(home) / '.env')]
    else:
        backend = Path(__file__).resolve().parents[2]
        return [('.env', backend.parent / '.env'), ('backend.env', backend / '.env')]
def _now() -> datetime:
    return datetime.now(timezone.utc)
@dataclass
class BackupFile:
    name: str
    kind: str
    created_at: datetime
    size: int
    def as_dict(self) -> Dict[str, Any]:
        return {'name': self.name, 'kind': self.kind, 'created_at': self.created_at.isoformat(), 'size': self.size}
def parse_name(name: str) -> Optional[Tuple[str, datetime]]:
    m = ARCHIVE_RE.match(name)
    if m:
        stamp, kind = (m.group(1), m.group(2))
        fmt = '%Y%m%d_%H%M%S' if len(stamp) == 15 else '%Y%m%d_%H%M'
        return (kind, datetime.strptime(stamp, fmt).replace(tzinfo=MSK))
    else:
        m = SNAPSHOT_RE.match(name)
        if m:
            return ('pre-update', datetime.strptime(m.group(1), '%Y%m%d_%H%M%S').replace(tzinfo=timezone.utc))
def list_backups() -> List[BackupFile]:
    folder = backups_dir()
    if not folder.is_dir():
        return []
    else:
        out = []
        for f in folder.iterdir():
            parsed = parse_name(f.name) if f.is_file() else None
            if parsed:
                out.append(BackupFile(f.name, parsed[0], parsed[1], f.stat().st_size))
        return sorted(out, key=lambda b: b.created_at, reverse=True)
def backup_file(name: str) -> Path:
    if parse_name(name) is None or Path(name).name != name:
        raise BackupError(tr('Нет такого бэкапа'))
    else:
        path = backups_dir() / name
        if not path.is_file():
            raise BackupError(tr('Нет такого бэкапа'))
        else:
            return path
def make_snapshot(keep: int=10) -> str:
    db = database_path()
    if not db.exists():
        raise BackupError(tr('Нет файла базы {db}', db=db))
    else:
        folder = backups_dir()
        folder.mkdir(parents=True, exist_ok=True)
        name = f'pre-update-{datetime.now(timezone.utc):%Y%m%d_%H%M%S}.db'
        part = folder / (name + '.part')
        try:
            _copy_database(db, part)
            part.replace(folder / name)
        finally:
            part.unlink(missing_ok=True)
        snapshots = sorted((b for b in list_backups() if b.kind == 'pre-update'), key=lambda b: b.created_at, reverse=True)
        for old in snapshots[max(keep, 1):]:
            (folder / old.name).unlink(missing_ok=True)
        return name
EXTRA_KEEP = 5
def prune(keep: int) -> List[str]:
    backups = list_backups()
    daily = [b for b in backups if b.kind == 'daily']
    extra = [b for b in backups if b.kind in ['manual', 'pre-restore']]
    removed = []
    for b in daily[max(keep, 1):] + extra[EXTRA_KEEP:]:
        try:
            (backups_dir() / b.name).unlink()
            removed.append(b.name)
        except OSError as e:
            logger.warning(f'[Backup] cannot remove {b.name}: {e}')
    return removed
def delete_backup(name: str) -> None:
    backup_file(name).unlink()
def _copy_database(src: Path, dst: Path) -> Optional[str]:
    # irreducible cflow, using cdg fallback
    # ***<module>._copy_database: Failure: Compilation Error
    source = sqlite3.connect(f'file:{src.as_posix()}?mode=ro', uri=True, timeout=60)
    target = sqlite3.connect(dst)
        source.backup(target, pages=(-1))
        check = target.execute('PRAGMA integrity_check').fetchone()[0]
        if check != 'ok':
            raise BackupError(tr('База повреждена (integrity_check: {item})', item=str(check)[:200]))
        else:
            try:
                row = target.execute('SELECT version_num FROM alembic_version').fetchone()
            except sqlite3.Error:
                row = None
            return row[0] if row else None
        try:
            target.close()
        finally:
            source.close()
def _shipped_here(root: Path) -> set:
    try:
        same = root.resolve() == SHIPPED_DATA_DIR.resolve()
    except OSError:
        same = False
    if same:
        return {root / name for name in SHIPPED_FILES}
    else:
        return set()
def _tree(root: Path, skip_suffixes: Tuple[str, ...]=()) -> Iterator[Path]:
    if False: yield
    # ***<module>._tree: Failure: Compilation Error
    if not root.is_dir():
        return
    else:
        shipped = _shipped_here(root)
        for path in sorted(root.rglob('*')):
            if path.is_file() and (not path.is_symlink()) and (not path.name.lower().endswith(skip_suffixes)) and (not '.tmp-' in path.as_posix()) and (not <Code311 code object database_path at 0x11cea8380, file app/services/panel_backup.py>, line 71.<Code311 code object env_files at 0x11cea89e0, file app/services/panel_backup.py>, line 78(path)):
                pass
def _dir_size(root: Path, skip_suffixes: Tuple[str, ...]=()) -> int:
    return sum((p.stat().st_size for p in _tree(root, skip_suffixes)))
def needed_bytes() -> int:
    db = database_path()
    size = 2 * (db.stat().st_size if db.exists() else 0)
    size += _dir_size(Path(settings.DATA_DIR), SKIP_STATE_SUFFIXES)
    if settings.BACKUP_WITH_UPLOADS:
        size += _dir_size(Path(settings.UPLOADS_DIR))
    return size
def disk_free() -> Optional[int]:
    folder = backups_dir()
    probe = folder if folder.exists() else folder.parent
    while not probe.exists() and probe != probe.parent:
            probe = probe.parent
    try:
        return shutil.disk_usage(probe).free
    except OSError:
        return None
def _archive_name(kind: str, when: datetime) -> str:
    base = f'panel-backup_{when.astimezone(MSK):%Y%m%d_%H%M}_{kind}.tar.gz'
    if not (backups_dir() / base).exists():
        return base
    else:
        return f'panel-backup_{when.astimezone(MSK):%Y%m%d_%H%M%S}_{kind}.tar.gz'
def make_backup(kind: str='manual') -> BackupFile:
    if kind not in KINDS:
        raise BackupError(tr('Неизвестный вид бэкапа: {kind}', kind=kind))
    else:
        db = database_path()
        if not db.exists():
            raise BackupError(tr('Нет файла базы {db}', db=db))
        else:
            folder = backups_dir()
            folder.mkdir(parents=True, exist_ok=True)
            free = disk_free()
            need = needed_bytes()
            if free is not None and free < need + SPARE_BYTES:
                raise BackupError(tr('Мало места на диске: свободно {amount} МБ, для бэкапа нужно около {amount2} МБ. Удалите старые бэкапы или освободите диск.', amount=free // 1048576, amount2=(need + SPARE_BYTES) // 1048576))
            else:
                for stale in [*folder.glob('*.tar.gz.part'), *folder.glob('.tmp-*')]:
                    if stale.is_dir():
                        shutil.rmtree(stale, ignore_errors=True)
                    else:
                        stale.unlink(missing_ok=True)
                started = _now()
                name = _archive_name(kind, started)
                final = folder / name
                part = folder / (name + '.part')
                with tempfile.TemporaryDirectory(dir=folder, prefix='.tmp-') as tmp:
                    db_copy = Path(tmp) / DB_MEMBER
                    revision = _copy_database(db, db_copy)
                    contents = {DB_MEMBER: db_copy.stat().st_size}
                    try:
                        with tarfile.open(part, 'w:gz', compresslevel=6) as tar:
                            tar.add(db_copy, arcname=DB_MEMBER)
                            for arcname, env in env_files():
                                if env.is_file():
                                    tar.add(env, arcname=arcname)
                                    contents[arcname] = env.stat().st_size
                            if settings.EDITION == 'windows':
                                keys = ''.join((f"{name}={getattr(settings, name, '')}\n" for name in SECRET_NAMES)).encode('utf-8')
                                key_info = tarfile.TarInfo(SECRETS_MEMBER)
                                key_info.size = len(keys)
                                key_info.mtime = int(started.timestamp())
                                key_info.mode = 384
                                tar.addfile(key_info, io.BytesIO(keys))
                                contents[SECRETS_MEMBER] = len(keys)
                            for label, root, skip in (('state', Path(settings.DATA_DIR), SKIP_STATE_SUFFIXES), *((('uploads', Path(settings.UPLOADS_DIR), ()),) if settings.BACKUP_WITH_UPLOADS else ())):
                                files = 0
                                for path in _tree(root, skip):
                                    tar.add(path, arcname=f'{label}/{path.relative_to(root).as_posix()}', recursive=False)
                                    files += 1
                                contents[f'{label}/'] = files
                            manifest = {'format': 1, 'kind': kind, 'created_at': started.isoformat(), 'db_revision': revision, 'panel_home': bool(settings.PANEL_HOME.strip()), 'contents': contents}
                            raw = json.dumps(manifest, ensure_ascii=False, indent=2).encode('utf-8')
                            info = tarfile.TarInfo(MANIFEST_MEMBER)
                            info.size = len(raw)
                            info.mtime = int(started.timestamp())
                            tar.addfile(info, io.BytesIO(raw))
                        os.replace(part, final)
                    finally:
                        part.unlink(missing_ok=True)
                try:
                    os.chmod(final, 384)
                except OSError:
                    pass
                logger.info(f'[Backup] {name}: {final.stat().st_size // 1024} KB in {(_now() - started).total_seconds():.1f}s')
                return BackupFile(name, kind, started, final.stat().st_size)
def read_manifest(path: Path) -> Dict[str, Any]:
    with tarfile.open(path, 'r:gz') as tar:
        try:
            member = tar.extractfile(MANIFEST_MEMBER)
        except KeyError:
            member = None
        if member is None:
            raise BackupError(tr('{name}: это не бэкап панели (нет {MANIFEST_MEMBER})', name=path.name, MANIFEST_MEMBER=MANIFEST_MEMBER))
        else:
            return json.loads(member.read().decode('utf-8'))
def _safe_members(tar: tarfile.TarFile) -> List[tarfile.TarInfo]:
    members = []
    for m in tar.getmembers():
        parts = Path(m.name).parts
        if m.name.startswith(('/', '\\')) or '..' in parts or (not m.isfile() and (not m.isdir())):
            raise BackupError(tr('Подозрительный файл в архиве: {name}', name=m.name))
        else:
            members.append(m)
    return members
def _current_keys() -> Dict[str, str]:
    return {name: str(getattr(settings, name, '') or '') for name in SECRET_NAMES}
def restore(source: Path, make_safety_copy: bool=True) -> Dict[str, Any]:
    # ***<module>.restore: Failure: Different control flow
    if not source.is_file():
        raise BackupError(tr('Нет файла {source}', source=source))
    else:
        db = database_path()
        plain_db = source.name.endswith('.db')
        with tempfile.TemporaryDirectory(dir=db.parent, prefix='.restore-') as tmp:
            work = Path(tmp)
            if plain_db:
                shutil.copyfile(source, work / DB_MEMBER)
                manifest = {'kind': 'pre-update', 'contents': {DB_MEMBER: source.stat().st_size}}
            else:
                manifest = read_manifest(source)
                with tarfile.open(source, 'r:gz') as tar:
                    for m in _safe_members(tar):
                        tar.extract(m, work, **{'filter': 'data'} if hasattr(tarfile, 'data_filter') else {})
            restored_db = work / DB_MEMBER
            if not restored_db.is_file():
                raise BackupError(tr('В архиве нет базы'))
            else:
                con = sqlite3.connect(restored_db)
            try:
                check = con.execute('PRAGMA integrity_check').fetchone()[0]
            except:
                pass
            con.close()
            if check != 'ok':
                raise BackupError(tr('База в архиве повреждена (integrity_check: {item})', item=str(check)[:200]))
            else:
                env_plan = env_keys.plan(work, env_files(), SERVER_KEYS, settings.EDITION == 'windows', Path(settings.PANEL_HOME), _current_keys())
                safety = make_backup('pre-restore').name if make_safety_copy and db.exists() else None
                for suffix in ['-wal', '-shm']:
                    Path(str(db) + suffix).unlink(missing_ok=True)
                shutil.copyfile(restored_db, db)
                restored = [DB_MEMBER]
                env_keys.apply(env_plan)
                restored += env_plan.restored
                for label, root in [('state', Path(settings.DATA_DIR)), ('uploads', Path(settings.UPLOADS_DIR))]:
                    src = work / label
                    if src.is_dir():
                        for name in SHIPPED_FILES:
                            if _shipped_here(root):
                                (src / name).unlink(missing_ok=True)
                        shutil.copytree(src, root, dirs_exist_ok=True)
                        restored.append(f'{label}/')
        return {'restored': restored, 'safety_copy': safety, 'manifest': manifest}
def config() -> Dict[str, Any]:
    return {'BACKUP_ENABLED': bool(settings.BACKUP_ENABLED), 'BACKUP_KEEP': int(settings.BACKUP_KEEP), 'BACKUP_HOUR_MSK': int(settings.BACKUP_HOUR_MSK), 'BACKUP_WITH_UPLOADS': bool(settings.BACKUP_WITH_UPLOADS)}
def save_config(values: Dict[str, Any]) -> Dict[str, Any]:
    clean = {}
    for key, value in values.items():
        if key in ['BACKUP_ENABLED', 'BACKUP_WITH_UPLOADS']:
            clean[key] = bool(value)
        else:
            if key in SETTING_LIMITS:
                lo, hi = SETTING_LIMITS[key]
                try:
                    number = int(value)
                except (TypeError, ValueError):
                    raise BackupError(tr('{key}: нужно целое число', key=key)) from None
                if not lo <= number <= hi:
                    raise BackupError(tr('{key}: от {lo} до {hi}', key=key, lo=lo, hi=hi))
                else:
                    clean[key] = number
            else:
                raise BackupError(tr('Неизвестная настройка: {key}', key=key))
    for key, value in clean.items():
        setattr(settings, key, value)
        persist_env_var(key, str(value).lower() if isinstance(value, bool) else str(value))
    if 'BACKUP_KEEP' in clean:
        prune(clean['BACKUP_KEEP'])
    return config()
def next_run(now: Optional[datetime]=None, items: Optional[List[BackupFile]]=None) -> Optional[datetime]:
    if not settings.BACKUP_ENABLED:
        return
    else:
        now = (now or _now()).astimezone(MSK)
        at = now.replace(hour=int(settings.BACKUP_HOUR_MSK), minute=0, second=0, microsecond=0)
        if has_daily_for(now.date(), items):
            return at + timedelta(days=1)
        else:
            return max(at, now)
def has_daily_for(day, items: Optional[List[BackupFile]]=None) -> bool:
    src = list_backups() if items is None else items
    return any((b.kind == 'daily' and b.created_at.astimezone(MSK).date() == day for b in src))
def due(now: Optional[datetime]=None) -> bool:
    if not settings.BACKUP_ENABLED:
        return False
    else:
        now = (now or _now()).astimezone(MSK)
        return now.hour >= int(settings.BACKUP_HOUR_MSK) and (not has_daily_for(now.date()))
class PanelBackup:
    _task: Optional['asyncio.Task[Any]'] = None
    _loop_task: Optional['asyncio.Task[Any]'] = None
    state: Dict[str, Any] = {'running': False, 'last_ok_at': None, 'last_error': None, 'last_error_at': None}
    _alerted: set = set()
    @classmethod
    def running(cls) -> bool:
        return cls._task is not None and (not cls._task.done())
    @classmethod
    async def run_once(cls, kind: str='manual') -> Dict[str, Any]:
        # irreducible cflow, using cdg fallback
        # ***<module>.PanelBackup.run_once: Failure: Compilation Error
        cls.state['running'] = True
            made = await asyncio.to_thread(make_backup, kind)
            removed = await asyncio.to_thread(prune, int(settings.BACKUP_KEEP))
            cls.state.update(last_ok_at=_now().isoformat(), last_error=None, last_error_at=None)
            result = {'ok': True, 'backup': made.as_dict(), 'removed': removed}
            result['offsite'] = await cls._offsite(made)
            return result
                cls.state['running'] = False
                except Exception as e:
                        text = str(e) if isinstance(e, BackupError) else f'{type(e).__name__}: {e}'
                        logger.error(f'[Backup] {kind} failed: {text}')
                        cls.state.update(last_error=text[:500], last_error_at=_now().isoformat())
                        await cls._alert(text)
                        return {'ok': False, 'error': text}
    @classmethod
    async def _offsite(cls, made: 'BackupFile') -> Optional[Dict[str, Any]]:
        # irreducible cflow, using cdg fallback
        # ***<module>.PanelBackup._offsite: Failure: Compilation Error
        from app.services import offsite_backup
        if not offsite_backup.enabled():
            return
            return await asyncio.to_thread(offsite_backup.run_after_backup, backups_dir() / made.name)
                except Exception as e:
                        text = str(e) if isinstance(e, offsite_backup.OffsiteError) else f'{type(e).__name__}: {e}'
                        logger.error(f'[Backup] off-site copy failed: {text}')
                        offsite_backup.state.update(last_error=text[:500], last_error_at=_now().isoformat())
                        await cls._alert(text, key='offsite')
                        return {'error': text}
    @classmethod
    async def _alert(cls, text: str, key: str='backup') -> None:
        day = f'{key}:{_now().astimezone(MSK).date().isoformat()}'
        if day in cls._alerted:
            return
        else:
            cls._alerted.add(day)
            try:
                from app.services.telegram_notifier import TOPIC_INFO, TelegramNotifier
                title = tr('Копия бэкапа вне сервера не сохранилась</b> (архив на сервере есть)') if key == 'offsite' else tr('Бэкап панели не сделан</b>')
                await TelegramNotifier.send_message(tr('❌ <b>{title}\n{text}\n\nНастройки → Бэкапы', title=title, text=text), topic=TOPIC_INFO)
            except Exception as e:
                logger.warning(f'[Backup] Telegram alert failed: {e}')
                return
    @classmethod
    def trigger(cls, kind: str='manual') -> bool:
        if cls.running():
            return False
        else:
            cls._task = spawn(cls.run_once(kind), name='panel_backup')
            return True
    @classmethod
    async def _loop(cls) -> None:
        # irreducible cflow, using cdg fallback
        # ***<module>.PanelBackup._loop: Failure: Compilation Error
        await asyncio.sleep(STARTUP_DELAY.total_seconds())
            try:
                if not cls.running() and await asyncio.to_thread(due):
                        cls.trigger('daily')
            except Exception as e:
                logger.warning(f'[Backup] schedule check failed: {e}')
                await asyncio.sleep(CHECK_EVERY.total_seconds())
    @classmethod
    async def start(cls) -> None:
        if cls._loop_task is None or cls._loop_task.done():
            cls._loop_task = spawn(cls._loop(), name='panel_backup_scheduler')
    @classmethod
    async def stop(cls) -> None:
        if cls._loop_task is not None and (not cls._loop_task.done()):
                cls._loop_task.cancel()
        cls._loop_task = None
    @classmethod
    def status(cls) -> Dict[str, Any]:
        # ***<module>.PanelBackup.status: Failure: Different control flow
        items = list_backups()
        nxt = next_run(items=items)
        return {**config(), 'running': cls.running(), 'last_ok_at': cls.state['last_ok_at'], 'last_error': cls.state['last_error'], 'last_error_at': cls.state['last_error_at'], 'next_run_at': nxt.isoformat() if nxt else None, 'folder': str(backups_dir()), 'disk_free': disk_free(), 'needed': _safe_needed(), 'docker': bool(settings.PANEL_HOME.strip()) and settings.EDITION != 'windows', 'items': settings.EDITION, 'offsite': _offsite_config()}
def _offsite_config() -> Dict[str, Any]:
    from app.services import offsite_backup
    return offsite_backup.config()
def _safe_needed() -> Optional[int]:
    try:
        return needed_bytes()
    except Exception:
        return None