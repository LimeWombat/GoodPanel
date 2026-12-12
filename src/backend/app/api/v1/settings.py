# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/api/v1/settings.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import logging
from typing import Any, Dict
import httpx
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.config import settings
from app.core.env_file import persist_env_var as _persist_env_var
from app.core.i18n import tr
from app.core.shared_transport import get_shared_client
from app.db.session import get_db
from app.schemas.settings import BusinessRulesRequest, BuyerAlertSettingsRequest, GiftRegionsRequest, KeyVerdictRequest, NotificationSettingsRequest, SellRegionRequest, SupplierKeysRequest, TelegramSettingsRequest, TelegramTestRequest
from app.services import business_rules, gift_regions, key_verdicts, supplier_modules, telegram_http
from app.services.buyer_alert_templates import apply_buyer_alert_templates, buyer_alerts_payload, system_buyer_alerts_payload
from app.services.buyer_notification_service import BuyerNotificationService
from app.services.telegram_notifier import TOPIC_NAMES, TelegramNotifier
router = APIRouter(prefix='/settings', tags=['settings'])
def _watchdog_state() -> Dict[str, Any]:
    # ***<module>._watchdog_state: Failure: Different control flow
    if not supplier_modules.available() and {'low_balance_threshold': 0.0, 'is_running': False}:
        return {'low_balance_threshold': NovaWatchdogService._low_balance_threshold, 'is_running': NovaWatchdogService._running}
logger = logging.getLogger(__name__)
_bot_usernames: dict = {}
async def _bot_username(token: str) -> str:
    if not token:
        return ''
    else:
        if token not in _bot_usernames:
            info = await TelegramNotifier.get_bot_info(token)
            if not info.get('ok'):
                return ''
            else:
                _bot_usernames[token] = info.get('username') or ''
        return _bot_usernames[token]
@router.get('/system')
async def get_system_settings():
    # ***<module>.get_system_settings: Failure: Different control flow
    from app.services.telegram_bot_service import TelegramBotService
    tok, cid = TelegramNotifier.get_credentials()
    masked_token = tok[:6] + '...' + tok[(-4):] if tok and len(tok) > 12 else 'configured' if tok else ''
    return {'status': 'ok', 'telegram': {'is_configured': bool(tok and cid), 'has_token': bool(tok), 'masked_token': masked_token, 'chat_id': cid, 'bot_running': TelegramBotService._is_running, 'proxy_id': str(settings.TELEGRAM_PROXY_ID or '').isdigit() if str(settings.TELEGRAM_PROXY_ID).isdigit() else None, 'topics_ready': all((TelegramNotifier.thread_for(t) for t in TOPIC_NAMES)), 'bot_username': await _bot_username(tok)}, 'watchdog': _watchdog_state(), 'buyer_alerts': system_buyer_alerts_payload(BuyerNotificationService)}
def _bind_admin_chat(cid: str, username: str) -> dict:
    TelegramNotifier.configure(chat_id=cid)
    settings.TELEGRAM_ADMIN_CHAT_ID = cid
    _persist_env_var('TELEGRAM_ADMIN_CHAT_ID', cid)
    from app.services.telegram_bot_service import TelegramBotService
    TelegramBotService.last_seen_chat = None
    who = f' (@{username})' if username else ''
    return {'ok': True, 'chat_id': cid, 'username': username, 'message': tr('Chat id {cid}{who} определён и сохранён', cid=cid, who=who)}
