# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/main.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import asyncio
import logging
import os
import sys
from contextlib import asynccontextmanager
from urllib.parse import urlparse
if sys.platform == 'win32':
    import asyncio
    try:
        asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())
    except Exception:
        pass
from pathlib import Path
from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from app.api.deps import get_current_active_user
from app.api.v1.ads import router as ads_router
from app.api.v1.analytics_plati_hold import router as analytics_router
from app.api.v1.auth import router as auth_router
from app.api.v1.autoresponder import router as autoresponder_router
from app.api.v1.backups import router as backups_router
from app.api.v1.blacklist import router as blacklist_router
from app.api.v1.chat import router as chat_router
from app.api.v1.finance import router as finance_router
from app.api.v1.gallery import router as gallery_router
from app.api.v1.health import router as health_router
from app.api.v1.hub_admin import router as hub_admin_router
from app.api.v1.inventory import router as inventory_router
from app.api.v1.licence import router as licence_router
from app.api.v1.lot_variants import router as lot_variants_router
from app.api.v1.market import router as market_router
from app.api.v1.marketplaces import router as marketplaces_router
from app.api.v1.onboarding import router as onboarding_router
from app.api.v1.orders import router as orders_router
from app.api.v1.plugins import router as plugins_router
from app.api.v1.quick_actions import router as quick_actions_router
from app.api.v1.reviews import router as reviews_router
from app.api.v1.settings import router as settings_router
from app.api.v1.steam_new import router as steam_new_router
from app.api.v1.support import router as support_router
from app.api.v1.webhooks_mount import router as webhooks_router
from app.api.v1.workers import router as workers_router
from app.api.websocket import websocket_endpoint
from app.core import build_integrity, error_journal, gc_tuning, mem_trace, service_health
from app.core.background import spawn
from app.core.config import settings
from app.core.i18n import allowed_languages, current_lang, load_owner_lang, normalize
from app.core.log_context import configure_logging
from app.core.loop_watchdog import watchdog as loop_watchdog
from app.core.paths import sqlite_file
from app.core.redis import close_redis, get_redis
from app.db.archive_scope import archive_scope
from app.db.migrations import upgrade_to_head
from app.db.session import engine
from app.plugins import PluginRegistry
from app.services import hub_report, supplier_modules, telegram_outbox
configure_logging(os.environ.get('LOG_FORMAT'))
logging.getLogger('httpx').setLevel(logging.WARNING)
service_health.install_log_masking()
hub_report.install_error_counter()
_db_file = sqlite_file(settings.DATABASE_URL)
error_journal.install(Path(_db_file).with_name('error_journal.json') if _db_file else None)
logger = logging.getLogger('hub')
async def _start_background_workers():
    from app.services import licence, shop_workers
    from app.services.panel_backup import PanelBackup
    await PanelBackup.start()
    spawn(error_journal.alert_loop(), name='error-journal-alerts')
    loop_watchdog.start()
    mem_trace.start()
    if supplier_modules.available():
        from app.services import lootbar_catalog
        spawn(lootbar_catalog.warm(), name='lootbar-catalog-warm')
    telegram_outbox.start()
    await licence.LicenceWorker.start()
    from app.services.relay_client import relay_client
    await relay_client.start()
    from app.services.pc_downtime import pc_downtime
    await pc_downtime.start()
    if licence.shop_allowed():
        await shop_workers.start()
    else:
        logger.warning('Shop background work is off: no active licence (Настройки → Лицензия).')
async def _stop_background_workers():
    from app.services import shop_workers
    from app.services.licence import LicenceWorker
    from app.services.panel_backup import PanelBackup
    from app.services.pc_downtime import pc_downtime
    from app.services.relay_client import relay_client
    await LicenceWorker.stop()
    await shop_workers.stop()
    await PanelBackup.stop()
    await relay_client.stop()
    await pc_downtime.stop()
    await loop_watchdog.stop()
    await telegram_outbox.stop()
