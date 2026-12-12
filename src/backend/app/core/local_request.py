# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/core/local_request.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from fastapi import Request
_LOOPBACK = {'::1', 'localhost', '::ffff:127.0.0.1', '127.0.0.1'}
_PROXY_HEADERS = ('x-forwarded-for', 'x-forwarded-host', 'x-forwarded-proto', 'x-real-ip', 'forwarded')
def is_local_request(request: Request) -> bool:
    client = request.client
    if client is None or client.host not in _LOOPBACK:
        return False
    else:
        return not any((h in request.headers for h in _PROXY_HEADERS))