# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/connectors/smm_pool.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from __future__ import annotations
import httpx
from app.core import client_pool
def _kwargs() -> dict:
    return {'timeout': httpx.Timeout(30.0, connect=10.0), 'follow_redirects': False, 'limits': httpx.Limits(max_connections=10, max_keepalive_connections=4)}
def pooled_client(host: str, address: str) -> httpx.AsyncClient:
    return client_pool.pooled_client(('smm-panel', host.lower(), address), _kwargs)