@asynccontextmanager
async def lifespan(app: FastAPI):
    if settings.ENVIRONMENT == 'production' and settings.insecure_defaults():
        raise RuntimeError(f"{', '.join(settings.insecure_defaults())} в .env — значение по умолчанию из кода. Задайте свои случайные (openssl rand -hex 32); ENCRYPTION_KEY — тот, которым зашифрована база.")
    else:
        await asyncio.to_thread(upgrade_to_head)
        from app.services import licence
        licence.apply_public_url()
        if settings.ENVIRONMENT != 'production':
            public_host = urlparse(settings.PUBLIC_URL.strip()).hostname or ''
            if settings.ENVIRONMENT == 'development' and public_host not in ['', 'localhost', '127.0.0.1', '::1']:
                    logger.warning('[Security] ENVIRONMENT=development but PUBLIC_URL is %s. The no-login shortcuts are limited to requests from this machine, but a public panel must run with ENVIRONMENT=production in .env', settings.PUBLIC_URL)
            if 'insecure' in settings.SECRET_KEY or 'change-in-production' in settings.SECRET_KEY:
                logger.warning('[Security] Running with default insecure SECRET_KEY. Set a strong random key in .env')
            if settings.ENCRYPTION_KEY == 'MDEyMzQ1Njc4OTAxMjM0NTY3ODkwMTIzNDU2Nzg5MDE=':
                logger.warning('[Security] Running with default ENCRYPTION_KEY. Generate a secure key for production.')
        try:
            await load_owner_lang()
        except Exception:
            logger.warning('Owner language not loaded', exc_info=True)
        try:
            from app.api.v1.chat import ensure_default_quick_replies
            from app.db.session import async_session_factory
            async with async_session_factory() as db_session:
                await ensure_default_quick_replies(db_session)
        except Exception as e:
            logger.debug(f'Default quick replies check error: {e}')
        await get_redis()
        await PluginRegistry.initialize_all()
        if settings.BACKGROUND_WORKERS_ENABLED:
            await _start_background_workers()
        else:
            logger.info('Background workers disabled (BACKGROUND_WORKERS_ENABLED=False).')
        logger.info('Marketplace Automation Hub initialized successfully.')
        gc_tuning.freeze_after_startup()
        yield
        if settings.BACKGROUND_WORKERS_ENABLED:
            await _stop_background_workers()
        from app.core import client_pool
        from app.core.shared_transport import close_shared_client
        await close_shared_client()
        try:
            await client_pool.close_all()
        except Exception:
            logger.warning('Pooled HTTP clients not closed', exc_info=True)
        await close_redis()
        await engine.dispose()
        logger.info('Marketplace Automation Hub stopped.')
_api_docs = settings.ENVIRONMENT != 'production'
app = FastAPI(title=settings.PROJECT_NAME, lifespan=build_integrity.with_check(lifespan), openapi_url=f'{settings.API_V1_STR}/openapi.json' if _api_docs else None, docs_url='/docs' if _api_docs else None, redoc_url='/redoc' if _api_docs else None)
SECURITY_HEADERS = {'X-Frame-Options': 'DENY', 'Content-Security-Policy': "frame-ancestors 'none'", 'X-Content-Type-Options': 'nosniff', 'Referrer-Policy': 'same-origin'}
@app.middleware('http')
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    for name, value in SECURITY_HEADERS.items():
        response.headers.setdefault(name, value)
    if request.url.scheme == 'https' or request.headers.get('x-forwarded-proto') == 'https':
        response.headers.setdefault('Strict-Transport-Security', 'max-age=31536000')
    return response
