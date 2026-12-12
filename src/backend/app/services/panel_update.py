# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/panel_update.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import json
import re
import shutil
import tarfile
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from app.core import release_key
from app.core.config import settings
from app.core.i18n import tr
from app.services import licence
from app.services.panel_update_archive import unpack_zip
REQUEST = 'update-request'
STATUS = 'update-status.json'
AGENT = '.update-agent'
LOG = 'update.log'
STUCK_AFTER = timedelta(minutes=40)
RUN_STATES = ('requested', 'running')
UPDATE_NEEDS_BYTES = int(805306368.0)
WINDOWS_NEEDS_BYTES = int(536870912.0)
class UpdateError(Exception):
    pass
def _home() -> Optional[Path]:
    home = (settings.PANEL_HOME or '').strip()
    return Path(home) if home else None
def _read_json(path: Path) -> Optional[Dict[str, Any]]:
    try:
        data = json.loads(path.read_text(encoding='utf-8'))
        return data if isinstance(data, dict) else None
    except (OSError, ValueError):
        return None
def _time(value: Any) -> Optional[datetime]:
    try:
        t = datetime.fromisoformat(str(value))
    except ValueError:
        return None
    if t.tzinfo:
        return t
    else:
        return t.replace(tzinfo=timezone.utc)
def _panel_dir(home: Path) -> str:
    try:
        text = (home / AGENT).read_text(encoding='utf-8').strip()
    except OSError:
        return '/opt/panel'
    return text if re.fullmatch('/[\\w./-]{1,200}', text) else '/opt/panel'
def _run(home: Path) -> Optional[Dict[str, Any]]:
    run = _read_json(home / STATUS)
    if not run:
        return
    else:
        started = _time(run.get('started_at') or run.get('at'))
        if run.get('state') in RUN_STATES and started and (datetime.now(timezone.utc) - started > STUCK_AFTER):
                    run = {**run, **{'state': 'stuck'}}
        return run
def log_tail(lines: int=40) -> List[str]:
    home = _home()
    if home is None:
        return []
    else:
        try:
            text = (home / LOG).read_text(encoding='utf-8', errors='replace')
        except OSError:
            return []
        return [re.sub('\\x1b\\[[0-9;]*m', '', line) for line in text.splitlines()[-lines:]]
def disk() -> Optional[Dict[str, int]]:
    home = _home()
    if home is None:
        return
    else:
        try:
            free = shutil.disk_usage(home).free
        except OSError:
            return None
        return {'free': free, 'need': _need_bytes()}
def _need_bytes() -> int:
    if settings.EDITION != 'windows':
        return UPDATE_NEEDS_BYTES
    else:
        offer = licence.offered_update()
        size = int((offer or {}).get('size') or 0)
        return max(WINDOWS_NEEDS_BYTES, size * 2 + 268435456)
def status() -> Dict[str, Any]:
    # ***<module>.status: Failure: Different control flow
    home = _home()
    managed = home is not None
    panel_dir = _panel_dir(home) if home else '/opt/panel'
    run = _run(home) if home else None
    return {'managed': managed, 'edition': settings.EDITION, 'current': settings.PANEL_VERSION, 'available': licence.offered_update() if managed else None, 'checked_at': licence._read_state().get('checked_at') if managed else None, 'agent': f'sudo bash {panel_dir}/update.sh', 'command': disk(), 'disk': run, 'run': run.get('state') if run and run.get('state') in ['failed', 'rolled_back', 'stuck'] else []}
