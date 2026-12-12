# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/licence_grants.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from app.core.config import settings
from app.services import licence
def given_by_name(module: str) -> bool:
    if not settings.LICENCE_REQUIRED:
        return False
    else:
        s = licence.status()
        return s['state'] == 'active' and module in s['modules']