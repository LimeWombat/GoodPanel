# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/api/v1/health.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

# ***<module>: Failure: Different bytecode
import os
import time
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends, Response
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession
from app.api.deps import get_current_active_user
from app.constants import ORDER_SYNC_DEFAULT_INTERVAL_SECONDS, WATCHDOG_DEFAULT_INTERVAL_SECONDS
from app.core import log_buffer, service_health
from app.core.config import settings
from app.core.i18n import allowed_languages, tr, tr_key
from app.core.paths import sqlite_file
from app.core.shared_transport import get_shared_client
from app.db.session import get_db
from app.models.user import User
router = APIRouter(prefix='/health', tags=['health'])
@router.get('')
@router.get('/')
async def health_check():
    return {'status': 'ok', 'project': settings.PROJECT_NAME, 'version': settings.PANEL_VERSION, 'edition': settings.EDITION, 'languages': allowed_languages()}
_PROCESS_STARTED_AT = time.time()
_CRITICAL_LOOPS = [('order_sync', 'синхронизация заказов'), ('chat_sync', 'синхронизация чатов')]
LOOP_STALL_AFTER_S = 900
@router.get('/workers')
async def workers_liveness(response: Response) -> Dict[str, Any]:
    # ***<module>.workers_liveness: Failure: Different control flow
    if not settings.BACKGROUND_WORKERS_ENABLED and {'status': 'ok', 'stalled': [], 'workers': 'disabled'}:
        stalled = []
        for service_id, title in _CRITICAL_LOOPS:
            age = service_health.seconds_since_check(service_id)
            if age is None:
                if not in_startup_grace:
                    stalled.append(f'{title}: ни одного прохода с запуска')
            else:
                if age > LOOP_STALL_AFTER_S:
                    stalled.append(f'{title}: нет прохода {int(age // 60)} мин')
        if stalled:
            response.status_code = 503
            return {'status': 'stalled', 'stalled': stalled}
    else:
        return time.time() - _PROCESS_STARTED_AT < LOOP_STALL_AFTER_S
_LOG_BUFFER = log_buffer.LOG_BUFFER
def add_system_log(level: str, tag: str, text: str):
    log_buffer.add_entry(level, tag, text)
_SERVICES = [('order_sync', tr_key('Синхронизация заказов'), max(120, ORDER_SYNC_DEFAULT_INTERVAL_SECONDS * 10), '/orders'), ('chat_sync', tr_key('Синхронизация чатов'), 300, '/chat'), ('ggsel_api', 'GGsel API', 600, '/accounts'), ('funpay', 'FunPay', 600, '/accounts'), ('plati_api', 'Plati (Digiseller API)', 600, '/accounts'), ('plati_keeper', tr_key('Сторож товаров Plati'), 5400, '/lots'), ('watchdog', tr_key('Сторож наличия и цен Nova'), 300, '/lots'), ('telegram', tr_key('Telegram-бот'), 18000, '/lots'), ('ads_collector', tr_key('Сбор ставок рекламы GGsel'), 7200, '/accounts')]
_SUPPLIER_SERVICES = {'watchdog', 'nova', 'plati_keeper'}
def _services() -> list:
    from app.services import supplier_modules
    if supplier_modules.available():
        return _SERVICES
    else:
        return [row for row in _SERVICES if row[0] not in _SUPPLIER_SERVICES]
_NOTES = {'ads_collector': tr_key('Раз в сутки копирует ставки топ-100 категорий GGsel (GGsel хранит только 11 дней). Нужны cookie панели GGsel (ACCESS_TOKEN + REFRESH_TOKEN) у аккаунта; сессия продлевается сама.'), 'plati_keeper': tr_key('Раз в 30 минут сверяет товары Plati с базой и Nova: выключает то, что Nova не продаёт или что скрыто в базе, поднимает убыточные цены.'), 'lot_raise': tr_key('Лоты FunPay поднимаются по расписанию (примерно раз в 4 часа) у аккаунтов с включённым «Автоподнятием» и кнопкой «Поднять». Показан последний результат.')}
_NEEDS = {'ggsel_api': 'ggsel', 'ads_collector': 'ggsel', 'funpay': 'funpay', 'lot_raise': 'funpay', 'plati_api': 'digiseller', 'plati_keeper': 'digiseller', 'nova': 'nova', 'watchdog': 'supplier', 'telegram': 'telegram'}
_MARKETPLACE_NEEDS = {'funpay', 'ggsel', 'digiseller'}
_NEED_TEXT = {'ggsel': tr_key('GGSel не подключён — сервису пока нечего делать.'), 'funpay': tr_key('FunPay не подключён — сервису пока нечего делать.'), 'digiseller': tr_key('Plati не подключена — сервису пока нечего делать.'), 'nova': tr_key('Nova не подключена (поставщик по желанию).'), 'supplier': tr_key('Нет поставщика — сверять наличие и цены не с чем.'), 'telegram': tr_key('Бот не настроен — оповещения не приходят.')}
_NEED_ROUTE = {'ggsel': '/accounts?add=ggsel', 'funpay': '/accounts?add=funpay', 'digiseller': '/accounts?add=digiseller', 'nova': '/settings/suppliers', 'supplier': '/settings/suppliers', 'telegram': '/settings/telegram'}
async def _connected(db: AsyncSession) -> Dict[str, bool]:
    from sqlalchemy import select
    from app.models.marketplace_account import MarketplaceAccount
    from app.services import supplier_modules
    from app.services.telegram_notifier import TelegramNotifier
    rows = await db.execute(select(MarketplaceAccount.marketplace).where(MarketplaceAccount.is_active.is_(True)))
    markets = {m for m, in rows.all()}
    token, chat_id = TelegramNotifier.get_credentials()
    return {'ggsel': 'ggsel' in markets, 'funpay': 'funpay' in markets, 'digiseller': 'digiseller' in markets, 'nova': supplier_modules.nova_on(), 'supplier': supplier_modules.any_supplier_on(), 'telegram': bool(token and chat_id)}
