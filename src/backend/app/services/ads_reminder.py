# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/ads_reminder.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import asyncio
import logging
from datetime import datetime, timedelta, timezone
from typing import Any, List, Optional
from sqlalchemy import select
from app.core.background import spawn
from app.core.config import settings
from app.core.env_file import persist_env_var
from app.core.i18n import tr
from app.db.session import async_session_factory
from app.models.ads import AdsPurchase
from app.models.marketplace_account import MarketplaceAccount
from app.services import notification_prefs
logger = logging.getLogger(__name__)
MSK = timezone(timedelta(hours=3))
CHECK_EVERY_SECONDS = 60
def now_msk() -> datetime:
    return datetime.now(MSK)
async def open_items() -> List[str]:
    # irreducible cflow, using cdg fallback
    # ***<module>.open_items: Failure: Compilation Error
    tomorrow = (now_msk() + timedelta(days=1)).date()
    async with async_session_factory() as db:
        marketplaces = set((await db.execute(select(MarketplaceAccount.marketplace).where(MarketplaceAccount.is_active == True, MarketplaceAccount.marketplace.in_(('ggsel', 'digiseller'))))).scalars().all())
        bought = False
        if 'ggsel' in marketplaces:
            bought = bool((await db.execute(select(AdsPurchase.id).where(AdsPurchase.status == 'ok', AdsPurchase.date_from <= tomorrow, AdsPurchase.date_to >= tomorrow).limit(1))).first())
                out = []
                if 'ggsel' in marketplaces and (not bought):
                        out.append('GGSel')
                if 'digiseller' in marketplaces:
                    out.append('Plati')
                return out
def text_for(items: List[str]) -> str:
    where = tr(' и ').join(items)
    extra = tr(' В панели: «Рынок» → «Реклама GGSel».') if 'GGSel' in items else ''
    return tr('📢 <b>Реклама на завтра</b>\nСтавки на {where} принимаются до 00:00 МСК — после этого место на завтра займут другие.{extra}\n<i>Время напоминания меняется в Настройки → Уведомления.</i>', where=where, extra=extra)
async def run_once(force: bool=False) -> Optional[bool]:
    now = now_msk()
    today = now.strftime('%Y-%m-%d')
    if not force:
        if not notification_prefs.enabled('ads_reminder'):
            return
        else:
            if str(settings.ADS_REMINDER_LAST or '') == today:
                return
            else:
                hh, mm = notification_prefs.ads_time().split(':')
                if (now.hour, now.minute) < (int(hh), int(mm)):
                    return
    items = await open_items()
    if not items:
        if not force:
            settings.ADS_REMINDER_LAST = today
            persist_env_var('ADS_REMINDER_LAST', today)
        return None
    else:
        from app.services.telegram_notifier import TelegramNotifier
        ok = await TelegramNotifier.send_message(text_for(items), kind='ads_reminder')
        if ok and (not force):
                settings.ADS_REMINDER_LAST = today
                persist_env_var('ADS_REMINDER_LAST', today)
        return ok
class AdsReminder:
    _task: Optional[Any] = None
    @classmethod
    async def _loop(cls) -> None:
        # irreducible cflow, using cdg fallback
        # ***<module>.AdsReminder._loop: Failure: Compilation Error
        await asyncio.sleep(90)
            try:
                await run_once()
            except Exception as e:
                logger.warning(f'[AdsReminder] {e}')
                await asyncio.sleep(CHECK_EVERY_SECONDS)
    @classmethod
    async def start(cls) -> None:
        if cls._task is None or cls._task.done():
            cls._task = spawn(cls._loop(), name='ads_reminder')
    @classmethod
    async def stop(cls) -> None:
        if cls._task is not None and (not cls._task.done()):
                cls._task.cancel()
        cls._task = None