@router.get('/telegram/detect-chat-id')
async def detect_telegram_chat_id():
    # irreducible cflow, using cdg fallback
    # ***<module>.detect_telegram_chat_id: Failure: Compilation Error
    tok, _ = TelegramNotifier.get_credentials()
    if not tok:
        raise HTTPException(status_code=400, detail=tr('Токен бота не настроен'))
    else:
        from app.services.telegram_bot_service import TelegramBotService
        if TelegramBotService._is_running:
            seen = TelegramBotService.last_seen_chat
            if not seen:
                return {'ok': False, 'message': tr('Напишите боту /start в Telegram и повторите поиск.')}
            else:
                return _bind_admin_chat(seen['chat_id'], seen['username'])
        client = await telegram_http.pick_client(get_shared_client())
        resp = await client.get(telegram_http.bot_url(tok, 'getUpdates'), timeout=10.0)
        if resp.status_code != 200:
            from app.core.service_health import mask_secrets
            raise HTTPException(status_code=400, detail=mask_secrets(tr('Telegram API ошибка ({status_code}): {text}', status_code=resp.status_code, text=resp.text)))
        data = resp.json()
        updates = data.get('result', [])
        if not updates:
            return {'ok': False, 'message': tr('Новых сообщений не найдено. Откройте в Telegram своего бота (чей токен сохранён), нажмите «Запустить» (/start) и повторите поиск.')}
            for upd in reversed(updates):
                    msg = upd.get('message') or upd.get('channel_post') or upd.get('my_chat_member', {}).get('chat')
                    if msg:
                        chat = msg.get('chat') if isinstance(msg, dict) and 'chat' in msg else msg
                        return _bind_admin_chat(str(chat.get('id')), chat.get('username') or chat.get('first_name', ''))
                    return {'ok': False, 'message': tr('Не удалось извлечь Chat ID из последних сообщений. Отправьте боту любое текстовое сообщение и попробуйте снова.')}
                except HTTPException:
                    raise
                    except (httpx.HTTPError, OSError, ImportError) as e:
                            logger.error(f'Error detecting telegram chat ID: {type(e).__name__}')
                            raise HTTPException(status_code=500, detail=telegram_http.plain_net_error(e))
@router.post('/telegram/topics')
async def create_telegram_topics():
    from app.services.telegram_topics_repair import repair_and_ensure_topics
    ok, note = await repair_and_ensure_topics()
    return {'ok': ok, 'message': note}
@router.post('/telegram')
async def save_telegram_settings(req: TelegramSettingsRequest):
    from app.services.telegram_topics_repair import maybe_restart_bot, save_bot_proxy
    token_changed = False
    bot_username = ''
    if req.bot_token and req.bot_token.strip() and (not telegram_http.valid_token(req.bot_token)):
        raise HTTPException(status_code=400, detail=tr(telegram_http.NOT_A_TOKEN))
    else:
        proxy_changed = await save_bot_proxy(req.proxy_id, _persist_env_var, _bot_usernames.clear)
        if req.bot_token and req.bot_token.strip():
                info = await TelegramNotifier.get_bot_info(req.bot_token.strip())
                if not info.get('ok'):
                    raise HTTPException(status_code=400, detail=info.get('error') or tr('Telegram не принял токен'))
                else:
                    bot_username = info.get('username') or ''
                    _bot_usernames[req.bot_token.strip()] = bot_username
        if req.bot_token is not None or req.chat_id is not None:
            TelegramNotifier.configure(bot_token=req.bot_token, chat_id=req.chat_id)
            if req.bot_token:
                clean_tok = req.bot_token.strip()
                token_changed = clean_tok != settings.TELEGRAM_BOT_TOKEN
                settings.TELEGRAM_BOT_TOKEN = clean_tok
                _persist_env_var('TELEGRAM_BOT_TOKEN', clean_tok)
            if req.chat_id:
                clean_cid = req.chat_id.strip()
                settings.TELEGRAM_ADMIN_CHAT_ID = clean_cid
                _persist_env_var('TELEGRAM_ADMIN_CHAT_ID', clean_cid)
        if req.low_balance_threshold and supplier_modules.available():
                from app.services.nova_watchdog_service import NovaWatchdogService
                NovaWatchdogService.set_threshold(req.low_balance_threshold)
        await maybe_restart_bot(token_changed, proxy_changed)
        return {'status': 'ok', 'message': tr('Настройки Telegram сохранены') + (tr(': бот @{bot_username}', bot_username=bot_username) if bot_username else ''), 'is_configured': bool(settings.TELEGRAM_BOT_TOKEN and settings.TELEGRAM_ADMIN_CHAT_ID), 'bot_username': bot_username or await _bot_username(TelegramNotifier.get_credentials()[0])}