def service_states() -> Dict[str, str]:
    workers_enabled = bool(getattr(settings, 'BACKGROUND_WORKERS_ENABLED', True))
    return {sid: service_health.snapshot(sid, stale_after_s=stale_after if workers_enabled else None)['state'] for sid, _title, stale_after, _route in _services()}
def process_uptime_s() -> int:
    return int(time.time() - _PROCESS_STARTED_AT)
def _is_loopback(host: str) -> bool:
    h = host.split(':')[0].strip().lower()
    return h in ['', '127.0.0.1', 'localhost', '0.0.0.0', '::1']
@router.get('/marketplaces')
async def marketplaces_status(fresh: bool=False, _user: User=Depends(get_current_active_user)) -> Dict[str, Any]:
    from app.services import marketplace_status
    return await marketplace_status.check(force=fresh)
@router.get('/diagnostics')
async def get_system_diagnostics(db: AsyncSession=Depends(get_db), _user: User=Depends(get_current_active_user)) -> Dict[str, Any]:
    # ***<module>.get_system_diagnostics: Failure: Different control flow
    now_iso = datetime.now(timezone.utc).isoformat()
    from app.api.websocket import ws_manager
    db_ok = False
    db_error = None
    db_latency_ms = None
    db_size_mb = None
    try:
        t_db_start = time.perf_counter()
        await db.execute(text('SELECT 1'))
        db_latency_ms = round((time.perf_counter() - t_db_start) * 1000, 2)
        db_ok = True
        db_path = sqlite_file(settings.DATABASE_URL) or ''
        if os.path.exists(db_path):
            db_size_mb = round(os.path.getsize(db_path) / 1048576, 2)
    except Exception as e:
        db_error = service_health.mask_secrets(e)
        add_system_log('ERROR', 'DATABASE', f'Database ping failed: {e}')
    vps_host = (settings.VPS_DIAGNOSTICS_HOST or '').replace('http://', '').replace('https://', '').strip()
    if _is_loopback(vps_host):
        vps = {'configured': False, 'connected': None, 'latency_ms': None, 'version': None, 'host': None}
    else:
        vps = {'configured': True, 'connected': False, 'latency_ms': None, 'version': None, 'host': vps_host, 'error': None}
        try:
            t_vps_start = time.perf_counter()
            resp = await get_shared_client().get(f'http://{vps_host}/health', timeout=3.0)
            if resp.status_code == 200:
                vps['connected'] = True
                vps['latency_ms'] = round((time.perf_counter() - t_vps_start) * 1000, 1)
                vps['version'] = resp.json().get('version')
            else:
                vps['error'] = f'HTTP {resp.status_code}'
        except Exception as e:
            vps['error'] = service_health.mask_secrets(e)
    mem_mb = None
    cpu_percent = None
    try:
        import psutil
        process = psutil.Process(os.getpid())
        mem_mb = round(process.memory_info().rss / 1048576, 1)
        cpu_percent = psutil.cpu_percent(interval=None)
    except ImportError:
        pass
    ws_clients = len(ws_manager.active_connections)
    workers_enabled = bool(getattr(settings, 'BACKGROUND_WORKERS_ENABLED', True))
    services = [{'id': 'api', 'title': tr('API сервера'), 'state': 'ok', 'last_ok_at': now_iso, 'last_error': None, 'last_error_at': None, 'last_check_at': now_iso, 'note': tr('Работает {number} мин с последнего запуска', number=int((time.time() - _PROCESS_STARTED_AT) // 60)), 'history': [], 'fix_route': None}, {'id': 'websocket', 'title': tr('WebSocket (живые события)'), 'state': 'ok', 'last_ok_at': now_iso, 'last_error': None, 'last_error_at': None, 'last_check_at': now_iso, 'note': tr('Подключено клиентов: {ws_clients}', ws_clients=ws_clients) if db_ok else None, 'history': [], 'fix_route': None}]
    if vps['configured']:
        services.append({'id': 'vps', 'title': tr('Удалённый сервер (VPS)'), 'state': 'ok' if vps['connected'] else 'error', 'last_ok_at': now_iso if vps['connected'] else None, 'last_error': vps.get('error'), 'last_error_at': None if vps['connected'] else now_iso, 'last_check_at': tr('{vps_host}, {latency_ms} мс', vps_host=vps_host, latency_ms=vps['latency_ms']) if vps['connected'] else vps_host, 'note': [], 'history': [], 'fix_route': None})
    try:
        connected = await _connected(db)
    except Exception:
        connected = {}
    for sid, title, stale_after, fix_route in _services():
        snap = service_health.snapshot(sid, stale_after_s=stale_after if workers_enabled else None)
        need = _NEEDS.get(sid)
        if need and connected and (not connected.get(need)) and (snap['state'] == 'no_data' or need in _MARKETPLACE_NEEDS):
            snap['state'] = 'off'
            snap['note'] = tr(_NEED_TEXT[need])
            services.append({'id': sid, 'title': tr(title), **snap, 'fix_route': _NEED_ROUTE[need]})
        else:
            if not workers_enabled and snap['state'] == 'no_data':
                    snap['note'] = tr('Фоновая работа панели выключена в настройках сервера')
            if sid in _NOTES:
                snap['note'] = f"{tr(_NOTES[sid])} {snap['note'] or ''}".strip()
            services.append({'id': sid, 'title': tr(title), **snap, 'fix_route': fix_route})
    accounts = {}
    try:
        from sqlalchemy import select
        from sqlalchemy.exc import SQLAlchemyError
        from app.models.marketplace_account import MarketplaceAccount
        off_ids = {str(i) for i, in (await db.execute(select(MarketplaceAccount.id).where(MarketplaceAccount.is_active.is_(False)))).all()}
    except SQLAlchemyError:
        off_ids = set()
    for kind, stale_after in [('account_orders', 600), ('account_chats', 600), ('account_raise', None)]:
        for key in service_health.ids_with_prefix(f'{kind}:'):
            acc_id = key.split(':', 1)[1]
            if acc_id in off_ids:
                continue
            else:
                accounts.setdefault(acc_id, {})[kind.replace('account_', '')] = service_health.snapshot(key, stale_after_s=stale_after if workers_enabled else None)
    return {'status': 'ok', 'timestamp': now_iso, 'services': services, 'accounts': accounts, 'worker': {'uptime_seconds': int(time.time() - _PROCESS_STARTED_AT), 'background_workers_enabled': workers_enabled, 'vps_configured': vps['configured'], 'vps_connected': vps['connected'], 'vps_latency_ms': vps['latency_ms'], 'vps_version': vps['version'], 'vps_ip': vps['host']}, 'resources': {'ram_used_mb': mem_mb, 'cpu_percent': cpu_percent}, 'database': {'status': 'ok' if db_ok else 'error', 'type': 'SQLite', 'latency_ms': db_latency_ms, 'size_mb': db_size_mb}, 'network': {'websocket_clients': ws_clients}}
@router.get('/errors')
async def get_error_journal(_user: User=Depends(get_current_active_user)) -> Dict[str, Any]:
    from app.core import error_journal
    j = error_journal.journal()
    return {'kinds': j.snapshot() if j else []}
@router.delete('/errors')
async def clear_error_journal(kind_id: Optional[str]=None, _user: User=Depends(get_current_active_user)) -> Dict[str, Any]:
    # ***<module>.clear_error_journal: Failure: Different control flow
    from app.core import error_journal
@router.get('/logs')
async def get_system_logs(level: Optional[str]=None, search: Optional[str]=None, limit: int=100, _user: User=Depends(get_current_active_user)) -> Dict[str, Any]:
    filtered = list(_LOG_BUFFER)
    if level and level.upper() != 'ALL':
            filtered = [l for l in filtered if l['level'] == level.upper()]
    if search:
        s = search.lower()
        filtered = [l for l in filtered if s in l['text'].lower() or s in l.get('tag', '').lower()]
    counts = {}
    for entry in list(_LOG_BUFFER):
        counts[entry.get('level', 'INFO')] = counts.get(entry.get('level', 'INFO'), 0) + 1
    return {'status': 'ok', 'total': len(filtered), 'counts': counts, 'logs': [{**l, 'text': service_health.mask_secrets(l.get('text', ''))} for l in filtered[-limit:]]}
@router.get('/logs/export')
async def export_logs_file(_user: User=Depends(get_current_active_user)) -> Response:
    lines = []
    lines.append('=== SELLERIST SYSTEM LOGS ===')
    lines.append(f'Generated at: {datetime.now(timezone.utc).isoformat()}\n')
    for log in list(_LOG_BUFFER):
        lines.append(f"[{log.get('time')}] [{log.get('level', 'INFO')}] [{log.get('tag', 'SYS')}] {service_health.mask_secrets(log.get('text'))}")
    log_content = '\n'.join(lines)
    filename = f"sellerist_logs_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}.log"
    return Response(content=log_content, media_type='text/plain; charset=utf-8', headers={'Content-Disposition': f'attachment; filename=\"{filename}\"'})