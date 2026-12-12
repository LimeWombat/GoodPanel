# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/manage_backup.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import argparse
import getpass
import os
import sys
from pathlib import Path
from app.services import offsite_backup
from app.services import panel_backup as pb
def _mb(size: int) -> str:
    return f'{size / 1048576:.1f} МБ'
def cmd_list() -> int:
    items = pb.list_backups()
    if not items:
        print(f'Бэкапов нет ({pb.backups_dir()})')
        return 0
    else:
        for b in items:
            print(f'{b.name:60} {b.kind:12} {b.created_at.astimezone(pb.MSK):%d.%m.%Y %H:%M} МСК  {_mb(b.size)}')
        return 0
def cmd_create() -> int:
    made = pb.make_backup('manual')
    pb.prune(int(pb.settings.BACKUP_KEEP))
    print(f'Готово: {made.name} ({_mb(made.size)})')
    return 0
def cmd_snapshot() -> int:
    print(pb.make_snapshot())
    return 0
def _source(arg: str | None) -> Path:
    if arg:
        path = Path(arg)
        if path.is_file():
            return path
        else:
            return pb.backup_file(arg)
    else:
        archives = [b for b in pb.list_backups() if b.kind in ['daily', 'manual']]
        if not archives:
            raise pb.BackupError(f'Бэкапов нет ({pb.backups_dir()})')
        else:
            return pb.backups_dir() / archives[0].name
def _password() -> str:
    env = os.environ.get('PANEL_BACKUP_PASSWORD')
    if env:
        return env
    else:
        if not sys.stdin.isatty():
            raise pb.BackupError('Нужен пароль бэкапов: запустите в терминале или задайте PANEL_BACKUP_PASSWORD')
        else:
            return getpass.getpass('Пароль бэкапов: ')
def cmd_offsite_list() -> int:
    items = offsite_backup.list_remote()
    if not items:
        print('В хранилище копий нет')
    for c in items:
        print(f"{c['name']:68} {c['kind']:12} {_mb(c['size'])}")
    return 0
def cmd_decrypt(path: str) -> int:
    enc = Path(path)
    if not enc.is_file():
        raise pb.BackupError(f'Нет файла {enc}')
    else:
        out = offsite_backup.decrypt(enc, enc.parent, _password())
        print(f'Готово: {out}')
        return 0
def cmd_restore(arg: str | None, yes: bool, offsite: bool=False) -> int:
    if offsite:
        print('Скачиваю копию из хранилища…')
        source = offsite_backup.fetch(arg, pb.backups_dir(), _password())
        print(f'Расшифровано: {source.name}')
    else:
        if arg and arg.endswith(offsite_backup.SUFFIX):
            enc = Path(arg) if Path(arg).is_file() else pb.backups_dir() / Path(arg).name
            if not enc.is_file():
                raise pb.BackupError(f'Нет файла {arg}')
            else:
                source = offsite_backup.decrypt(enc, pb.backups_dir(), _password())
        else:
            source = _source(arg)
    if not source.name.endswith('.db'):
        m = pb.read_manifest(source)
        print(f"Архив: {source.name}\nСделан: {m.get('created_at')}  вид: {m.get('kind')}  ревизия базы: {m.get('db_revision')}")
    print(f'Будет заменено: база, настройки (.env), файлы панели — из {source.name}.')
    if not yes:
        if not sys.stdin.isatty():
            print('Подтвердите: --yes')
            return 2
        else:
            if input('Продолжить? [y/N] ').strip().lower() not in ['y', 'yes', 'д', 'да']:
                print('Отменено')
                return 1
    result = pb.restore(source)
    if result['safety_copy']:
        print(f"Прежнее состояние сохранено: {result['safety_copy']}")
    print('Восстановлено: ' + ', '.join(result['restored']))
    return 0
def main() -> int:
    parser = argparse.ArgumentParser(description='Бэкапы панели')
    sub = parser.add_subparsers(dest='command', required=True)
    sub.add_parser('list', help='Список бэкапов')
    sub.add_parser('create', help='Сделать бэкап сейчас')
    sub.add_parser('snapshot', help='Снимок одной базы перед обновлением (pre-update-*.db), печатает имя')
    rp = sub.add_parser('restore', help='Восстановить (панель должна быть остановлена)')
    rp.add_argument('name', nargs='?', help='Имя бэкапа или путь к файлу; пусто = самый новый')
    rp.add_argument('--yes', action='store_true', help='Без вопроса')
    rp.add_argument('--offsite', action='store_true', help='Из хранилища вне сервера (спросит пароль бэкапов)')
    sub.add_parser('offsite-list', help='Копии в хранилище вне сервера')
    dp = sub.add_parser('decrypt', help='Расшифровать скачанную копию .enc (спросит пароль бэкапов)')
    dp.add_argument('path')
    args = parser.parse_args()
    try:
        if args.command == 'list':
            return cmd_list()
        else:
            if args.command == 'create':
                return cmd_create()
            else:
                if args.command == 'snapshot':
                    return cmd_snapshot()
                else:
                    if args.command == 'offsite-list':
                        return cmd_offsite_list()
                    else:
                        if args.command == 'decrypt':
                            return cmd_decrypt(args.path)
                        else:
                            return cmd_restore(args.name, args.yes, args.offsite)
    except (pb.BackupError, offsite_backup.OffsiteError) as e:
        print(f'Ошибка: {e}', file=sys.stderr)
        return 1
if __name__ == '__main__':
    sys.exit(main())