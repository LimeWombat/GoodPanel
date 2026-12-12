# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/telegram_bot_service.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import asyncio
import html
import json
import logging
import re
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional
import httpx
from sqlalchemy import func, select
from app.connectors.digiseller_client import DigisellerClient
from app.connectors.funpay import FunPayConnector
from app.connectors.ggsel_client import GGselClient
from app.core import service_health
from app.core.background import spawn
from app.core.config import settings
from app.core.crypto import decrypt_secret
from app.core.i18n import tr
from app.core.service_health import mask_secrets
from app.core.shared_transport import get_shared_client
from app.db.session import async_session_factory
from app.models.cloned_lot import ClonedLot
from app.models.marketplace_account import MarketplaceAccount
from app.models.order import Order, OrderStatus
from app.models.product import Product
from app.services import funpay_auth_alert, supplier_modules, telegram_http
from app.services.telegram_bot_ggsel import activate_vetted
from app.services.telegram_bot_poll import STALE_POLL_PAUSE_S, select_new_updates
from app.services.telegram_notifier import TOPIC_IMPORTANT, TOPIC_INFO, TelegramNotifier
from app.services.telegram_topics_repair import normalize_command, repair_and_ensure_topics, send_bot_message
logger = logging.getLogger('telegram_bot_service')
OFFSET_FILE = 'telegram_bot_offset.json'
def _offset_path() -> Path:
    return Path(settings.DATA_DIR) / OFFSET_FILE
def _load_offset() -> int:
    try:
        return int(json.loads(_offset_path().read_text(encoding='utf-8')).get('offset') or 0)
    except (OSError, ValueError, AttributeError):
        return 0
def _save_offset(offset: int) -> None:
    try:
        path = _offset_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({'offset': offset}), encoding='utf-8')
    except OSError as e:
        logger.warning(f'[TelegramBot] Could not keep the update offset: {e}')
        return