def request() -> Dict[str, Any]:
    home = _home()
    if home is None:
        raise UpdateError(tr('Эта панель запущена из исходного кода — она обновляется своим скриптом выкладки'))
    else:
        if settings.EDITION == 'windows' and (not (home / AGENT).is_file()):
            raise UpdateError(tr('Обновление делает приложение Sellerist на этом ПК — закройте его в трее и откройте снова'))
        else:
            if not (home / AGENT).is_file():
                raise UpdateError(tr('На сервере не включено обновление из панели — выполните там: sudo bash {_panel_dir}/update.sh (после этого кнопка заработает)', _panel_dir=_panel_dir(home)))
            else:
                offer = licence.offered_update()
                if offer is None:
                    raise UpdateError(tr('Новой версии нет — у вас последняя. «Проверить сейчас» спросит сервер ещё раз'))
                else:
                    if not offer.get('allowed'):
                        raise UpdateError(offer.get('why_not') or tr('Обновление сейчас недоступно'))
                    else:
                        run = _run(home)
                        if run and run.get('state') in RUN_STATES:
                            raise UpdateError(tr('Обновление уже идёт'))
                        else:
                            room = disk()
                            if room and room['free'] < room['need'] and (settings.EDITION == 'windows'):
                                raise UpdateError(tr('Мало места на диске: свободно {amount:.1f} ГБ, для обновления нужно {amount2:.1f} ГБ. Освободите место (корзина, «Очистка диска») и нажмите «Обновить» ещё раз', amount=room['free'] / 1073741824, amount2=room['need'] / 1073741824))
                            else:
                                if room and room['free'] < room['need']:
                                    raise UpdateError(tr('Мало места на диске: свободно {amount:.1f} ГБ, для обновления нужно {amount2:.1f} ГБ. Освободите место на сервере: docker image prune -a, apt clean', amount=room['free'] / 1073741824, amount2=room['need'] / 1073741824))
                                else:
                                    now = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
                                    tmp = home / f'{STATUS}.tmp'
                                    tmp.write_text(json.dumps({'state': 'requested', 'message': tr('Ждёт запуска на этом ПК') if settings.EDITION == 'windows' else tr('Ждёт запуска на сервере'), 'version': offer['version'], 'from': settings.PANEL_VERSION, 'at': now, 'started_at': now}, ensure_ascii=False), encoding='utf-8')
                                    tmp.replace(home / STATUS)
                                    (home / REQUEST).write_text(now + '\n', encoding='utf-8')
                                    return status()
UPDATES_DIR = 'updates'
NO_UPDATE = 3
DOWNLOAD_TIMEOUT = 60.0
class NoUpdate(Exception):
    pass
def _hub(path: str) -> str:
    return f"{settings.HUB_URL.rstrip('/')}{path}"
def _ask() -> Dict[str, Any]:
    key = str(settings.LICENCE_KEY or '').strip()
    if not key:
        raise UpdateError(tr('В панели нет ключа подписки — впишите его в «Настройки → Подписка»'))
    else:
        return {'key': key, 'install_id': licence.install_id(), 'version': settings.PANEL_VERSION, 'edition': settings.EDITION}
def _detail(res: Any) -> str:
    try:
        return str(res.json().get('detail') or '')
    except ValueError:
        return ''
def latest() -> Dict[str, Any]:
    import httpx
    try:
        res = httpx.post(_hub('/v1/releases/latest'), json=_ask(), headers=licence.hub_headers(), timeout=30.0)
    except httpx.HTTPError as e:
        raise UpdateError(tr('Сервер обновлений недоступен ({type_name})', type_name=type(e).__name__)) from e
    if res.status_code != 200:
        raise UpdateError(_detail(res) or tr('Сервер обновлений ответил {status_code}', status_code=res.status_code))
    else:
        offer = res.json().get('update')
        if not offer:
            raise NoUpdate(tr('Новее версии нет'))
        else:
            if not offer.get('allowed'):
                raise UpdateError(offer.get('why_not') or tr('Обновление сейчас недоступно'))
            else:
                if not licence.RELEASE_VERSION.match(str(offer.get('version') or '')) or not re.fullmatch('[0-9a-f]{64}', str(offer.get('sha256') or '')):
                    raise UpdateError(tr('Сервер обновлений прислал непонятный ответ'))
                else:
                    return offer
def _sha256_file(path: Path) -> str:
    # ***<module>._sha256_file: Failure: Compilation Error
    import hashlib
    h = hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda /: f.read(1048576), b''):
            h.update(chunk)
    return h.hexdigest()
