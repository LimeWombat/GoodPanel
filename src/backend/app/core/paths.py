# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/core/paths.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from pathlib import Path
from typing import Optional
from sqlalchemy.engine import make_url
from app.core.config import settings
BACKEND_DIR = Path(__file__).resolve().parents[2]
SHIPPED_DATA_DIR = BACKEND_DIR / 'data'
SHIPPED_FILES = ('key_ru_verdicts.json', 'gift_lot_kinds.json', 'delivery_templates.json')
def shipped_file(name: str) -> Path:
    return SHIPPED_DATA_DIR / name
def nova_cache_dir() -> Path:
    return Path(settings.CACHE_DIR) / 'nova_gifts'
def sqlite_file(database_url: str) -> Optional[str]:
    url = make_url(database_url)
    return url.database if url.drivername.startswith('sqlite') and url.database not in (None, '', ':memory:') else None