# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/core/net_safety.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from __future__ import annotations
global _pinned_async
import asyncio
import ipaddress
import re
import socket
from typing import Any, Iterable, List, Optional, Tuple, Type
from urllib.parse import urlsplit
import httpcore
import httpx
from app.core.i18n import tr, tr_key
PRIVATE_NET_MSG = tr_key('Хранилище: адрес ведёт во внутреннюю сеть')
_LOCAL_NAMES = {'metadata.google.internal', 'localhost.localdomain', 'localhost'}
_LOCAL_SUFFIXES = ('.localhost', '.local', '.internal', '.home', '.arpa')
def is_public_ip(raw: str) -> bool:
    try:
        ip = ipaddress.ip_address(raw.split('%', 1)[0])
    except ValueError:
        return False
    if isinstance(ip, ipaddress.IPv6Address):
        if ip.ipv4_mapped is not None:
            return ip.ipv4_mapped.is_global
        else:
            if ip.packed[:12] == b'\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00' and ip != ipaddress.IPv6Address('::1'):
                return ipaddress.IPv4Address(ip.packed[12:]).is_global
            else:
                if ip.sixtofour is not None and (not ip.sixtofour.is_global):
                    return False
    return ip.is_global
def validate_public_https_url(url: str, *, err_cls: Type[Exception]=ValueError) -> Tuple[str, int]:
    parsed = urlsplit(url)
    host = (parsed.hostname or '').strip().lower().rstrip('.')
    if parsed.scheme != 'https' or not host or parsed.username is not None or (parsed.password is not None):
        raise err_cls(tr('Хранилище: нужен публичный адрес https://'))
    else:
        if host in _LOCAL_NAMES or host.endswith(_LOCAL_SUFFIXES):
            raise err_cls(tr('Хранилище: локальный или внутренний адрес не разрешён'))
    try:
        ipaddress.ip_address(host.split('%', 1)[0])
    except ValueError:
        pass
    else:
        if not is_public_ip(host):
            raise err_cls(tr('Хранилище: приватный IP-адрес не разрешён'))
    try:
        port = parsed.port or 443
    except ValueError as e:
        raise err_cls(tr('Хранилище: некорректный порт в адресе')) from e
    return (host, port)
_METADATA_NAMES = {'metadata.google.internal', 'instance-data', 'metadata'}
_METADATA_IPS = {ipaddress.ip_address('169.254.169.254'), ipaddress.ip_address('fd00:ec2::254'), ipaddress.ip_address('100.100.100.200'), ipaddress.ip_address('168.63.129.16')}
_LINK_LOCAL = (ipaddress.ip_network('169.254.0.0/16'), ipaddress.ip_network('fe80::/10'))
_INTERNAL_SUFFIXES = ('.local', '.internal', '.lan', '.home', '.localhost', '.corp', '.intranet')
def _parse_ip(raw: str) -> Optional[Any]:
    raw = raw.split('%', 1)[0]
    try:
        return ipaddress.ip_address(raw)
    except ValueError:
        pass
    else:
        pass
    if re.fullmatch('[0-9a-fA-Fx.]+', raw):
        try:
            return ipaddress.IPv4Address(socket.inet_aton(raw))
        except OSError:
            return None
def is_metadata_address(raw: str) -> bool:
    host = raw.strip().lower().rstrip('.')
    if host in _METADATA_NAMES:
        return True
    else:
        ip = _parse_ip(host)
        if ip is None:
            return False
        else:
            if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
                    ip = ip.ipv4_mapped
            return ip in _METADATA_IPS or any((ip in net for net in _LINK_LOCAL if ip.version == net.version))
def looks_internal(url: str) -> bool:
    parsed = urlsplit(url)
    host = (parsed.hostname or '').lower().rstrip('.')
    if not host:
        return False
    else:
        if parsed.scheme == 'http':
            return True
        else:
            ip = _parse_ip(host)
            if ip is not None:
                return not is_public_ip(host)
            else:
                return '.' not in host or host.endswith(_INTERNAL_SUFFIXES)
def validate_internal_url(url: str, *, err_cls: Type[Exception]=ValueError) -> Tuple[str, int]:
    parsed = urlsplit(url)
    host = (parsed.hostname or '').strip().lower().rstrip('.')
    if parsed.scheme not in ('http', 'https') or not host or parsed.username is not None or (parsed.password is not None):
        raise err_cls(tr('Хранилище: нужен адрес http:// или https:// без логина и пароля'))
    else:
        if is_metadata_address(host):
            raise err_cls(tr('Хранилище: адрес служебного сервиса облака не разрешён'))
        else:
            try:
                port = parsed.port or (443 if parsed.scheme == 'https' else 80)
            except ValueError as e:
                raise err_cls(tr('Хранилище: некорректный порт в адресе')) from e
            return (host, port)
def resolve_not_metadata(host: str, port: int, *, err_cls: Type[Exception]=ValueError) -> None:
    try:
        infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except OSError:
        return None
    if any((is_metadata_address(str(i[4][0])) for i in infos)):
        raise err_cls(tr('Хранилище: адрес служебного сервиса облака не разрешён'))