MENU_MARKETS = ('ggsel', 'funpay', 'digiseller')
MARKET_ICONS = {'ggsel': '🛒', 'funpay': '🟣', 'digiseller': '🟢'}
MARKET_NAMES = {'ggsel': 'GGsel', 'funpay': 'FunPay', 'digiseller': 'Plati'}
LOT_MARKETS = ('ggsel', 'funpay')
class TelegramBotService:
    _task: Optional[asyncio.Task] = None
    _is_running: bool = False
    _client: Optional[httpx.AsyncClient] = None
    last_seen_chat: Optional[Dict[str, str]] = None
    _reply_threads: Dict[str, Optional[int]] = {}
    _user_states: Dict[int, Dict[str, Any]] = {}
    LOTS_TTL_SECONDS = {'ggsel': 300, 'funpay': 900}
    _lot_cache: Dict[str, List[Dict[str, Any]]] = {}
    _cache_time: Dict[str, float] = {}
    _lot_error: Dict[str, bool] = {}
    _lot_locks: Dict[str, asyncio.Lock] = {}
    @classmethod
    async def start(cls):
        if cls._is_running:
            return
        else:
            token = settings.TELEGRAM_BOT_TOKEN
            if not token or ':' not in token:
                logger.warning('[TelegramBot] TELEGRAM_BOT_TOKEN not configured or invalid, bot disabled.')
                service_health._state('telegram').note = tr('Бот не настроен — «Настройки → Telegram»')
                return
            else:
                cls._is_running = True
                cls._client = get_shared_client()
                cls._task = spawn(cls._poll_loop(), name='telegram_bot')
                cls._refresh_lots_in_background('ggsel')
                spawn(cls._setup_topics(), name='telegram-topics')
                logger.info('[TelegramBot] Interactive Telegram Bot started.')
    @classmethod
    async def _setup_topics(cls):
        if not settings.TELEGRAM_ADMIN_CHAT_ID:
            return
        else:
            ok, note = await TelegramNotifier.ensure_topics()
            logger.info(f'[TelegramBot] Topics: {note}')
            if ok:
                renamed = await TelegramNotifier.sync_topic_names()
                logger.info(f'[TelegramBot] Tab names set: {renamed}')
    @classmethod
    async def restart(cls) -> None:
        await cls.stop()
        await cls.start()
    @classmethod
    async def stop(cls):
        cls._is_running = False
        if cls._task and (not cls._task.done()):
                cls._task.cancel()
                try:
                    await cls._task
                except asyncio.CancelledError:
                    pass
        cls._client = None
        logger.info('[TelegramBot] Interactive Telegram Bot stopped.')
    @classmethod
    async def send_emergency_alert(cls, title: str, details: str):
        admin_chat_id = settings.TELEGRAM_ADMIN_CHAT_ID
        token = settings.TELEGRAM_BOT_TOKEN
        if not token or ':' not in token or (not admin_chat_id):
            logger.warning(f'[TelegramBot] Cannot send emergency alert: bot token missing. Alert: {title}')
            return
        else:
            text = tr('🚨 <b>[КРИТИЧЕСКИЙ СБОЙ ХАБА]</b> 🚨\n\n<b>{title}</b>\n<code>{item}</code>\n\n🕒 {value}', title=title, item=details[:1500], value=datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC'))
            payload = {'chat_id': admin_chat_id, 'text': text, 'parse_mode': 'HTML'}
            thread_id = TelegramNotifier.thread_for(TOPIC_IMPORTANT, admin_chat_id)
            if thread_id:
                payload['message_thread_id'] = thread_id
            try:
                client = cls._client if cls._client and (not cls._client.is_closed) else get_shared_client()
                await telegram_http.post(token, 'sendMessage', payload, direct=client)
                logger.info(f'[TelegramBot] Emergency alert delivered: {title}')
            except Exception as e:
                logger.error(f'[TelegramBot] Failed to send emergency alert: {type(e).__name__}')
    @classmethod
    async def _send_message(cls, chat_id: int | str, text: str, reply_markup: Optional[Dict[str, Any]]=None) -> Optional[int]:
        token = settings.TELEGRAM_BOT_TOKEN
        if not token or not cls._client:
            return None
        else:
            return await send_bot_message(token, cls._client, chat_id, text, reply_markup, cls._reply_threads)
    @classmethod
    async def _edit_message(cls, chat_id: int | str, message_id: int, text: str, reply_markup: Optional[Dict[str, Any]]=None) -> bool:
        token = settings.TELEGRAM_BOT_TOKEN
        if not token or not cls._client:
            return False
        else:
            payload = {'chat_id': chat_id, 'message_id': message_id, 'text': text, 'parse_mode': 'HTML', 'disable_web_page_preview': True}
            if reply_markup:
                payload['reply_markup'] = reply_markup
            try:
                r = await telegram_http.post(token, 'editMessageText', payload, direct=cls._client)
                return r.status_code == 200
            except Exception as e:
                logger.error(f'[TelegramBot] Error in _edit_message: {type(e).__name__}')
                return False
    @classmethod
    async def _answer_callback(cls, callback_query_id: str, text: str='', show_alert: bool=False) -> bool:
        token = settings.TELEGRAM_BOT_TOKEN
        if not token or not cls._client:
            return False
        else:
            payload = {'callback_query_id': callback_query_id, 'show_alert': show_alert}
            if text:
                payload['text'] = text
            try:
                r = await telegram_http.post(token, 'answerCallbackQuery', payload, direct=cls._client, timeout=8.0, retry=False)
                return r.status_code == 200
            except Exception as e:
                logger.error(f'[TelegramBot] Error in _answer_callback: {type(e).__name__}')
                return False
    @classmethod
    async def _get_account(cls, marketplace: str) -> Optional[MarketplaceAccount]:
        # irreducible cflow, using cdg fallback
        async with async_session_factory() as db:
            stmt = select(MarketplaceAccount).where(MarketplaceAccount.marketplace == marketplace, MarketplaceAccount.is_active == True)
            res = await db.execute(stmt)
            acc = res.scalars().first()
            if not acc:
                stmt_any = select(MarketplaceAccount).where(MarketplaceAccount.marketplace == marketplace)
                res_any = await db.execute(stmt_any)
                acc = res_any.scalars().first()
            return acc
    @classmethod
    async def _proxy_url(cls, acc: MarketplaceAccount) -> Optional[str]:
        from app.services import account_proxy
        return await account_proxy.proxy_url(None, acc)
    @classmethod
    async def _get_ggsel_client(cls) -> Optional[GGselClient]:
        acc = await cls._get_account('ggsel')
        if not acc or not acc.credentials_encrypted:
            return None
        else:
            raw = decrypt_secret(acc.credentials_encrypted)
            return GGselClient(api_key=raw, proxy=await cls._proxy_url(acc), seller_id=acc.seller_id)
    @classmethod
    async def _get_funpay_connector(cls) -> Optional[FunPayConnector]:
        acc = await cls._get_account('funpay')
        if not acc or not acc.credentials_encrypted:
            return None
        else:
            raw = decrypt_secret(acc.credentials_encrypted)
            conn = FunPayConnector(golden_key=raw, proxy=await cls._proxy_url(acc))
            if acc.seller_id and str(acc.seller_id) not in ['0', 'unknown']:
                    conn.user_id = str(acc.seller_id)
            if acc.currency:
                conn.currency = acc.currency
            return conn
    @classmethod
    async def _get_lots_for_mkt(cls, mkt: str, force_refresh: bool=False) -> List[Dict[str, Any]]:
        cached = cls._lot_cache.get(mkt)
        if cached is not None and (not force_refresh):
            cls._refresh_if_stale(mkt)
            return cached
        else:
            return await cls._load_lots(mkt)
    @classmethod
    def _refresh_if_stale(cls, mkt: str) -> None:
        age = time.time() - cls._cache_time.get(mkt, 0)
        if age < cls.LOTS_TTL_SECONDS.get(mkt, 300):
            return
        else:
            cls._refresh_lots_in_background(mkt)
    @classmethod
    def _refresh_lots_in_background(cls, mkt: str) -> None:
        if not cls._lot_locks.setdefault(mkt, asyncio.Lock()).locked():
            spawn(cls._load_lots(mkt), name=f'telegram-lots-{mkt}')
    @classmethod
    def _lots_snapshot(cls, mkt: str) -> tuple[List[Dict[str, Any]], bool]:
        cached = cls._lot_cache.get(mkt)
        if cached is None:
            cls._refresh_lots_in_background(mkt)
            return ([], not cls._lot_error.get(mkt, False))
        else:
            cls._refresh_if_stale(mkt)
            return (cached, False)
    @classmethod
    def _patch_cached_lot(cls, mkt: str, lot_id: str, **fields: Any) -> None:
        for lot in cls._lot_cache.get(mkt, []):
            if str(lot['id']) == str(lot_id):
                lot.update(fields)
    @classmethod
    async def _load_lots(cls, mkt: str) -> List[Dict[str, Any]]:
        async with cls._lot_locks.setdefault(mkt, asyncio.Lock()):
            return await cls._fetch_lots(mkt)
    @classmethod
    async def _fetch_lots(cls, mkt: str) -> List[Dict[str, Any]]:
        now = time.time()
        lots = []
        failed = False
        try:
            if mkt == 'ggsel':
                client = await cls._get_ggsel_client()
                if client is None:
                    failed = True
                else:
                    offers = await client.list_all_offers(max_pages=100)
                    failed = not offers
                    for o in offers:
                        o_id = str(o.get('id') or o.get('offer_id') or '')
                        if not o_id:
                            continue
                        else:
                            title = o.get('title_ru') or o.get('title') or o.get('title_en') or tr('Лот GGsel')
                            status = str(o.get('status') or o.get('state') or 'draft').lower()
                            lots.append({'id': o_id, 'lot_id': o_id, 'title': title, 'price': float(o.get('price') or 0.0), 'is_active': status == 'active', 'status': status, 'mkt': 'ggsel', 'url': f'https://ggsel.net/catalog/product/{o_id}'})
            else:
                if mkt == 'funpay':
                    fp = await cls._get_funpay_connector()
                    if fp is None:
                        failed = True
                    else:
                        async with fp:
                            my_lots = await fp.fetch_my_lots()
                        failed = not my_lots
                        for l in my_lots:
                            l_id = str(l.get('lot_id') or l.get('id'))
                            title = l.get('title') or l.get('description') or tr('Лот FunPay')
                            is_active = bool(l.get('is_active', True))
                            lots.append({'id': l_id, 'lot_id': l_id, 'title': title, 'price': float(l.get('price', 0.0)), 'is_active': is_active, 'status': 'active' if is_active else 'paused', 'mkt': 'funpay', 'url': f'https://funpay.com/lots/offer?id={l_id}'})
        except Exception as e:
            logger.error(f'[TelegramBot] Error fetching {mkt} lots: {e}')
            failed = True
        cls._lot_error[mkt] = failed
        if failed:
            return cls._lot_cache.get(mkt, [])
        else:
            cls._lot_cache[mkt] = lots
            cls._cache_time[mkt] = now
            return lots
    @classmethod
    def _invalidate_cache(cls, mkt: Optional[str]=None):
        if mkt:
            cls._lot_cache.pop(mkt, None)
        else:
            cls._lot_cache.clear()
    @staticmethod
    def _money(amount: float, currency: str) -> str:
        sign = {'USD': '$', 'RUB': '₽', 'RUR': '₽'}.get((currency or '').upper())
        if sign == '$':
            return f'${amount:,.2f}'
        else:
            return f'{amount:,.2f} {sign or currency}'
    @classmethod
    async def _balance_line(cls, marketplace: str) -> str:
        acc = await cls._get_account(marketplace)
        if not acc or not acc.credentials_encrypted:
            return tr('не подключён')
        else:
            if marketplace == 'funpay':
                return await cls._funpay_balance_text()
            else:
                live = None
                currency = acc.currency or 'RUB'
                try:
                    if marketplace == 'ggsel':
                        client = await cls._get_ggsel_client()
                        data = await client.fetch_balance(acc.seller_id) if client else None
                        if data and data.get('amount_t_free') is not None:
                                live, currency = (float(data['amount_t_free']), 'USD')
                    else:
                        if marketplace == 'digiseller' and str(acc.seller_id or '').isdigit():
                                raw = decrypt_secret(acc.credentials_encrypted)
                                data = await DigisellerClient(int(acc.seller_id), raw, proxy=await cls._proxy_url(acc)).fetch_balance()
                                if data:
                                    for key in ['amount_t_free', 'balance', 'amount']:
                                        if data.get(key) is not None:
                                            live = float(data[key])
                                            break
                except Exception as e:
                    logger.warning(f'[TelegramBot] Live {marketplace} balance failed: {type(e).__name__}')
                if live is not None:
                    return cls._money(live, currency)
                else:
                    if acc.balance is not None and acc.last_sync_at:
                        return tr('{value} (из кэша)', value=cls._money(float(acc.balance), currency))
                    else:
                        return tr('недоступен')
    @classmethod
    async def _supplier_lines(cls) -> List[str]:
        # ***<module>.TelegramBotService._supplier_lines: Failure: Different control flow
        async def nova() -> str:
            # irreducible cflow, using cdg fallback
            # ***<module>.TelegramBotService._supplier_lines.nova: Failure: Compilation Error
            from app.connectors.nova_gifts_client import NovaGiftsClient
            bal = await NovaGiftsClient(api_key=settings.NOVA_GIFTS_API_KEY).get_balance()
            if not bal.get('ok'):
                return tr('недоступен')
                return cls._money(float(bal.get('balance') or 0), bal.get('currency') or 'USD')
                    except Exception:
                        return tr('недоступен')
            # irreducible cflow, using cdg fallback
            # ***<module>.TelegramBotService._supplier_lines.dessly, None: Failure: Compilation Error
            from app.connectors.desslyhub_client import DesslyHubClient
            client = DesslyHubClient()
            if not client.configured:
                return tr('не подключён')
                bal = await client.get_balance()
                if not bal.get('ok'):
                    return tr('недоступен')
                    return cls._money(float(bal.get('available_balance') or bal.get('balance') or 0), 'USD')
                        except Exception:
                            return tr('недоступен')
        shown = [(label, fn) if on else (label, fn) for on, label, fn in [(supplier_modules.nova_on(), '🎁 <b>Nova Gifts:</b>', nova), (supplier_modules.dessly_on(), '🔷 <b>Desslyhub:</b>', dessly)]]
        texts = await asyncio.gather(*(fn() for _, fn in shown))
        return [f'• {label} <code>{text}</code>' for (label, _), text in zip(shown, texts, strict=True)]
    @classmethod
    async def _orders_today(cls) -> Dict[str, Any]:
        # ***<module>.TelegramBotService._orders_today: Failure: Compilation Error
        msk = timezone(timedelta(hours=3))
        start = datetime.now(msk).replace(hour=0, minute=0, second=0, microsecond=0).astimezone(timezone.utc)
        skip = (OrderStatus.REFUNDED.value, OrderStatus.FAILED.value)
        async with async_session_factory() as db:
            rows = (await db.execute(select(Order.marketplace, func.count(Order.id)).where(Order.created_at >= start, Order.status.notin_(skip)).group_by(Order.marketplace))).all()
            manual = (await db.execute(select(func.count(Order.id)).where(Order.status == OrderStatus.REQUIRES_MANUAL.value))).scalar_one()
        <Code311 code object _offset_path at 0x11c71d590, file app/services/telegram_bot_service.py>, line 40 = {m: int(n) for m, n in rows}
        return {'per_market': int, 'manual': manual or 0}
    @staticmethod
    def _lots_line(label: str, lots: List[Dict[str, Any]], failed: bool, loading: bool=False) -> str:
        if loading:
            return tr('• {label}: <i>⏳ считаю (до минуты), нажмите «Обновить»</i>', label=label)
        else:
            if failed and (not lots):
                return tr('• {label}: <i>не удалось прочитать</i>', label=label)
            else:
                active = sum((1 for l in lots if l['is_active']))
                note = tr(' <i>(данные могли устареть)</i>') if failed else ''
                return tr('• {label}: <b>{active}</b> активных / {count} всего{note}', label=label, active=active, count=len(lots), note=note)
    @classmethod
    async def _connected_markets(cls) -> List[str]:
        found = await asyncio.gather(*(cls._get_account(m) for m in MENU_MARKETS))
        return [m for m, acc in zip(MENU_MARKETS, found, strict=True) if acc and acc.credentials_encrypted]
    @classmethod
    async def render_main_menu(cls, chat_id: int | str, message_id: Optional[int]=None):
        markets = await cls._connected_markets()
        balances, supplier_lines, orders = await asyncio.gather(asyncio.gather(*(cls._balance_line(m) for m in markets)), cls._supplier_lines(), cls._orders_today())
        lots = {m: cls._lots_snapshot(m) for m in markets if m in LOT_MARKETS}
        per_market = orders['per_market']
        order_lines = [f'• {MARKET_ICONS[m]} {MARKET_NAMES[m]}: <b>{per_market.get(m, 0)}</b>' for m in markets]
        total_orders = sum(per_market.values())
        manual = orders['manual']
        manual_line = tr('\n🚨 Ждут ручной выдачи: <b>{manual}</b>', manual=manual) if manual else ''
        stamp = datetime.now(timezone(timedelta(hours=3))).strftime(tr('%H:%M МСК'))
        if not markets:
            panel = (settings.PUBLIC_URL or '').rstrip('/') if settings.EDITION != 'windows' else ''
            where = tr('в панели: {panel}/accounts', panel=panel) if panel else tr('в панели, раздел «Аккаунты»')
            text = tr('📊 <b>Общая информация</b>\n\nПлощадки ещё не подключены. Подключите FunPay, GGSel или Plati {where} — здесь появятся балансы, лоты и заказы.\n\n<i>Обновлено в {stamp}.</i>', where=where, stamp=stamp)
            keyboard = {'inline_keyboard': [[{'text': tr('🔄 Обновить'), 'callback_data': 'cmd:menu'}]]}
        else:
            balance_lines = [f'• {MARKET_ICONS[m]} <b>{MARKET_NAMES[m]}:</b> <code>{b}</code>' for m, b in zip(markets, balances, strict=True)]
            text = tr('📊 <b>Общая информация</b>\n\n💰 <b>Балансы площадок:</b>\n') + '\n'.join(balance_lines) + '\n\n'
            if supplier_lines:
                text += tr('🏭 <b>Балансы поставщиков:</b>\n') + '\n'.join(supplier_lines) + '\n\n'
            if lots:
                lot_lines = [cls._lots_line(f'{MARKET_ICONS[m]} {MARKET_NAMES[m]}', items, cls._lot_error.get(m, False), loading) for m, (items, loading) in lots.items()]
                text += tr('📦 <b>Лоты:</b>\n') + '\n'.join(lot_lines) + '\n\n'
            text += tr('🧾 <b>Заказы за сегодня:</b> {total_orders}\n', total_orders=total_orders) + '\n'.join(order_lines) + manual_line + tr('\n\n<i>Обновлено в {stamp}. Выберите раздел:</i>', stamp=stamp)
            rows = []
            lot_buttons = [{'text': tr('{item} Лоты {item2}', item=MARKET_ICONS[m], item2=MARKET_NAMES[m]) + ('' if loading else f' ({len(items)})'), 'callback_data': f'lots:{m}:0'} for m, (items, loading) in lots.items()]
            if lot_buttons:
                rows.append(lot_buttons)
            if 'funpay' in markets:
                rows.append([{'text': tr('🚀 Поднять все лоты FunPay'), 'callback_data': 'action:raise_fp'}])
            rows.append([{'text': tr('🔄 Обновить балансы и статус'), 'callback_data': 'cmd:menu'}])
            keyboard = {'inline_keyboard': rows}
        if message_id:
            await cls._edit_message(chat_id, message_id, text, keyboard)
        else:
            await cls._send_message(chat_id, text, keyboard)
    @classmethod
    async def _funpay_balance_text(cls) -> str:
        # irreducible cflow, using cdg fallback
        # ***<module>.TelegramBotService._funpay_balance_text: Failure: Compilation Error
        from app.services.order_sync_watcher import OrderSyncWatcher
        acc = await cls._get_account('funpay')
        if not acc or not acc.credentials_encrypted:
            return tr('Не настроен')
        else:
            if (conn := OrderSyncWatcher._funpay_connectors.get(acc.id)) and conn.user_id:
                return f"{conn.balance:,.2f} {conn.currency or 'RUB'}"
            else:
                fp = await cls._get_funpay_connector()
            async with fp:
                prof = await fp.get_profile_and_balance()
            await funpay_auth_alert.observe_profile(acc, prof)
            if not prof.get('authenticated'):
                return tr('Ошибка связи')
                return f"{float(prof.get('balance') or 0):,.2f} {prof.get('currency') or 'RUB'}"
                    except Exception:
                        return tr('Ошибка связи')
    @classmethod
    async def _raise_funpay(cls) -> str:
        # irreducible cflow, using cdg fallback
        # ***<module>.TelegramBotService._raise_funpay: Failure: Compilation Error
        from app.services.lot_raise_scheduler import LotRaiseScheduler
        acc = await cls._get_account('funpay')
        if not acc or not acc.credentials_encrypted:
            return tr('❌ FunPay аккаунт не настроен.')
        else:
            next_ts = LotRaiseScheduler._next_run.get(acc.id)
            last = LotRaiseScheduler._last.get(acc.id) or {}
            if next_ts and next_ts > time.time():
                msk = datetime.fromtimestamp(next_ts, tz=timezone(timedelta(hours=3))).strftime('%H:%M')
                auto = tr(' (автоматически)') if acc.auto_raise_lots else ''
                return tr('⏳ <b>Поднимать пока рано.</b>\nПоследний раз: {value}\nСледующее поднятие в <b>{msk} МСК</b>{auto}.', value=last.get('message') or '—', msk=msk, auto=auto)
            else:
                if LotRaiseScheduler._lock(acc.id).locked():
                    return tr('⏳ Поднятие уже идёт.')
            await LotRaiseScheduler.raise_account(acc, trigger='telegram')
                return tr('🚀 <b>FunPay:</b> {value}', value=(LotRaiseScheduler._last.get(acc.id) or {}).get('message', 'готово'))
                except Exception as e:
                        return tr('❌ Не удалось поднять: {item}', item=service_health.mask_secrets(e)[:200])
    @classmethod
    async def render_lots_list(cls, chat_id: int | str, message_id: int, mkt: str, page: int=0):
        if mkt not in cls._lot_cache:
            await cls._edit_message(chat_id, message_id, tr('⏳ Читаю все лоты площадки, это занимает до минуты. Откройте список ещё раз.'))
        lots = await cls._get_lots_for_mkt(mkt)
        page_size = 8
        total_pages = max(1, (len(lots) + page_size - 1) // page_size)
        page = max(0, min(page, total_pages - 1))
        start_idx = page * page_size
        page_lots = lots[start_idx:start_idx + page_size]
        mkt_title = 'GGsel' if mkt == 'ggsel' else 'FunPay'
        text = tr('📦 <b>Управление лотами {mkt_title}</b>\nВсего позиций: <b>{count}</b> | Страница: <b>{amount}/{total_pages}</b>\n\n', mkt_title=mkt_title, count=len(lots), amount=page + 1, total_pages=total_pages)
        if not page_lots:
            text += tr('<i>Лоты не найдены. Создайте первый лот в панели управления.</i>')
        inline_keyboard = []
        for idx, lot in enumerate(page_lots, start=start_idx + 1):
            badge = '🟢' if lot['is_active'] else '⏸️'
            t_short = lot['title'][:36] + '...' if len(lot['title']) > 36 else lot['title']
            text += f'{idx}. {badge} <b>{html.escape(t_short)}</b>\n'
            text += tr('   💵 Цена: <code>{price:,.2f} ₽</code>\n\n', price=lot['price'])
            toggle_label = tr('⏸️ Скрыть') if lot['is_active'] else tr('▶️ Показать')
            inline_keyboard.append([{'text': f"{badge} #{lot['id']}", 'callback_data': f"lot:{mkt}:{lot['id']}"}, {'text': f"✏️ {lot['price']:,.0f} ₽", 'callback_data': f"price:{mkt}:{lot['id']}"}, {'text': toggle_label, 'callback_data': f"toggle:{mkt}:{lot['id']}:{page}"}])
        nav_row = []
        if page > 0:
            nav_row.append({'text': tr('◀️ Назад'), 'callback_data': f'lots:{mkt}:{page - 1}'})
        nav_row.append({'text': tr('Стр {amount}/{total_pages}', amount=page + 1, total_pages=total_pages), 'callback_data': f'lots:{mkt}:{page}'})
        if page < total_pages - 1:
            nav_row.append({'text': tr('Вперед ▶️'), 'callback_data': f'lots:{mkt}:{page + 1}'})
        inline_keyboard.append(nav_row)
        inline_keyboard.append([{'text': tr('🔄 Обновить'), 'callback_data': f'lots_ref:{mkt}:{page}'}, {'text': tr('🏠 Главное меню'), 'callback_data': 'cmd:menu'}])
        await cls._edit_message(chat_id, message_id, text, {'inline_keyboard': inline_keyboard})
    @classmethod
    async def render_lot_detail(cls, chat_id: int | str, message_id: int, mkt: str, lot_id: str):
        lots = await cls._get_lots_for_mkt(mkt)
        lot = next((l for l in lots if str(l['id']) == str(lot_id)), None)
        if not lot:
            await cls._edit_message(chat_id, message_id, tr('❌ Лот не найден или был удален.'), {'inline_keyboard': [[{'text': tr('◀️ Назад к списку'), 'callback_data': f'lots:{mkt}:0'}]]})
            return
        else:
            status_text = tr('🟢 Активен (Виден покупателям)') if lot['is_active'] else tr('⏸️ На паузе / Скрыт')
            mkt_name = 'GGsel' if mkt == 'ggsel' else 'FunPay'
            text = tr('📦 <b>Карточка лота #{id} ({mkt_name})</b>\n\n🏷 <b>Название:</b> {value}\n💵 <b>Текущая цена:</b> <code>{price:,.2f} ₽</code>\n📊 <b>Статус:</b> {status_text}\n', id=lot['id'], mkt_name=mkt_name, value=html.escape(lot['title']), price=lot['price'], status_text=status_text)
            if lot.get('url'):
                text += tr('🔗 <b>Ссылка:</b> {url}\n', url=lot['url'])
            toggle_btn = tr('⏸️ Скрыть лот') if lot['is_active'] else tr('▶️ Показать / Опубликовать')
            keyboard = {'inline_keyboard': [[{'text': toggle_btn, 'callback_data': f"toggle:{mkt}:{lot['id']}:detail"}, {'text': tr('✏️ Изменить цену'), 'callback_data': f"price:{mkt}:{lot['id']}"}], [{'text': tr('◀️ К списку лотов'), 'callback_data': f'lots:{mkt}:0'}, {'text': tr('🏠 Главное меню'), 'callback_data': 'cmd:menu'}]]}
            await cls._edit_message(chat_id, message_id, text, keyboard)
    @classmethod
    async def render_price_menu(cls, chat_id: int | str, message_id: int, mkt: str, lot_id: str):
        # ***<module>.TelegramBotService.render_price_menu: Failure: Different bytecode
        lots = await cls._get_lots_for_mkt(mkt)
        lot = next((l for l in lots if str(l['id']) == str(lot_id)), None)
        if not lot:
            await cls._edit_message(chat_id, message_id, tr('❌ Лот не найден.'), {'inline_keyboard': [[{'text': tr('◀️ Назад'), 'callback_data': f'lots:{mkt}:0'}]]})
            return
        else:
            cls._user_states[int(chat_id)] = {'action': 'wait_price', 'mkt': mkt, 'lot_id': lot_id, 'price': lot['price'], 'title': lot['title']}
            text = tr('✏️ <b>Изменение цены лота #{id}</b>\n<i>{value}</i>\n\n💵 <b>Текущая цена:</b> <code>{price:,.2f} ₽</code>\n\nНажмите быструю кнопку изменения цены или <b>отправьте точную сумму в ответ сообщением</b> (например: <code>1450</code>):', id=lot['id'], value=html.escape(lot['title']), price=lot['price'])
            keyboard = {'inline_keyboard': [[{'text': '-100 ₽', 'callback_data': f"adj:{mkt}:{lot['id']}:-100"}, {'text': '-50 ₽', 'callback_data': f"adj:{mkt}:{lot['id']}:-50"}, {'text': '-10 ₽', 'callback_data': f"adj:{mkt}:{lot['id']}:-10"}], [{'text': tr('◀️ Назад к лоту'), 'callback_data': f"lot:{mkt}:{lot['id']}"}, {'text': tr('🏠 Главное меню'), 'callback_data': 'cmd:menu'}]]}
            await cls._edit_message(chat_id, message_id, text, keyboard)
    @classmethod
    async def _cloned_for_offer(cls, db: Any, mkt: str, lot_id: str) -> List[ClonedLot]:
        acc = await cls._get_account(mkt)
        stmt = select(ClonedLot).where(ClonedLot.target_lot_id.like(f'%{lot_id}'))
        if acc is not None:
            stmt = stmt.where(ClonedLot.target_account_id == acc.id)
        rows = (await db.execute(stmt)).scalars().all()
        return [c for c in rows if str(c.target_lot_id or '').split('-GG')[(-1)] == str(lot_id)]
    @classmethod
    async def execute_price_change(cls, mkt: str, lot_id: str, new_price: float) -> bool:
        # irreducible cflow, using cdg fallback
        # ***<module>.TelegramBotService.execute_price_change: Failure: Compilation Error
        success = False
        try:
            if mkt == 'ggsel':
                client = await cls._get_ggsel_client()
                if client:
                    success = await client.update_offer_price(lot_id, new_price)
            else:
                if mkt == 'funpay':
                    fp = await cls._get_funpay_connector()
                    if fp:
                        async with fp:
                            success = await fp.update_offer_price(lot_id, new_price)
        except Exception as e:
            logger.error(f'[TelegramBot] Failed updating price on {mkt} for #{lot_id}: {e}')
        if not success:
            return False
        else:
            cls._patch_cached_lot(mkt, lot_id, price=new_price)
            async with async_session_factory() as db:
                for c in await cls._cloned_for_offer(db, mkt, lot_id):
                    c.selling_price_rub = new_price
                if mkt == 'ggsel':
                    p_stmt = select(Product).where(Product.ggsel_offer_id == str(lot_id))
                else:
                    p_stmt = select(Product).where(Product.funpay_lot_id == str(lot_id))
                p_res = await db.execute(p_stmt)
                prods = p_res.scalars().all()
                for p in prods:
                    p.price = new_price
                await db.commit()
                except Exception as db_err:
                        logger.error(f'[TelegramBot] DB update price error: {db_err}')
                            return True
    @classmethod
    async def execute_toggle_status(cls, mkt: str, lot_id: str) -> Optional[bool]:
        # irreducible cflow, using cdg fallback
        # ***<module>.TelegramBotService.execute_toggle_status: Failure: Compilation Error
        lots = await cls._get_lots_for_mkt(mkt)
        lot = next((l for l in lots if str(l['id']) == str(lot_id)), None)
        if not lot:
            return
        else:
            current_active = lot['is_active']
            new_active = not current_active
            done = False
            if mkt == 'ggsel':
                client = await cls._get_ggsel_client()
                if client:
                    if new_active:
                        done = await activate_vetted(client, await cls._get_account('ggsel'), lot_id)
                    else:
                        done = bool(await client.batch_pause_offers([lot_id]))
                if mkt == 'funpay':
                    fp = await cls._get_funpay_connector()
                    if fp:
                        async with fp:
                            if new_active:
                                if not supplier_modules.available():
                                    return current_active
                                    from app.services import funpay_activation
                                    fp_acc = await cls._get_account('funpay')
                                    async with async_session_factory() as vet_db:
                                        acc_id = fp_acc.id if fp_acc else 0
                                        verdicts = await funpay_activation.vet_and_activate(vet_db, fp, acc_id, [str(lot_id)], apply=True)
                                                if not verdicts or not verdicts[0].done:
                                                    return None if not verdicts else current_active
                                                    done = True
                                done = bool(await fp.toggle_offer_active(lot_id, active=False))
                                    if not done:
                                        return
                                    else:
                                        cls._patch_cached_lot(mkt, lot_id, is_active=new_active, status='active' if new_active else 'paused')
                                        async with async_session_factory() as db:
                                            new_status = 'published' if new_active else 'paused'
                                            for c in await cls._cloned_for_offer(db, mkt, lot_id):
                                                c.status = new_status
                                            if mkt == 'ggsel':
                                                p_stmt = select(Product).where(Product.ggsel_offer_id == str(lot_id))
                                            else:
                                                p_stmt = select(Product).where(Product.funpay_lot_id == str(lot_id))
                                            p_res = await db.execute(p_stmt)
                                            for p in p_res.scalars().all():
                                                p.is_active = new_active
                                            await db.commit()
                                                    return new_active
                    except Exception as e:
                            logger.error(f'[TelegramBot] Error toggling status on {mkt}: {e}')
                                                        return new_active
                                            except Exception as db_err:
                                                    logger.error(f'[TelegramBot] DB update toggle error: {db_err}')
    @classmethod
    async def _handle_callback_query(cls, cq: Dict[str, Any]):
        # ***<module>.TelegramBotService._handle_callback_query: Failure: Different control flow
        cq_id = str(cq.get('id'))
        from_user = cq.get('from', {})
        user_id = str(from_user.get('id'))
        admin_id = str(settings.TELEGRAM_ADMIN_CHAT_ID or '').strip()
        if admin_id and user_id != admin_id:
            await cls._answer_callback(cq_id, tr('⛔ Доступ только для администратора.'), show_alert=True)
            return
        else:
            data = cq.get('data', '')
            message = cq.get('message', {})
            chat_id = message.get('chat', {}).get('id')
            message_id = message.get('message_id')
            if not chat_id or not message_id:
                await cls._answer_callback(cq_id)
                return
            else:
                cls._reply_threads[str(chat_id)] = message.get('message_thread_id')
                if data == 'cmd:menu':
                    await cls._answer_callback(cq_id, tr('🔄 Балансы обновлены!'))
                    await cls.render_main_menu(chat_id, message_id)
                else:
                    if data == 'action:raise_fp':
                        await cls._answer_callback(cq_id, tr('⏳ Проверяю, можно ли поднять...'), show_alert=False)
                        await cls._send_message(chat_id, await cls._raise_funpay())
                    else:
                        if data.startswith('lots:'):
                            parts = data.split(':')
                            mkt = parts[1]
                            page = int(parts[2]) if len(parts) > 2 and parts[2].isdigit() else 0
                            await cls._answer_callback(cq_id)
                            await cls.render_lots_list(chat_id, message_id, mkt, page)
                        else:
                            if data.startswith('lots_ref:'):
                                parts = data.split(':')
                                mkt = parts[1]
                                page = int(parts[2]) if len(parts) > 2 and parts[2].isdigit() else 0
                                await cls._answer_callback(cq_id, tr('🔄 Обновляю список, это до минуты...'))
                                await cls._edit_message(chat_id, message_id, tr('⏳ Обновляю список лотов, это занимает до минуты.'))
                                await cls._get_lots_for_mkt(mkt, force_refresh=True)
                                await cls.render_lots_list(chat_id, message_id, mkt, page)
                            else:
                                if data.startswith('lot:'):
                                    parts = data.split(':')
                                    mkt = parts[1]
                                    lot_id = parts[2]
                                    await cls._answer_callback(cq_id)
                                    await cls.render_lot_detail(chat_id, message_id, mkt, lot_id)
                                else:
                                    if data.startswith('price:'):
                                        parts = data.split(':')
                                        mkt = parts[1]
                                        lot_id = parts[2]
                                        await cls._answer_callback(cq_id)
                                        await cls.render_price_menu(chat_id, message_id, mkt, lot_id)
                                    else:
                                        if data.startswith('adj:'):
                                            parts = data.split(':')
                                            mkt = parts[1]
                                            lot_id = parts[2]
                                            delta = float(parts[3])
                                            lots = await cls._get_lots_for_mkt(mkt)
                                            lot = next((l for l in lots if str(l['id']) == str(lot_id)), None)
                                            if lot and (not lot.get('price')):
                                                await cls._answer_callback(cq_id, tr('Не знаю текущую цену лота — обновите список лотов'), show_alert=True)
                                                await cls.render_price_menu(chat_id, message_id, mkt, lot_id)
                                                return
                                            else:
                                                new_price = max(1.0, round(float(lot['price']) + delta, 2))
                                                if await cls.execute_price_change(mkt, lot_id, new_price):
                                                    await cls._answer_callback(cq_id, tr('Новая цена: {new_price:,.0f} ₽', new_price=new_price), show_alert=False)
                                                else:
                                                    await cls._answer_callback(cq_id, tr('❌ Площадка не приняла цену.'), show_alert=True)
                                                await cls.render_price_menu(chat_id, message_id, mkt, lot_id)
                                        else:
                                            if data.startswith('toggle:'):
                                                parts = data.split(':')
                                                mkt = parts[1]
                                                lot_id = parts[2]
                                                return_target = parts[3] if len(parts) > 3 else '0'
                                                new_state = await cls.execute_toggle_status(mkt, lot_id)
                                                if new_state is True:
                                                    await cls._answer_callback(cq_id, tr('🟢 Лот опубликован / активирован!'), show_alert=True)
                                                else:
                                                    if new_state is False:
                                                        await cls._answer_callback(cq_id, tr('⏸️ Лот скрыт / поставлен на паузу!'), show_alert=True)
                                                    else:
                                                        await cls._answer_callback(cq_id, tr('❌ Не удалось изменить статус.'), show_alert=True)
                                                if return_target == 'detail':
                                                    await cls.render_lot_detail(chat_id, message_id, mkt, lot_id)
                                                else:
                                                    page = int(return_target) if return_target.isdigit() else 0
                                                    await cls.render_lots_list(chat_id, message_id, mkt, page)
                                            else:
                                                await cls._answer_callback(cq_id)
    @classmethod
    async def _handle_message(cls, msg: Dict[str, Any]):
        # ***<module>.TelegramBotService._handle_message: Failure: Different control flow
        chat_id = msg.get('chat', {}).get('id')
        user_id = str(msg.get('from', {}).get('id'))
        admin_id = str(settings.TELEGRAM_ADMIN_CHAT_ID or '').strip()
        if not chat_id:
            return
        else:
            if msg.get('from', {}).get('is_bot') or not (msg.get('text') or '').strip():
                return None
            else:
                if not admin_id:
                    chat = msg.get('chat', {})
                    cls.last_seen_chat = {'chat_id': str(chat_id), 'username': chat.get('username') or chat.get('first_name') or ''}
                    await cls._send_message(chat_id, tr('Бот ещё не привязан к панели. Ваш chat id: <code>{chat_id}</code>\nОткройте в панели Настройки → Telegram и нажмите «Определить chat id».', chat_id=chat_id))
                    return
                else:
                    if user_id != admin_id:
                        await cls._send_message(chat_id, tr('⛔ Доступ только для авторизованного администратора.'))
                        return
                    else:
                        text = (msg.get('text') or '').strip()
                        cmd = normalize_command(text)
                        thread_id = msg.get('message_thread_id')
                        if cmd == '/topics':
                            cls._reply_threads[str(chat_id)] = thread_id
                            ok, note = await repair_and_ensure_topics()
                            await cls._send_message(chat_id, ('✅ ' if ok else 'ℹ️ ') + note)
                            return
                        else:
                            info_thread = TelegramNotifier.thread_for(TOPIC_INFO, str(chat_id))
                            if thread_id is None and info_thread:
                                    if not (cls._user_states.get(int(chat_id)) or {}).get('action'):
                                        cls._reply_threads[str(chat_id)] = None
                                        await cls._send_message(chat_id, tr('👉 Панель управления — во вкладке «📊 Общая информация».'))
                                    thread_id = info_thread
                            cls._reply_threads[str(chat_id)] = thread_id
                            if cmd in ['/start', '/menu']:
                                cls._user_states.pop(int(chat_id), None)
                                await cls.render_main_menu(chat_id)
                                return
                            else:
                                if cmd == '/balance':
                                    await cls.render_main_menu(chat_id)
                                    return
                                else:
                                    if cmd in ['/ggsel', '/lots_ggsel']:
                                        msg_id = await cls._send_message(chat_id, tr('Загрузка лотов GGsel...'))
                                        if msg_id:
                                            await cls.render_lots_list(chat_id, msg_id, 'ggsel', 0)
                                        return None
                                    else:
                                        if cmd in ['/funpay', '/lots_funpay']:
                                            msg_id = await cls._send_message(chat_id, tr('Загрузка лотов FunPay...'))
                                            if msg_id:
                                                await cls.render_lots_list(chat_id, msg_id, 'funpay', 0)
                                            return None
                                        else:
                                            state = cls._user_states.get(int(chat_id))
                                            if state and state.get('action') == 'wait_price':
                                                clean_num = re.sub('[^\\d.]', '', text.replace(',', '.'))
                                            else:
                                                await cls.render_main_menu(chat_id)
        try:
            val = float(clean_num)
            if val <= 0:
                raise ValueError('Price must be positive')
        except Exception:
            await cls._send_message(chat_id, tr('❌ Пожалуйста, введите корректную цену цифрами (например: <code>1490</code>):'))
            return
        mkt = state['mkt']
        lot_id = state['lot_id']
        if not await cls.execute_price_change(mkt, lot_id, val):
            await cls._send_message(chat_id, tr('❌ Площадка не приняла цену. Попробуйте ещё раз или откройте карточку лота.'))
            return
        else:
            cls._user_states.pop(int(chat_id), None)
            mkt_name = 'GGsel' if mkt == 'ggsel' else 'FunPay'
            confirm_markup = {'inline_keyboard': [[{'text': tr('📦 Открыть карточку #{lot_id}', lot_id=lot_id), 'callback_data': f'lot:{mkt}:{lot_id}'}], [{'text': tr('◀️ К списку лотов {mkt_name}', mkt_name=mkt_name), 'callback_data': f'lots:{mkt}:0'}], [{'text': tr('🏠 Главное меню'), 'callback_data': 'cmd:menu'}]]}
            await cls._send_message(chat_id, tr('✅ <b>Цена успешно обновлена!</b>\n\nПлощадка: <b>{mkt_name}</b>\nЛот: <b>#{lot_id}</b>\nНовая цена: <code>{val:,.2f} ₽</code>', mkt_name=mkt_name, lot_id=lot_id, val=val), confirm_markup)
    @classmethod
    async def _poll_loop(cls):
        # irreducible cflow, using cdg fallback
        try:
            await telegram_http.post(settings.TELEGRAM_BOT_TOKEN, 'deleteWebhook', {'drop_pending_updates': False}, direct=cls._client)
            logger.info('[TelegramBot] Webhook cleared, starting long-polling task.')
        except Exception as e:
            logger.warning(f'[TelegramBot] Could not clear webhook: {type(e).__name__}')
        logger.info('[TelegramBot] Polling loop running.')
        offset = _load_offset()
        token = settings.TELEGRAM_BOT_TOKEN
        while cls._is_running:
                try:
                    if not cls._client:
                        cls._client = get_shared_client()
                    payload = {'offset': offset, 'timeout': 25, 'allowed_updates': ['message', 'callback_query']}
                    resp = await telegram_http.post(token, 'getUpdates', payload, direct=cls._client, timeout=30.0, retry=False)
                    if resp.status_code == 200:
                        service_health.record_ok('telegram')
                        fresh, next_offset, stale = select_new_updates(resp.json().get('result'), offset)
                        if next_offset != offset:
                            offset = next_offset
                            _save_offset(offset)
                        if stale:
                            logger.warning(f'[TelegramBot] getUpdates returned only already-seen updates (offset={offset}); pausing')
                            await asyncio.sleep(STALE_POLL_PAUSE_S)
                        for update in fresh:
                            if 'callback_query' in update:
                                spawn(cls._handle_callback_query(update['callback_query']), name='telegram-callback')
                            else:
                                if 'message' in update:
                                    spawn(cls._handle_message(update['message']), name='telegram-message')
                    else:
                        if resp.status_code == 409:
                            logger.warning('[TelegramBot] Conflict 409. Deleting webhook again...')
                            await telegram_http.post(token, 'deleteWebhook', {'drop_pending_updates': False}, direct=cls._client)
                            await asyncio.sleep(2)
                        else:
                            logger.warning(f'[TelegramBot] getUpdates returned {resp.status_code}')
                            service_health.record_error('telegram', tr('getUpdates вернул HTTP {status_code}', status_code=resp.status_code))
                            await asyncio.sleep(3)
                except asyncio.CancelledError:
                    return
                except Exception as e:
                    logger.error(f'[TelegramBot] Exception in polling loop: {type(e).__name__}: {mask_secrets(e)}')
                    service_health.record_error('telegram', telegram_http.plain_net_error(e))
                    await asyncio.sleep(5)