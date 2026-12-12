# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/api/websocket.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import asyncio
import json
import logging
import secrets
import time
from typing import Any, Dict, List, Optional, Tuple
from fastapi import WebSocket, WebSocketDisconnect, status
from app.core.i18n import current_lang, normalize
from app.core.security import decode_access_token, password_version
from app.db.session import async_session_factory
from app.models.user import User
logger = logging.getLogger(__name__)
SEND_TIMEOUT_SECONDS = 5.0
WS_TICKET_TTL_S = 30.0
WS_TICKET_MAX = 500
_ws_tickets: Dict[str, Tuple[int, str, float]] = {}
class ConnectionManager:
    def __init__(self):
        self.active_connections = []
    async def connect(self, websocket: WebSocket):
        await websocket.accept()
        self.active_connections.append(websocket)
        logger.info(f'WebSocket client connected. Total clients: {len(self.active_connections)}')
    def disconnect(self, websocket: WebSocket):
        if websocket in self.active_connections:
            self.active_connections.remove(websocket)
            logger.info(f'WebSocket client disconnected. Remaining: {len(self.active_connections)}')
    async def broadcast(self, event_type: str, data: dict):
        message = json.dumps({'type': event_type, 'data': data})
        connections = list(self.active_connections)
        if not connections:
            return
        else:
            results = await asyncio.gather(*(asyncio.wait_for(c.send_text(message), SEND_TIMEOUT_SECONDS) for c in connections), return_exceptions=True)
            for connection, result in zip(connections, results, strict=True):
                if isinstance(result, BaseException):
                    self.disconnect(connection)
ws_manager = ConnectionManager()
def issue_ws_ticket(user_id: int, pw_ver: str) -> str:
    now = time.monotonic()
    for k in [k for k, (_, _, exp) in _ws_tickets.items() if exp <= now]:
        _ws_tickets.pop(k, None)
    while len(_ws_tickets) >= WS_TICKET_MAX:
        _ws_tickets.pop(next(iter(_ws_tickets)), None)
    ticket = secrets.token_urlsafe(32)
    _ws_tickets[ticket] = (user_id, pw_ver, now + WS_TICKET_TTL_S)
    return ticket
def consume_ws_ticket(ticket: str) -> Optional[Dict[str, Any]]:
    entry = _ws_tickets.pop(ticket, None)
    if entry is None:
        return
    else:
        user_id, pw_ver, expires_at = entry
        if time.monotonic() > expires_at:
            return
        else:
            return {'sub': str(user_id), 'pv': pw_ver}
async def _ws_user_ok(payload: Dict[str, Any]) -> bool:
    from sqlalchemy import select
    try:
        user_id = int(payload['sub'])
    except (TypeError, ValueError):
        return False
    async with async_session_factory() as session:
        user = (await session.execute(select(User).where(User.id == user_id))).scalars().first()
    return bool(user and user.is_active and (payload.get('pv') == password_version(user.hashed_password)))
async def websocket_endpoint(websocket: WebSocket) -> None:
    # irreducible cflow, using cdg fallback
    # ***<module>.websocket_endpoint: Failure: Compilation Error
    ticket = websocket.query_params.get('ticket')
    payload = None
    if ticket:
        payload = consume_ws_ticket(ticket)
    else:
        token = None
        auth_header = websocket.headers.get('authorization') or websocket.headers.get('Authorization')
        if auth_header and auth_header.lower().startswith('bearer '):
            token = auth_header[7:].strip()
        else:
            if 'sec-websocket-protocol' in websocket.headers:
                protocols = [p.strip() for p in websocket.headers['sec-websocket-protocol'].split(',')]
                for p in protocols:
                    if p.startswith('bearer-'):
                        token = p[7:].strip()
                        break
        payload = decode_access_token(token) if token else None
    current_lang.set(normalize(websocket.query_params.get('lang')))
    if payload and 'sub' in payload and (not await _ws_user_ok(payload)):
                payload = None
    if not payload or 'sub' not in payload:
        logger.warning('[WebSocket] Rejected connection without valid auth ticket/token')
        await websocket.accept()
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION, reason='Unauthorized')
        return
    else:
        await ws_manager.connect(websocket)
            data = await websocket.receive_text()
            if data == 'ping':
                await websocket.send_text('pong')
            except WebSocketDisconnect:
                except WebSocketDisconnect:
                    pass
    ws_manager.disconnect(websocket)
    return