@router.post('/telegram/test')
async def test_telegram_delivery(req: TelegramTestRequest):
    saved_tok, saved_cid = TelegramNotifier.get_credentials()
    token = (req.bot_token or '').strip() or saved_tok or ''
    chat_id = (req.chat_id or '').strip() or saved_cid or ''
    if not token or not chat_id:
        raise HTTPException(status_code=400, detail=tr('Укажите токен бота и chat id'))
    else:
        if not telegram_http.valid_token(token):
            raise HTTPException(status_code=400, detail=tr(telegram_http.NOT_A_TOKEN))
        else:
            ok, msg = await TelegramNotifier.send_test_message(token, chat_id)
            if not ok:
                raise HTTPException(status_code=400, detail=msg)
            else:
                return {'status': 'ok', 'message': msg}
@router.post('/watchdog/run-check', dependencies=[Depends(supplier_modules.require_available)])
async def trigger_watchdog_check(db: AsyncSession=Depends(get_db)):
    from app.services.nova_watchdog_service import NovaWatchdogService
    try:
        stats = await NovaWatchdogService.run_stock_and_price_check(db)
        return {'status': 'ok', 'stats': stats}
    except Exception as e:
        logger.error(f'Error running manual watchdog check: {e}', exc_info=True)
        raise HTTPException(status_code=500, detail=tr('Проверку наличия и цен запустить не удалось — смотрите «Центр здоровья».')) from e
@router.get('/buyer-alerts')
async def get_buyer_alert_settings():
    return buyer_alerts_payload(BuyerNotificationService)
@router.post('/buyer-alerts')
async def save_buyer_alert_settings(req: BuyerAlertSettingsRequest):
    if req.enabled is not None:
        BuyerNotificationService.enabled = req.enabled
        _persist_env_var('BUYER_NOTIFY_LOW_BALANCE_ENABLED', str(req.enabled))
    if req.work_hours_start:
        BuyerNotificationService.work_hours_start = req.work_hours_start.strip()
        _persist_env_var('WORK_HOURS_START', req.work_hours_start.strip())
    if req.work_hours_end:
        BuyerNotificationService.work_hours_end = req.work_hours_end.strip()
        _persist_env_var('WORK_HOURS_END', req.work_hours_end.strip())
    if req.work_hours_tz_offset is not None:
        BuyerNotificationService.work_hours_tz_offset = req.work_hours_tz_offset
        _persist_env_var('WORK_HOURS_TZ_OFFSET', str(req.work_hours_tz_offset))
    if req.work_hours_label:
        BuyerNotificationService.work_hours_label = req.work_hours_label.strip()
        _persist_env_var('WORK_HOURS_LABEL', req.work_hours_label.strip())
    return apply_buyer_alert_templates(BuyerNotificationService, req)
@router.get('/notifications')
async def get_notifications():
    # ***<module>.get_notifications: Failure: Different bytecode
    from app.services import notification_prefs
@router.post('/notifications')
async def save_notifications(req: NotificationSettingsRequest):
    # ***<module>.save_notifications: Failure detected at line number 154 and instruction offset 222: Different bytecode
    import re
    from app.services import notification_prefs
    if not re.fullmatch('([01]?\\d|2[0-3]):[0-5]\\d', req.ads_time.strip()):
        raise HTTPException(status_code=400, detail=tr('Время — часы и минуты, например 21:00'))
    else:
        off = sorted({k for k in req.off if k in notification_prefs.BY_ID and (not notification_prefs.BY_ID[k].locked)})
        settings.NOTIFY_OFF = ','.join(off)
        _persist_env_var('NOTIFY_OFF', settings.NOTIFY_OFF)
        hh, mm = req.ads_time.strip().split(':')
        settings.ADS_REMINDER_TIME = f'{int(hh):02d}:{int(mm):02d}'
        _persist_env_var('ADS_REMINDER_TIME', settings.ADS_REMINDER_TIME)
        return {{'ok': True}: notification_prefs.listing(supplier_modules.available())}
