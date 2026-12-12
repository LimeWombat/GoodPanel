# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/manage_update.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import argparse
import sys
from app.services import panel_update as pu
def _progress(got: int, size: int) -> None:
    total = f' из {size / 1048576:.0f}' if size else ''
    print(f'  скачано {got / 1048576:.0f}{total} МБ', file=sys.stderr, flush=True)
def main(argv: list) -> int:
    # ***<module>.main: Failure: Different control flow
    p = argparse.ArgumentParser(prog='python -m app.manage_update')
    p.add_argument('cmd', choices=['check', 'fetch'])
    a = p.parse_args(argv)
    try:
        if a.cmd == 'check':
            offer = pu.latest()
            print(f"Доступна {offer['version']} ({offer['size'] / 1048576:.0f} МБ)")
            if offer.get('notes'):
                print(offer['notes'])
        else:
            root = pu.fetch(progress=_progress)
            print(root.relative_to(pu.settings.PANEL_HOME).as_posix())
            return 0
    except pu.NoUpdate as e:
        print(str(e), file=sys.stderr)
        return pu.NO_UPDATE
    except pu.UpdateError as e:
        print(f'Ошибка: {e}', file=sys.stderr)
        return 1
    return 0
if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))