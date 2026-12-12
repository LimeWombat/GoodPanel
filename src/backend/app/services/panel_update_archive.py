# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/panel_update_archive.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import shutil
import zipfile
from pathlib import Path
from typing import Callable, Dict, List, Tuple, Type
from app.core import release_key
from app.core.i18n import tr
_SUMS_LIMIT = 10485760
_SIG_LIMIT = 4096
_VERSION_LIMIT = 256
_CHUNK_BYTES = 65536
_SYMLINK_MODE = 40960
def _read_member_bounded(z: zipfile.ZipFile, info: zipfile.ZipInfo, limit: int, error_cls: Type[Exception]) -> bytes:
    buf = bytearray()
    with z.open(info, 'r') as src:
        while (chunk := src.read(_CHUNK_BYTES)):
            if len(buf) + len(chunk) > limit:
                raise error_cls(tr('Файл обновления устроен не так, как ждали — не устанавливаю'))
            buf.extend(chunk)
    return bytes(buf)
def _validate_entries(infos: List[zipfile.ZipInfo], folder: str, error_cls: Type[Exception]) -> Dict[str, zipfile.ZipInfo]:
    # ***<module>._validate_entries: Failure: Different control flow
    names = [i.filename for i in infos]
    if infos and (len(names) != len(set(names)) or any((i.filename.split('/')[0] != folder or '\\' in i.filename or '..' in i.filename.split('/') or (i.external_attr >> 16 & 61440 == _SYMLINK_MODE) for i in infos))):
        raise error_cls(tr('Файл обновления устроен не так, как ждали — не устанавливаю'))
    else:
        return {i.filename: i for i in infos}
def _check_manifest(sums_text: str, by_name: Dict[str, zipfile.ZipInfo], folder: str, required: Tuple[str, ...], error_cls: Type[Exception]) -> None:
    sums = {}
    for line in sums_text.splitlines():
        if line.strip():
            digest, name = line.split(maxsplit=1)
            rel = name.lstrip('*')
            if '..' in rel.split('/'):
                raise error_cls(tr('{name} в обновлении повреждён — не устанавливаю', name=rel))
            else:
                sums[rel] = digest
    for req in required:
        if req not in sums:
            raise error_cls(tr('В обновлении нет {name}', name=req))
    prefix = f'{folder}/'
    for full_name in by_name:
        rel = full_name[len(prefix):]
        if rel not in sums and rel not in ['SHA256SUMS', 'SHA256SUMS.sig']:
                raise error_cls(tr('В обновлении лишний файл {rel} — не устанавливаю', rel=rel))
def unpack_zip(zip_path: Path, dest: Path, version: str, *, required: Tuple[str, ...], max_unpacked_bytes: int, error_cls: Type[Exception], verify_release: Callable[[Path, str, Tuple[str, ...], bool], None]) -> Path:
    folder = f'sellerist-{version}'
    with zipfile.ZipFile(zip_path) as z:
        infos = [i for i in z.infolist() if not i.is_dir()]
        by_name = _validate_entries(infos, folder, error_cls)
        if sum((i.file_size for i in infos)) > max_unpacked_bytes:
            raise error_cls(tr('Файл обновления устроен не так, как ждали — не устанавливаю'))
        else:
            sums_info = by_name.get(f'{folder}/SHA256SUMS')
            sig_info = by_name.get(f'{folder}/SHA256SUMS.sig')
            ver_info = by_name.get(f'{folder}/VERSION')
            if not sums_info or not sig_info:
                raise error_cls(tr('Обновление не подписано разработчиком — не устанавливаю, напишите в поддержку'))
            else:
                if not ver_info:
                    raise error_cls(tr('Файл обновления устроен не так, как ждали — не устанавливаю'))
                else:
                    sums_bytes = _read_member_bounded(z, sums_info, _SUMS_LIMIT, error_cls)
                    sig_bytes = _read_member_bounded(z, sig_info, _SIG_LIMIT, error_cls)
                    ver_bytes = _read_member_bounded(z, ver_info, _VERSION_LIMIT, error_cls)
                    if not release_key.signature_ok(sums_bytes, sig_bytes.decode('utf-8')):
                        raise error_cls(tr('Подпись обновления не сходится — не устанавливаю, напишите в поддержку'))
                    else:
                        if ver_bytes.decode('utf-8').strip() != version:
                            raise error_cls(tr('Версия внутри файла обновления не та — не устанавливаю'))
                        else:
                            _check_manifest(sums_bytes.decode('utf-8'), by_name, folder, required, error_cls)
                            dest_resolved = dest.resolve()
                            total_written = 0
        try:
            for info in infos:
                target = (dest / info.filename).resolve()
                if not target.is_relative_to(dest_resolved):
                    raise error_cls(tr('Файл обновления устроен не так, как ждали — не устанавливаю'))
                else:
                    target.parent.mkdir(parents=True, exist_ok=True)
                    with z.open(info, 'r') as src, target.open('wb') as dst:
                        while (chunk := src.read(_CHUNK_BYTES)):
                            total_written += len(chunk)
                            if total_written > max_unpacked_bytes:
                                raise error_cls(tr('Файл обновления устроен не так, как ждали — не устанавливаю'))
                            dst.write(chunk)
        except BaseException:
            shutil.rmtree(dest / folder, ignore_errors=True)
            raise
    root = dest / folder
    verify_release(root, version, required, True)
    return root