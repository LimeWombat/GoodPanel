# Откуда взялись исходники в `sources/`

В релизе [`v2026.12.06-b1476542b`](../../releases/tag/v2026.12.06-b1476542b) лежат два ассета:

- `sellerist-panel.tar.gz` — установочный кит (он же в `release/`);
- `panel-image.tar` — OCI-образ панели `prodajnich-panel:2026.12.06-b1476542b`.

Исходников в архиве нет — только собранный образ. `sources/` получен из образа.

## Как распаковано

```bash
gh release download v2026.12.06-b1476542b -R LimeWombat/GoodPanel -p panel-image.tar
mkdir img && tar xf panel-image.tar -C img       # OCI layout: index.json + blobs/
# применить все слои по порядку из index.json -> manifest -> layers
# внутри образа приложение лежит в /app:
#   /app/backend   FastAPI на Python 3.12
#   /app/frontend  собранный фронтенд
#   /app/requirements.txt
```

## Что внутри `sources/backend`

| Что | Как получено |
| --- | --- |
| `alembic/` (58 файлов, включая `versions/`) | настоящие `.py` из образа, не тронуты |
| `app/main.py`, `app/core/build_integrity.py`, `app/api/v1/licence.py`, `app/services/licence.py` | настоящие `.py` из образа |
| остальные 464 модуля `app/**` | декомпилированы из `.pyc` (Python 3.12) через [PyLingual](https://github.com/syssec-utd/pylingual) |

Команда декомпиляции (по каталогам, чтобы имена не сталкивались):

```bash
pylingual -q -o sources/backend/app/api/v1 img/rootfs/app/backend/app/api/v1/*.pyc
# затем decompiled_*.py -> *.py
```

## Точность декомпиляции

- 526 файлов `.py`, ~66 тыс. строк.
- Синтаксически валидны 353 файла. В 173 файлах есть участки с неверным
  контролем потока (чаще всего длинные `async`-функции и генераторы) — в таких
  местах стоит комментарий вида
  `# ***<module>.<функция>: Failure: Different control flow`,
  код рядом может быть перепутан (например, ключи словаря).
- Компилировать и запускать эту копию вместо образа не стоит: рабочий эталон —
  `panel-image.tar`. `sources/` нужен для чтения логики, правок и патчей.

## Фронтенд

`sources/frontend/dist` — то, что реально в образе: `index.html` и
минифицированные бандлы Vite. Исходников TypeScript/React в образе нет;
имена компонентов видны только по чанкам (`OrdersPage-*.js` и т.п.).

## Чего в образе нет вовсе

Модули поставщиков (Nova Gifts, Dessly, пополнение, клонирование лотов) в
клиентскую сборку не попали — их вырезал разработчик. Восстановить их из образа
нельзя, в `sources/` они отсутствуют.

## Права

Код принадлежит разработчику Sellerist. Здесь он опубликован как часть
неофициального форка для изучения и доработки; гарантий нет.
