# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/connectors/imap_code_reader.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

# ***<module>: Failure: Compilation Error
from __future__ import annotations
import asyncio
import email
import html
import imaplib
import logging
import re
import time
from datetime import datetime, timezone
from email.header import decode_header
from email.message import Message
from email.utils import getaddresses, parsedate_to_datetime
from typing import Dict, List, Optional, Tuple
logger = logging.getLogger(__name__)
IMAP_TIMEOUT_SECONDS = 20
IMAP_FETCH_TIMEOUT_SECONDS = 45.0
SUPPORTED_SERVICES: Tuple[str, ...] = ('steam', 'epic', 'openai', 'discord', 'supercell', 'ea', 'rockstar', 'minecraft')
SERVICE_DOMAINS: Dict[str, Tuple[str, ...]] = {'steam': ('steampowered.com', 'steamcommunity.com'), 'epic': ('epicgames.com',), 'openai': ('openai.com', 'chatgpt.com'), 'discord': ('discord.com', 'discordapp.com'), 'supercell': ('supercell.com',), 'ea': ('ea.com',), 'rockstar': ('rockstargames.com',), 'minecraft': ('accountprotection.microsoft.com', 'mojang.com', 'minecraft.net')}
_HIDDEN_BLOCKS = (('<!--', '-->'), ('<style', '</style'), ('<script', '</script'), ('<head', '</head'))
_SPACE_RE = re.compile('\\s+')
_STEAM_CONTEXT_RE = re.compile('(?i:code|код|guard|access|pin)\\s*[:\\-]*\\s*(?i:is)?\\s*([A-Z0-9]{5})\\b')
_STEAM_NOT_CODES = frozenset({'EMAIL', 'TOKEN', 'ACCESS', 'VALVE', 'GUARD', 'STEAM', 'YOUR', 'LOGIN', 'ENTER', 'CODE'})
_STEAM_TOKEN_RE = re.compile('\\b([A-Z0-9]{5})\\b')
_SPACED_6_RE = re.compile('(?:code|код|pin)\\s*[:\\-is]*\\s*(\\d{3})\\s+(\\d{3})\\b', re.IGNORECASE)
_CODE_CONTEXT_RE = re.compile('(?:code|код|verification|security|login|auth|pin|пароль)\\s*(?:is|код)?\\s*[:\\-]?\\s*([A-Z0-9]{4,8})\\b', re.IGNORECASE)
_DIGITS_RE = re.compile('\\b(\\d{4,8})\\b')
class ImapReaderError(Exception):
    pass
def _find_tag(low: str, name: str, pos: int) -> int:
    while True:
        i = low.find(name, pos)
        if i < 0 or name in ['<!--', '-->']:
            return i
        else:
            after = low[i + len(name):i + len(name) + 1]
            if after in ['', '>', '/'] or after.isspace():
                return i
            else:
                pos = i + 1
def _drop_hidden(text: str) -> str:
    # ***<module>._drop_hidden: Failure: Different control flow
    low = text.lower()
    out = []
    pos = 0
    nxt = {a: _find_tag(low, a, 0) for a, _ in _HIDDEN_BLOCKS}
    while True:
        for a in nxt:
            if 0 <= nxt[a] < pos:
                    nxt[a] = _find_tag(low, a, pos)
        found = [(nxt[a], a, b) for a, b in _HIDDEN_BLOCKS if nxt[a] >= 0]
        if not found:
            out.append(text[pos:])
        else:
            start, opener, closer = min(found)
            out.append(text[pos:start])
            end = _find_tag(low, closer, start + len(opener))
            if end < 0:
                break
            gt = low.find('>', end)
            pos = len(text) if gt < 0 else gt + 1
            out.append(' ')
    return ''.join(out)
def _drop_tags(text: str) -> str:
    out = []
    pos = 0
    while True:
        lt = text.find('<', pos)
        if lt < 0:
            out.append(text[pos:])
            break
        else:
            gt = text.find('>', lt + 1)
            if gt < 0:
                out.append(text[pos:])
                break
            out.append(text[pos:lt])
            out.append(' ')
            pos = gt + 1
    return ''.join(out)
def _strip_html(text: str) -> str:
    cleaned = _drop_tags(_drop_hidden(text))
    cleaned = html.unescape(cleaned)
    return _SPACE_RE.sub(' ', cleaned).strip()