app.add_middleware(CORSMiddleware, allow_origin_regex='^https?://(localhost|127\\.0\\.0\\.1)(:\\d+)?$', allow_origins=settings.cors_origins(), allow_credentials=True, allow_methods=['*'], allow_headers=['*'])
LOCK_FREE = tuple((f'{settings.API_V1_STR}{p}' for p in ['/auth', '/licence', '/support', '/health', '/backups']))
SHOP_PATHS = (f'{settings.API_V1_STR}/webhooks',)
@app.middleware('http')
async def licence_lock(request: Request, call_next):
    path = request.url.path
    if settings.LICENCE_REQUIRED and path.startswith(f'{settings.API_V1_STR}/') and (not path.startswith(LOCK_FREE)):
        from app.services import licence
        locked, shop_allowed = licence.locked_now()
        if locked and (not shop_allowed or not path.startswith(SHOP_PATHS)):
            return JSONResponse(status_code=402, content={'detail': 'Подписка не действует — продлите её в «Настройки → Подписка»', 'locked': True})
    return await call_next(request)
@app.middleware('http')
async def ui_language(request: Request, call_next):
    # irreducible cflow, using cdg fallback
    # ***<module>.ui_language: Failure: Compilation Error
    header = request.headers.get('x-ui-lang')
    token = current_lang.set(normalize(header) if header else '')
        return await call_next(request)
        try:
            pass
        finally:
            current_lang.reset(token)
@app.middleware('http')
async def archive_scope_for_reads(request: Request, call_next):
    path = request.url.path
    token = None
    if request.method == 'GET' and path.startswith(f'{settings.API_V1_STR}/') and (not path.startswith(SHOP_PATHS)):
                ask = request.query_params.get('archive')
                token = archive_scope.set('archived' if ask == 'only' else 'all' if ask == 'all' else 'active')
    try:
        return await call_next(request)
    finally:
        if token is not None:
            archive_scope.reset(token)
app.include_router(auth_router, prefix=settings.API_V1_STR)
app.include_router(health_router, prefix=settings.API_V1_STR)
app.include_router(hub_admin_router, prefix=settings.API_V1_STR)
app.include_router(webhooks_router, prefix=settings.API_V1_STR)
_supplier_dep = [Depends(supplier_modules.require_available)]
_suppliers = settings.SUPPLIERS_AVAILABLE
if _suppliers:
    from app.api.v1.claude_buyer_inbox import public_router as claude_buyer_router
    from app.api.v1.nova_gifts import media_router as nova_media_router
    app.include_router(nova_media_router, prefix=settings.API_V1_STR, dependencies=_supplier_dep)
    app.include_router(claude_buyer_router, prefix=settings.API_V1_STR, dependencies=_supplier_dep)
_auth_dep = [Depends(get_current_active_user)]
app.include_router(inventory_router, prefix=settings.API_V1_STR, dependencies=_auth_dep)
app.include_router(orders_router, prefix=settings.API_V1_STR, dependencies=_auth_dep)
app.include_router(marketplaces_router, prefix=settings.API_V1_STR, dependencies=_auth_dep)
app.include_router(lot_variants_router, prefix=settings.API_V1_STR, dependencies=_auth_dep)
app.include_router(quick_actions_router, prefix=settings.API_V1_STR, dependencies=_auth_dep)
app.include_router(autoresponder_router, prefix=settings.API_V1_STR, dependencies=_auth_dep)
app.include_router(analytics_router, prefix=settings.API_V1_STR, dependencies=_auth_dep)
app.include_router(workers_router, prefix=settings.API_V1_STR, dependencies=_auth_dep)
app.include_router(blacklist_router, prefix=settings.API_V1_STR, dependencies=_auth_dep)
if _suppliers:
    from app.api.v1.lot_cloner import router as lot_cloner_router
    from app.api.v1.nova_gifts import router as nova_gifts_router
    from app.api.v1.topup import router as topup_router
    for _r in [topup_router, nova_gifts_router, lot_cloner_router]:
        app.include_router(_r, prefix=settings.API_V1_STR, dependencies=_auth_dep + _supplier_dep)
