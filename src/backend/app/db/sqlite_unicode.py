# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/db/sqlite_unicode.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from typing import Any
def unicode_lower(value: Any) -> Any:
    if value is None or isinstance(value, bytes):
        return value
    else:
        return str(value).lower()
def install(dbapi_connection: Any) -> None:
    dbapi_connection.create_function('lower', 1, unicode_lower, deterministic=True)