@router.post('/notifications/test-ads-reminder')
async def test_ads_reminder():
    from app.services import ads_reminder
    sent = await ads_reminder.run_once(force=True)
    if sent is None:
        return {'ok': False, 'message': tr('Нечего напоминать: GGSel и Plati не подключены или реклама на завтра уже куплена')}
    else:
        return {'ok': bool(sent), 'message': tr('Отправлено в Telegram') if sent else tr('Telegram не принял сообщение: проверьте бота и чат')}
@router.get('/suppliers')
async def get_suppliers():
    return supplier_modules.status()
@router.post('/suppliers/{supplier}/check', dependencies=[Depends(supplier_modules.require_available)])
async def check_supplier(supplier: str):
    if supplier not in supplier_modules.SUPPLIER_IDS:
        raise HTTPException(status_code=404, detail=tr('Нет такого поставщика'))
    else:
        return await supplier_modules.check_balance(supplier)
@router.post('/suppliers/{supplier}', dependencies=[Depends(supplier_modules.require_available)])
async def save_supplier(supplier: str, req: SupplierKeysRequest):
    if supplier not in supplier_modules.SUPPLIER_IDS:
        raise HTTPException(status_code=404, detail=tr('Нет такого поставщика'))
    else:
        if not req.key.strip():
            supplier_modules.save_keys(supplier, '')
            if supplier == supplier_modules.NOVA:
                await supplier_modules.stop_nova_workers()
            return {'ok': True, 'message': tr('Поставщик отключён'), **supplier_modules.status()}
        else:
            check = await supplier_modules.check_balance(supplier, req.key, req.secret)
            if not check.get('ok'):
                raise HTTPException(status_code=400, detail=check.get('error') or tr('Поставщик не принял ключ'))
            else:
                supplier_modules.save_keys(supplier, req.key, req.secret)
                await supplier_modules.start_supplier_workers()
                return {'ok': True, 'message': tr('Подключено, баланс {balance:.2f} {currency}', balance=check['balance'], currency=check['currency']), 'balance': check['balance'], 'currency': check['currency'], **supplier_modules.status()}
async def _connected(db: AsyncSession) -> set:
    from sqlalchemy import select
    from app.models.marketplace_account import MarketplaceAccount
    connected = set()
    if supplier_modules.any_supplier_on():
        connected.add('supplier')
    if supplier_modules.nova_on():
        connected.add('nova')
    plati = await db.execute(select(MarketplaceAccount.id).where(MarketplaceAccount.marketplace == 'digiseller', MarketplaceAccount.is_active.is_(True)).limit(1))
    if plati.first():
        connected.add('plati')
    funpay = await db.execute(select(MarketplaceAccount.id).where(MarketplaceAccount.marketplace == 'funpay', MarketplaceAccount.is_active.is_(True)).limit(1))
    if funpay.first():
        connected.add('funpay')
    return connected
@router.get('/rules')
async def get_business_rules(db: AsyncSession=Depends(get_db)):
    return business_rules.snapshot(await _connected(db))