app.include_router(settings_router, prefix=settings.API_V1_STR, dependencies=_auth_dep)
app.include_router(chat_router, prefix=settings.API_V1_STR, dependencies=_auth_dep)
app.include_router(gallery_router, prefix=settings.API_V1_STR, dependencies=_auth_dep)
app.include_router(ads_router, prefix=settings.API_V1_STR, dependencies=_auth_dep)
if _suppliers:
    from app.api.v1.catalog_coverage import router as catalog_coverage_router
    from app.api.v1.claude_ops import router as claude_ops_router
    from app.api.v1.gallery_homer import router as gallery_homer_router
    from app.api.v1.suppliers import router as suppliers_router
    for _r in [gallery_homer_router, catalog_coverage_router, claude_ops_router, suppliers_router]:
        app.include_router(_r, prefix=settings.API_V1_STR, dependencies=_auth_dep + _supplier_dep)
app.include_router(market_router, prefix=settings.API_V1_STR, dependencies=_auth_dep)
app.include_router(steam_new_router, prefix=settings.API_V1_STR, dependencies=_auth_dep)
app.include_router(reviews_router, prefix=settings.API_V1_STR, dependencies=_auth_dep)
app.include_router(finance_router, prefix=settings.API_V1_STR, dependencies=_auth_dep)
app.include_router(backups_router, prefix=settings.API_V1_STR, dependencies=_auth_dep)
app.include_router(licence_router, prefix=settings.API_V1_STR, dependencies=_auth_dep)
app.include_router(support_router, prefix=settings.API_V1_STR, dependencies=_auth_dep)
app.include_router(onboarding_router, prefix=settings.API_V1_STR, dependencies=_auth_dep)
app.include_router(plugins_router, prefix=settings.API_V1_STR, dependencies=_auth_dep)
import os
from fastapi.staticfiles import StaticFiles
os.makedirs(os.path.join(settings.UPLOADS_DIR, 'chat'), exist_ok=True)
os.makedirs(os.path.join(settings.UPLOADS_DIR, 'gallery', 'presets'), exist_ok=True)
os.makedirs(os.path.join(settings.UPLOADS_DIR, 'gallery', 'logos'), exist_ok=True)
os.makedirs(os.path.join(settings.UPLOADS_DIR, 'gallery', 'covers'), exist_ok=True)
homer_silhouettes_dir = os.path.join(os.path.dirname(__file__), 'assets', 'homer_silhouettes')
if os.path.exists(homer_silhouettes_dir):
    app.mount('/static/homer_silhouettes', StaticFiles(directory=homer_silhouettes_dir), name='homer_silhouettes')
app.mount('/static', StaticFiles(directory=settings.UPLOADS_DIR), name='static')
@app.get('/health')
async def health(request: Request):
    if _web_dist and (_web_dist / 'index.html').is_file() and ('text/html' in request.headers.get('accept', '')):
        from fastapi.responses import FileResponse
        return FileResponse(_web_dist / 'index.html', headers={'Cache-Control': 'no-cache'})
    else:
        return {'status': 'ok', 'project': settings.PROJECT_NAME, 'version': settings.PANEL_VERSION, 'edition': settings.EDITION, 'languages': allowed_languages()}
app.add_api_websocket_route('/ws', websocket_endpoint)
app.add_api_websocket_route('/ws/', websocket_endpoint)
_web_dist = Path(settings.WEB_DIST_DIR).resolve() if settings.WEB_DIST_DIR else None
if _web_dist and (_web_dist / 'index.html').is_file():
        from fastapi.responses import FileResponse
        app.mount('/assets', StaticFiles(directory=_web_dist / 'assets', check_dir=False), name='web_assets')
        @app.get('/{spa_path:path}', include_in_schema=False)
        async def spa(spa_path: str):
            if spa_path.startswith(('api/', 'static/')):
                raise HTTPException(status_code=404)
            else:
                file = (_web_dist / spa_path).resolve()
                if spa_path and file.is_file() and file.is_relative_to(_web_dist):
                    return FileResponse(file)
                else:
                    return FileResponse(_web_dist / 'index.html', headers={'Cache-Control': 'no-cache'})