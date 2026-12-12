# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/connectors/smm_url.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from __future__ import annotations
import asyncio
import ipaddress
import socket
from typing import Dict, List, Tuple
from urllib.parse import urlparse
from app.core.i18n import tr
_LOCAL_NAMES = frozenset({'ip6-localhost', 'localhost', 'ip6-loopback', 'localhost.localdomain'})
_LOCAL_SUFFIXES = ('.localhost', '.local', '.internal', '.localdomain', '.lan', '.home.arpa')
class UnsafePanelAddress(ValueError):
    pass
class UnresolvablePanelHost(ValueError):
    pass
def is_internal(addr: str) -> bool:
    ip = ipaddress.ip_address(addr.split('%', 1)[0])
    if isinstance(ip, ipaddress.IPv6Address):
        if ip.ipv4_mapped is not None:
            ip = ip.ipv4_mapped
        else:
            if ip.sixtofour is not None:
                ip = ip.sixtofour
    return ip.is_loopback or ip.is_private or ip.is_link_local or ip.is_reserved or ip.is_multicast or ip.is_unspecified or (not ip.is_global)
def check_url(url: str) -> str:
    value = (url or '').strip()
    if not value:
        return ''
    else:
        try:
            parsed = urlparse(value)
            host = (parsed.hostname or '').strip().lower().rstrip('.')
            _ = parsed.port
        except ValueError:
            return tr('Адрес панели некорректен')
        if parsed.scheme.lower() != 'https':
            return tr('Адрес панели должен начинаться с https://')
        else:
            if parsed.username or parsed.password:
                return tr('В адресе панели не должно быть логина и пароля — ключ вводится отдельно')
            else:
                if not host:
                    return tr('Адрес панели некорректен')
                else:
                    if host in _LOCAL_NAMES or host.endswith(_LOCAL_SUFFIXES):
                        return tr('Адрес панели указывает на локальный хост — нужен адрес панели в интернете')
                    else:
                        try:
                            literal = ipaddress.ip_address(host)
                        except ValueError:
                            return ''
                        if is_internal(str(literal)):
                            return tr('Адрес панели указывает на внутренний IP — нужен адрес панели в интернете')
                        else:
                            return ''
async def _resolve_addresses(host: str, port: int) -> List[str]:
    infos = await asyncio.get_running_loop().getaddrinfo(host, port, type=socket.SOCK_STREAM)
    return sorted({str(info[4][0]) for info in infos})
async def resolve_public(url: str) -> List[str]:
    problem = check_url(url)
    if problem:
        raise UnsafePanelAddress(problem)
    else:
        parsed = urlparse(url.strip())
        host = (parsed.hostname or '').strip().rstrip('.')
        try:
            addresses = await _resolve_addresses(host, parsed.port or 443)
        except socket.gaierror as e:
            raise UnresolvablePanelHost(tr('Не удалось определить адрес панели {host}', host=host)) from e
        if not addresses:
            raise UnresolvablePanelHost(tr('Не удалось определить адрес панели {host}', host=host))
        else:
            for address in addresses:
                if is_internal(address):
                    raise UnsafePanelAddress(tr('Адрес панели {host} указывает на внутренний адрес', host=host))
            return addresses
async def assert_public(url: str) -> None:
    await resolve_public(url)
def pinned_target(url: str, address: str) -> Tuple[str, Dict[str, str], Dict[str, str]]:
    parsed = urlparse(url.strip())
    host = (parsed.hostname or '').rstrip('.')
    literal = f"[{address.split('%', 1)[0]}]" if ':' in address else address
    netloc = literal + (f':{parsed.port}' if parsed.port else '')
    pinned = parsed._replace(netloc=netloc).geturl()
    try:
        ipaddress.ip_address(host)
        return (url.strip(), {}, {})
    except ValueError:
        pass
    else:
        pass
    return (pinned, {'Host': parsed.netloc.rsplit('@', 1)[(-1)]}, {'sni_hostname': host})