DOCKER_FILES = ('panel-image.tar.gz', 'update.sh', 'docker-compose.yml')
WINDOWS_FILES = ('payload/python/pythonw.exe', 'payload/desktop/sellerist_desktop/__main__.py', 'payload/app/backend/app/main.py')
MAX_UNPACKED_BYTES = 3221225472
def _verify_release(root: Path, version: str, required: Tuple[str, ...], nested: bool) -> None:
    sig = root / 'SHA256SUMS.sig'
    if not sig.is_file() or not (root / 'SHA256SUMS').is_file():
        raise UpdateError(tr('Обновление не подписано разработчиком — не устанавливаю, напишите в поддержку'))
    else:
        if not release_key.signature_ok((root / 'SHA256SUMS').read_bytes(), sig.read_text(encoding='utf-8')):
            raise UpdateError(tr('Подпись обновления не сходится — не устанавливаю, напишите в поддержку'))
        else:
            if (root / 'VERSION').read_text(encoding='utf-8').strip() != version:
                raise UpdateError(tr('Версия внутри файла обновления не та — не устанавливаю'))
            else:
                sums = {}
                for line in (root / 'SHA256SUMS').read_text(encoding='utf-8').splitlines():
                    if line.strip():
                        digest, name = line.split(maxsplit=1)
                        sums[name.lstrip('*')] = digest
                for name in required:
                    if name not in sums:
                        raise UpdateError(tr('В обновлении нет {name}', name=name))
                for name, digest in sums.items():
                    path = root / name
                    if not nested and '/' in name or '..' in name.split('/') or (not path.is_file()) or (_sha256_file(path) != digest):
                        raise UpdateError(tr('{name} в обновлении повреждён — не устанавливаю', name=name))
                for path in root.rglob('*'):
                    rel = path.relative_to(root).as_posix()
                    if path.is_file() and rel not in sums and (rel not in ['SHA256SUMS', 'SHA256SUMS.sig']):
                                raise UpdateError(tr('В обновлении лишний файл {rel} — не устанавливаю', rel=rel))
def _unpack(tar_path: Path, dest: Path, version: str) -> Path:
    folder = f'panel-{version}'
    with tarfile.open(tar_path) as tar:
        names = tar.getnames()
        if not names or any((n.split('/')[0] != folder for n in names)):
            raise UpdateError(tr('Файл обновления устроен не так, как ждали — не устанавливаю'))
        else:
            tar.extractall(dest, filter='data')
    root = dest / folder
    _verify_release(root, version, DOCKER_FILES, nested=False)
    return root
def _unpack_zip(zip_path: Path, dest: Path, version: str) -> Path:
    return unpack_zip(zip_path, dest, version, required=WINDOWS_FILES, max_unpacked_bytes=MAX_UNPACKED_BYTES, error_cls=UpdateError, verify_release=_verify_release)
def fetch(progress: Any=None) -> Path:
    import shutil
    home = _home()
    if home is None:
        raise UpdateError(tr('PANEL_HOME не задан — это не установка из образа'))
    else:
        offer = latest()
        dest = home / UPDATES_DIR
        if dest.exists():
            shutil.rmtree(dest)
        dest.mkdir(parents=True)
        size = int(offer.get('size') or 0)
        need = size * 2 + 268435456
        free = shutil.disk_usage(dest).free
        if free < need:
            raise UpdateError(tr('Мало места на диске: свободно {amount:.1f} ГБ, нужно около {amount2:.1f} ГБ', amount=free / 1073741824, amount2=need / 1073741824))
        else:
            try:
                return _download(offer, dest, progress)
            except BaseException:
                shutil.rmtree(dest, ignore_errors=True)
                raise
def _download(offer: Dict[str, Any], dest: Path, progress: Any) -> Path:
    import httpx
    version = offer['version']
    size = int(offer.get('size') or 0)
    windows = settings.EDITION == 'windows'
    part = dest / (f'sellerist-win-{version}.zip.part' if windows else f'panel-{version}.tar.part')
    try:
        with httpx.stream('POST', _hub('/v1/releases/download'), json={**_ask(), 'version': version}, timeout=httpx.Timeout(DOWNLOAD_TIMEOUT, connect=20.0)) as res:
            if res.status_code != 200:
                res.read()
                raise UpdateError(_detail(res) or tr('Сервер обновлений ответил {status_code}', status_code=res.status_code))
            else:
                got = 0
                next_report = 0
                with part.open('wb') as f:
                    for chunk in res.iter_bytes(1048576):
                        f.write(chunk)
                        got += len(chunk)
                        if progress and got >= next_report:
                                progress(got, size)
                                next_report = got + 52428800
    except httpx.HTTPError as e:
        raise UpdateError(tr('Скачивание оборвалось ({type_name}) — запустите обновление ещё раз', type_name=type(e).__name__)) from e
    if size and part.stat().st_size != size:
        raise UpdateError(tr('Файл обновления скачался не целиком — запустите обновление ещё раз'))
    else:
        if _sha256_file(part) != offer['sha256']:
            raise UpdateError(tr('Файл обновления повреждён (контрольная сумма не сходится) — запустите ещё раз'))
        else:
            try:
                return (_unpack_zip if windows else _unpack)(part, dest, version)
            except (OSError, ValueError, zipfile.BadZipFile, tarfile.TarError) as e:
                raise UpdateError(tr('Файл обновления не распаковался: {e}', e=e)) from e
            finally:
                part.unlink(missing_ok=True)