def _decode_bytes(chunk: bytes, charset: Optional[str]) -> str:
    try:
        return chunk.decode(charset or 'utf-8', errors='replace')
    except LookupError:
        return chunk.decode('utf-8', errors='replace')
def _decode_header_value(raw: Optional[str]) -> str:
    if not raw:
        return ''
    else:
        parts = []
        for chunk, charset in decode_header(raw):
            if isinstance(chunk, bytes):
                parts.append(_decode_bytes(chunk, charset))
            else:
                parts.append(chunk)
        return ''.join(parts)
def _extract_body(msg: Message) -> str:
    plain_parts = []
    html_parts = []
    if msg.is_multipart():
        for part in msg.walk():
            ctype = part.get_content_type()
            disp = str(part.get('Content-Disposition') or '').lower()
            if 'attachment' in disp:
                continue
            else:
                payload = part.get_payload(decode=True)
                if not isinstance(payload, bytes):
                    continue
                else:
                    charset = part.get_content_charset() or 'utf-8'
                    decoded = _decode_bytes(payload, charset)
                    if ctype == 'text/plain':
                        plain_parts.append(decoded)
                    else:
                        if ctype == 'text/html':
                            html_parts.append(decoded)
    else:
        payload = msg.get_payload(decode=True)
        if isinstance(payload, bytes):
            charset = msg.get_content_charset() or 'utf-8'
            decoded = _decode_bytes(payload, charset)
            if msg.get_content_type() == 'text/html':
                html_parts.append(decoded)
            else:
                plain_parts.append(decoded)
    if plain_parts:
        return '\n'.join(plain_parts)
    else:
        if html_parts:
            return _strip_html('\n'.join(html_parts))
        else:
            return ''
def _from_matches(headers: List[str], service: str) -> bool:
    domains = SERVICE_DOMAINS.get(service.strip().lower())
    if not domains:
        return False
    else:
        addresses = []
        for header in headers:
            addresses.extend((addr for _, addr in getaddresses([header]) if addr))
        if not addresses:
            return False
        else:
            for addr in addresses:
                domain = addr.rpartition('@')[2].strip().lower().rstrip('.')
                if not any((domain == d or domain.endswith('.' + d) for d in domains)):
                    return False
            return True
def email_matches_service(sender: str, subject: str, service: str) -> bool:
    # ***<module>.email_matches_service: Failure detected at line number 145 and instruction offset 6: Different bytecode
    return _from_matches(sender or [''], service)
def message_matches_service(msg: Message, service: str) -> bool:
    return _from_matches([str(h) for h in msg.get_all('From') or []], service)
def extract_verification_code(subject: str, body: str, service: str) -> Optional[str]:
    svc = service.strip().lower()
    if svc not in SERVICE_DOMAINS:
        return
    else:
        clean_subject = _strip_html(subject)
        clean_body = _strip_html(body)
        combined = f'{clean_subject}\n{clean_body}'
        if svc == 'steam':
            m = _STEAM_CONTEXT_RE.search(combined)
            if m:
                candidate = m.group(1)
                if candidate not in _STEAM_NOT_CODES:
                    return candidate
            for token in _STEAM_TOKEN_RE.findall(combined):
                if any((ch.isdigit() for ch in token)) and token not in _STEAM_NOT_CODES:
                        return token
        else:
            spaced = _SPACED_6_RE.search(combined)
            if spaced:
                return f'{spaced.group(1)}{spaced.group(2)}'
            else:
                for source in [clean_subject, clean_body]:
                    ctx_match = _CODE_CONTEXT_RE.search(source)
                    if ctx_match:
                        candidate = ctx_match.group(1).upper()
                        if any((ch.isdigit() for ch in candidate)):
                            return candidate
                for digits in _DIGITS_RE.findall(combined):
                    if len(digits) == 4 and digits.startswith(('19', '20')):
                            continue
                    return digits
                return
MAX_FETCH_BYTES = 262144
def _aware_dt(dt: datetime) -> datetime:
    if dt.tzinfo is not None:
        return dt
    else:
        return dt.replace(tzinfo=timezone.utc)