def _checked_addresses(host: str, port: int) -> List[str]:
    try:
        infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except OSError as e:
        raise httpcore.ConnectError(f'cannot resolve host: {type(e).__name__}') from e
    addrs = [str(info[4][0]) for info in infos]
    if not addrs:
        raise httpcore.ConnectError('cannot resolve host')
    else:
        if any((is_metadata_address(a) for a in addrs)):
            raise UnsafeAddressError('host resolves to a cloud metadata address')
        else:
            return addrs
class InternalSyncBackend(httpcore.SyncBackend):
    # ***<module>.InternalSyncBackend: Failure: Different bytecode
    pass
    # return (None, None, None)
    def connect_tcp(self, host: str, port: int, timeout: Optional[float], local_address: Optional[str], socket_options: Optional[Iterable[Any]]) -> Any:
        last = None
        for addr in _checked_addresses(host, port):
            try:
                return super().connect_tcp(addr, port, timeout, local_address, socket_options)
            except httpcore.ConnectError as e:
                last = e
            else:
                pass
        raise last or httpcore.ConnectError('cannot connect')
class InternalTransport(httpx.HTTPTransport):
    def __init__(self, **kw: Any) -> None:
        super().__init__(trust_env=True, **kw)
        _pin(self, InternalSyncBackend())
def env_proxy_applies(url: str) -> bool:
    import urllib.request
    parsed = urlsplit(url)
    proxies = urllib.request.getproxies()
    if not proxies.get(parsed.scheme) and (not proxies.get('all')):
        return False
    else:
        return not urllib.request.proxy_bypass(parsed.hostname or '')
def resolve_public_host(host: str, port: int, *, err_cls: Type[Exception]=ValueError) -> None:
    try:
        infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except OSError as e:
        raise err_cls(tr('Хранилище недоступно: {type_name}', type_name=type(e).__name__)) from e
    if not infos:
        raise err_cls(tr('Хранилище: не удалось определить IP-адрес'))
    else:
        for info in infos:
            addr = str(info[4][0])
            if not is_public_ip(addr):
                raise err_cls(tr(PRIVATE_NET_MSG))
class UnsafeAddressError(httpcore.ConnectError):
    pass
def _public_addresses(host: str, port: int) -> List[str]:
    try:
        infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except OSError as e:
        raise httpcore.ConnectError(f'cannot resolve host: {type(e).__name__}') from e
    addrs = [str(info[4][0]) for info in infos]
    if not addrs:
        raise httpcore.ConnectError('cannot resolve host')
    else:
        if not all((is_public_ip(a) for a in addrs)):
            raise UnsafeAddressError('host resolves to a non-public address')
        else:
            return addrs
class PinnedSyncBackend(httpcore.SyncBackend):
    # ***<module>.PinnedSyncBackend: Failure: Different bytecode
    pass
    # return (None, None, None)
    def connect_tcp(self, host: str, port: int, timeout: Optional[float], local_address: Optional[str], socket_options: Optional[Iterable[Any]]) -> Any:
        last = None
        for addr in _public_addresses(host, port):
            try:
                return super().connect_tcp(addr, port, timeout, local_address, socket_options)
            except httpcore.ConnectError as e:
                last = e
            else:
                pass
        raise last or httpcore.ConnectError('cannot connect')
class PinnedAsyncBackend(httpcore.AnyIOBackend):
    # ***<module>.PinnedAsyncBackend: Failure: Different bytecode
    pass
    # return (None, None, None)
    async def connect_tcp(self, host: str, port: int, timeout: Optional[float], local_address: Optional[str], socket_options: Optional[Iterable[Any]]) -> Any:
        last = None
        for addr in await asyncio.to_thread(_public_addresses, host, port):
            try:
                return await super().connect_tcp(addr, port, timeout, local_address, socket_options)
            except httpcore.ConnectError as e:
                last = e
                pass
            else:
                pass
        raise last or httpcore.ConnectError('cannot connect')
def _pin(transport: Any, backend: Any) -> None:
    pool = transport._pool
    if not hasattr(pool, '_network_backend'):
        raise RuntimeError('httpcore pool has no _network_backend; cannot pin connections')
    else:
        pool._network_backend = backend
class PinnedTransport(httpx.HTTPTransport):
    def __init__(self, **kw: Any) -> None:
        super().__init__(**kw)
        _pin(self, PinnedSyncBackend())
class PinnedAsyncTransport(httpx.AsyncHTTPTransport):
    def __init__(self, **kw: Any) -> None:
        super().__init__(**kw)
        _pin(self, PinnedAsyncBackend())
class PinnedClient(httpx.Client):
    def __init__(self, **kw: Any) -> None:
        super().__init__(transport=PinnedTransport(), trust_env=False, **kw)
class PinnedAsyncClient(httpx.AsyncClient):
    def __init__(self, **kw: Any) -> None:
        super().__init__(transport=PinnedAsyncTransport(), trust_env=False, **kw)
_pinned_async: Optional[httpx.AsyncClient] = None
def get_pinned_async_client() -> httpx.AsyncClient:
    global _pinned_async
    if _pinned_async is None or _pinned_async.is_closed:
        _pinned_async = PinnedAsyncClient(timeout=httpx.Timeout(30.0, connect=10.0), follow_redirects=False, limits=httpx.Limits(max_connections=20, max_keepalive_connections=5))
    return _pinned_async
async def close_pinned_async_client() -> None:
    global _pinned_async
    if _pinned_async is not None and (not _pinned_async.is_closed):
            await _pinned_async.aclose()
    _pinned_async = None