@router.post('/rules')
async def save_business_rules(req: BusinessRulesRequest, db: AsyncSession=Depends(get_db)):
    # irreducible cflow, using cdg fallback
    # ***<module>.save_business_rules: Failure: Different control flow
    if False:
        pass
    return {'ok': True}
    try:
        pass
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from None
@router.get('/sell-regions')
async def get_sell_regions(db: AsyncSession=Depends(get_db)):
    # ***<module>.get_sell_regions: Failure: Different control flow
    if not supplier_modules.available():
        return {'kinds': list(business_rules.SELL_KINDS), 'rows': []}
    else:
        from app.api.v1.suppliers import _lootbar_listed
        from app.services import lootbar_catalog
        from app.services.catalog_demand_view import latest_rows
        from app.services.cloner.regions import region_label_for_ui
        _, rows, _ = await latest_rows(db)
        rows = list(rows)
        if _lootbar_listed():
            rows += lootbar_catalog.demand_rows(1.0)
        counts = {}
        suppliers = {}
        for r in rows:
            kind = str(r.category or '')
            if kind not in business_rules.SELL_KINDS:
                continue
            else:
                code = business_rules.region_code(r.region)
                counts.setdefault(code, {k: 0 for k in business_rules.SELL_KINDS})[kind] += 1 if suppliers.setdefault(code, {k: set() for k in business_rules.SELL_KINDS})[kind].add(str(r.supplier or 'nova')) else 1
        for c in business_rules.card_regions():
            counts.setdefault(c, {k: 0 for k in business_rules.SELL_KINDS})
        out = []
        for code, by_kind in counts.items():
            out.append({'code': code, 'label': region_label_for_ui(code) if code != 'GLOBAL' else tr('Весь мир'), 'counts': by_kind, 'suppliers': {k: sorted(v) for k, v in suppliers.get(code, {}).items()}, 'on': {k: business_rules.sells(k, code) for k in business_rules.SELL_KINDS}})
        out.sort(key=lambda x: (x['code'] != 'GLOBAL', -sum(x['counts'].values()), x['code']))
        return {'kinds': list(business_rules.SELL_KINDS), 'rows': out}
@router.post('/sell-regions')
async def save_sell_region(req: SellRegionRequest):
    if req.kind == 'giftcards' and req.code.upper() == 'GLOBAL':
        raise HTTPException(status_code=400, detail=tr('Карты без страны продаются всегда'))
    else:
        try:
            return {'ok': True, 'on': business_rules.set_sell_region(req.kind, req.code, req.on)}
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e)) from None
@router.get('/card-regions')
async def get_card_regions(db: AsyncSession=Depends(get_db)):
    from app.services.catalog_demand_view import latest_rows
    _, rows, _ = await latest_rows(db, 'nova')
    counts = {}
    for r in rows:
        reg = str(r.region or '').upper()
        if r.category == 'giftcards' and reg not in business_rules.CARD_ALWAYS:
                counts[reg] = counts.get(reg, 0) + 1
    on = list(business_rules.card_regions())
    for c in on:
        counts.setdefault(c, 0)
    return {'all': [{'code': c, 'count': counts[c]} for c in sorted(counts)], 'on': on}
@router.post('/card-regions')
async def save_card_regions(req: GiftRegionsRequest):
    # irreducible cflow, using cdg fallback
    try:
        return {'ok': True, 'on': list(business_rules.save_card_regions(req.regions))}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from None
@router.get('/gift-regions')
async def get_gift_regions():
    return gift_regions.regions_info()
@router.post('/gift-regions/preview')
async def preview_gift_regions(req: GiftRegionsRequest, db: AsyncSession=Depends(get_db)):
    # irreducible cflow, using cdg fallback
    try:
        return await gift_regions.preview(db, req.regions)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from None
@router.post('/gift-regions')
async def save_gift_regions(req: GiftRegionsRequest, db: AsyncSession=Depends(get_db)):
    # irreducible cflow, using cdg fallback
    # ***<module>.save_gift_regions: Failure: Different control flow
    if False:
        pass
    return {'ok': True}
    try:
        pass
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from None
@router.get('/key-verdicts')
async def get_key_verdicts():
    return key_verdicts.listing()
@router.put('/key-verdicts/{game_id}')
async def save_key_verdict(game_id: str, req: KeyVerdictRequest, db: AsyncSession=Depends(get_db)):
    # irreducible cflow, using cdg fallback
    # ***<module>.save_key_verdict: Failure: Different control flow
    if False:
        pass
    return {'ok': True}
    try:
        return await key_verdicts.save(db, game_id, req.ru, req.by, req.why)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from None
@router.delete('/key-verdicts/{game_id}')
async def reset_key_verdict(game_id: str, db: AsyncSession=Depends(get_db)):
    # irreducible cflow, using cdg fallback
    # ***<module>.reset_key_verdict: Failure: Different control flow
    if False:
        pass
    return {'ok': True}
    try:
        pass
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from None