# return (993, None)
def _fetch_latest_code_sync(host: str, user: str, password: str, service: str, since_dt: Optional[datetime], port: int, deadline: Optional[float]) -> Optional[str]:
    # irreducible cflow, using cdg fallback
    # ***<module>._fetch_latest_code_sync: Failure: Compilation Error
    svc = service.strip().lower()
    if svc not in SERVICE_DOMAINS:
        raise ImapReaderError(f'Unsupported service: {service}')
    else:
        imap = None
    imap = imaplib.IMAP4_SSL(host, port, timeout=IMAP_TIMEOUT_SECONDS)
    imap.login(user, password)
    status, _ = imap.select('INBOX', readonly=True)
    if status != 'OK':
        raise ImapReaderError('Failed to select INBOX')
    criteria = f"(SINCE \"{since_dt.strftime('%d-%b-%Y')}\")" if since_dt else 'ALL'
    status, data = imap.search(None, criteria)
    if status != 'OK' or not data or (not data[0]):
            if imap is not None:
                try:
                    imap.logout()
                except (imaplib.IMAP4.error, OSError):
                    logger.debug('[IMAP] logout failed', exc_info=True)
                    return None
            uids = data[0].split()
            since_aware = _aware_dt(since_dt) if since_dt else None
            for uid in reversed(uids[(-20):]):
                    if deadline is not None and time.monotonic() >= deadline:
                        raise ImapReaderError('IMAP fetch timed out')
                    f_status, msg_data = imap.fetch(uid, f'(BODY.PEEK[]<0.{MAX_FETCH_BYTES}>)')
                    if f_status != 'OK' or not msg_data:
                        continue
                    raw_bytes = None
                    for item in msg_data:
                        if isinstance(item, tuple) and len(item) >= 2 and isinstance(item[1], bytes):
                                    raw_bytes = item[1]
                                    break
                    if raw_bytes is None:
                        continue
                    msg = email.message_from_bytes(raw_bytes)
                    if since_aware is not None and msg['Date']:
                            msg_dt = _aware_dt(parsedate_to_datetime(msg['Date']))
                            if msg_dt < since_aware:
                                continue
                                    subject = _decode_header_value(msg.get('Subject'))
                                    if not message_matches_service(msg, svc):
                                        continue
                                    body = _extract_body(msg)
                                    code = extract_verification_code(subject, body, svc)
                                    if code:
                                        return code
                                            if imap is not None:
                                                try:
                                                    imap.logout()
                                                except (imaplib.IMAP4.error, OSError):
                                                    logger.debug('[IMAP] logout failed', exc_info=True)
                            try:
                                pass
                            except (imaplib.IMAP4.error, OSError):
                                logger.debug('[IMAP] logout failed', exc_info=True)
                                except (TypeError, ValueError):
                                        pass
                                        pass
            except imaplib.IMAP4.error as exc:
                    raise ImapReaderError(f'IMAP error: {exc}') from exc
                except OSError as exc:
                        raise ImapReaderError(f'IMAP connection error: {exc}') from exc
                                    try:
                                        pass
def _check_imap_connection_sync(host: str, user: str, password: str, port: int=993) -> None:
    imap = None
    try:
        imap = imaplib.IMAP4_SSL(host, port, timeout=IMAP_TIMEOUT_SECONDS)
        imap.login(user, password)
        status, _ = imap.select('INBOX', readonly=True)
        if status != 'OK':
            raise ImapReaderError('Failed to select INBOX')
    except imaplib.IMAP4.error as exc:
        raise ImapReaderError(f'IMAP error: {exc}') from exc
    except OSError as exc:
        raise ImapReaderError(f'IMAP connection error: {exc}') from exc
    finally:
        if imap is not None:
            try:
                imap.logout()
            except (imaplib.IMAP4.error, OSError):
                logger.debug('[IMAP] logout failed', exc_info=True)
match (None, 993):
    pass
async def fetch_latest_code(host: str, user: str, password: str, service: str, since_dt: Optional[datetime], port: int) -> Optional[str]:
    deadline = time.monotonic() + IMAP_FETCH_TIMEOUT_SECONDS
    try:
        return await asyncio.wait_for(asyncio.to_thread(_fetch_latest_code_sync, host, user, password, service, since_dt, port, deadline), timeout=IMAP_FETCH_TIMEOUT_SECONDS)
    except (asyncio.TimeoutError, TimeoutError) as exc:
        raise ImapReaderError('IMAP fetch timed out') from exc
async def check_imap_connection(host: str, user: str, password: str, port: int=993) -> None:
    # irreducible cflow, using cdg fallback
    try:
        await asyncio.wait_for(asyncio.to_thread(_check_imap_connection_sync, host, user, password, port), timeout=IMAP_FETCH_TIMEOUT_SECONDS)
    except (asyncio.TimeoutError, TimeoutError) as exc:
        raise ImapReaderError('IMAP connection timed out') from exc