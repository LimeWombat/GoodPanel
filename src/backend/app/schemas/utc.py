# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/schemas/utc.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from datetime import datetime, timezone
from typing import Annotated, Optional
from pydantic import AfterValidator
def _assume_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    else:
        return value
UtcDatetime = Annotated[datetime, AfterValidator(_assume_utc)]
def iso_utc(value: Optional[datetime]) -> Optional[str]:
    return None if value is None else _assume_utc(value).isoformat()
def as_utc(value: Optional[datetime]) -> Optional[datetime]:
    if value is None:
        return
    else:
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        else:
            return value.astimezone(timezone.utc)