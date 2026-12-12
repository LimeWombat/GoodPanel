# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/ggsel_status_reconcile.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import asyncio
import logging
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, FrozenSet, List, Optional, Tuple
from sqlalchemy import select
from app.connectors.ggsel_client import GGselClient
from app.core.background import spawn
from app.core.crypto import decrypt_secret
from app.core.i18n import tr
from app.db.session import async_session_factory
from app.models.cloned_lot import ClonedLot
from app.models.marketplace_account import MarketplaceAccount
from app.services import account_proxy, supplier_modules
from app.services.ggsel_live_offers import all_offers
from app.services.lot_visibility import SELLABLE_STATUSES, offer_id_of
logger = logging.getLogger(__name__)
RECONCILE_INTERVAL_SECONDS = 1800
FIRST_PASS_DELAY_SECONDS = 900
SETTLE_MINUTES = 30
MAX_FIXES = 25
REFUSAL_REPEAT_HOURS = 24
ON_SALE = ('published', 'active')
HIDDEN_STATUS = 'paused'
STOCK_STATUS = 'paused_out_of_stock'
@dataclass
class ReconcileReport:
    checked: int = 0
    db_hidden: List[str] = field(default_factory=list)
    ggsel_paused: List[str] = field(default_factory=list)
    found_db_hidden: List[str] = field(default_factory=list)
    found_ggsel_paused: List[str] = field(default_factory=list)
    failed: List[str] = field(default_factory=list)
    errors: List[str] = field(default_factory=list)
    refused: str = ''
    def as_dict(self) -> Dict[str, Any]:
        return self.__dict__.copy()
def _settled(lot: ClonedLot, now: datetime) -> bool:
    stamp = lot.updated_at
    if stamp is None:
        return True
    else:
        if stamp.tzinfo is None:
            stamp = stamp.replace(tzinfo=timezone.utc)
        return now - stamp >= timedelta(minutes=SETTLE_MINUTES)
def _hidden_status(lot: ClonedLot) -> str:
    return STOCK_STATUS if lot.nova_item_id else HIDDEN_STATUS
def _tag(lot: ClonedLot, oid: str) -> str:
    return f'#{lot.id} {lot.game_name} (GGSel {oid})'
def plan_account(lots: List[ClonedLot], offers: List[Dict[str, Any]], pause_hidden: bool, now: Optional[datetime]=None) -> Dict[str, List[Any]]:
    now = now or datetime.now(timezone.utc)
    live = {str(o.get('id')): o.get('status') for o in offers if o.get('id') is not None}
    by_offer = {}
    for lot in lots:
        by_offer.setdefault(offer_id_of(lot.target_lot_id or ''), []).append(lot)
    db_hide = []
    gg_pause = []
    for oid, rows in by_offer.items():
        state = live.get(oid)
        if state == 'paused':
            db_hide += [r for r in rows if r.status in ON_SALE and _settled(r, now)]
        else:
            if state == 'active' and pause_hidden:
                    if any((r.status in SELLABLE_STATUSES for r in rows)):
                        continue
                    else:
                        if all((_settled(r, now) for r in rows)):
                            gg_pause.append((oid, rows))
    return {'db_hide': db_hide, 'gg_pause': gg_pause}
class GGselStatusReconcile:
    _task: Optional['asyncio.Task[None]'] = None
    last_report: Dict[str, Any] = {}
    _last_refusal: Optional[Tuple[FrozenSet[str], datetime]] = None
    @classmethod
    async def run_once(cls, apply: bool=True, max_fixes: int=MAX_FIXES, notify: bool=True) -> Dict[str, Any]:
        report = ReconcileReport()
        pause_hidden = not supplier_modules.available()
        async with async_session_factory() as db:
            account_ids = (await db.execute(select(MarketplaceAccount.id).where(MarketplaceAccount.marketplace == 'ggsel', MarketplaceAccount.is_active.is_(True)))).scalars().all()
        for acc_id in account_ids:
            async with async_session_factory() as db:
                await cls._account_pass(db, acc_id, pause_hidden, apply, max_fixes, report)
        cls.last_report = report.as_dict()
        logger.info(f'[StatusReconcile] apply={apply} checked={report.checked} db_hidden={len(report.db_hidden)} ggsel_paused={len(report.ggsel_paused)} failed={len(report.failed)} errors={len(report.errors)} refused={bool(report.refused)}')
        if notify and (apply or report.refused) and (not cls._refusal_already_told(report)):
                    await cls._notify(report)
        return cls.last_report
    @classmethod
    async def _account_pass(cls, db: Any, acc_id: int, pause_hidden: bool, apply: bool, max_fixes: int, report: ReconcileReport) -> None:
        acc = await db.get(MarketplaceAccount, acc_id)
        if acc is None or not acc.credentials_encrypted:
            return None
        else:
            name = acc.name
            client = GGselClient(api_key=decrypt_secret(acc.credentials_encrypted), proxy=await account_proxy.proxy_url(db, acc))
            try:
                offers = await all_offers(client)
            except Exception as e:
                logger.warning(f'[StatusReconcile] {name}: offers not read: {e}', exc_info=True)
                report.errors.append(tr('GGSel {name}: список офферов не получен: {e}', name=name, e=e))
                return
            if not offers:
                return
            else:
                lots = list((await db.execute(select(ClonedLot).where(ClonedLot.target_account_id == acc_id, ClonedLot.target_lot_id.like('%-GG%'), ClonedLot.status != 'deleted'))).scalars().all())
                report.checked += len(offers)
                plan = plan_account(lots, offers, pause_hidden)
                gg_pause = [(oid, rows, _tag(rows[0], oid)) for oid, rows in plan['gg_pause']]
                count = len(plan['db_hide']) + len(gg_pause)
                if count > max_fixes:
                    report.found_db_hidden += [_tag(lot, offer_id_of(lot.target_lot_id or '')) for lot in plan['db_hide']]
                    report.found_ggsel_paused += [tag for _, _, tag in gg_pause]
                    report.refused = tr('расхождений {count} — больше {limit} за раз, ничего не меняем: проверьте вручную', count=count, limit=max_fixes)
                    logger.error(f'[StatusReconcile] {name}: {report.refused}')
                    return
                else:
                    await cls._hide_in_db(db, client, plan['db_hide'], apply, report)
                    await cls._pause_on_ggsel(db, client, gg_pause, apply, report)
    @classmethod
    def _refusal_already_told(cls, report: ReconcileReport) -> bool:
        if not report.refused or report.failed or report.errors:
            return False
        else:
            if report.db_hidden or report.ggsel_paused:
                return False
            else:
                seen = frozenset(report.found_db_hidden + report.found_ggsel_paused)
                now = datetime.now(timezone.utc)
                last = cls._last_refusal
                if last and last[0] == seen and (now - last[1] < timedelta(hours=REFUSAL_REPEAT_HOURS)):
                    return True
                else:
                    cls._last_refusal = (seen, now)
                    return False
    @staticmethod
    async def _hide_in_db(db: Any, client: Any, lots: List[ClonedLot], apply: bool, report: ReconcileReport) -> None:
        # irreducible cflow, using cdg fallback
        # ***<module>.GGselStatusReconcile._hide_in_db: Failure: Compilation Error
        todo = [(lot, offer_id_of(lot.target_lot_id or ''), _tag(lot, offer_id_of(lot.target_lot_id or ''))) for lot in lots]
        for lot, oid, tag in todo:
                if not apply:
                    report.db_hidden.append(f'{tag} → {_hidden_status(lot)}')
                    continue
                    offer = await client.get_offer(oid)
                    if offer is None:
                        report.errors.append(tr('{tag}: оффер не прочитан, пропущен', tag=tag))
                            continue
                        await db.refresh(lot, ['status', 'updated_at', 'nova_item_id'])
                        if offer.get('status') != 'paused' or lot.status not in ON_SALE:
                                continue
                                if not _settled(lot, datetime.now(timezone.utc)):
                                    continue
                                    status = _hidden_status(lot)
                                    logger.warning(f'[StatusReconcile] {tag}: «{lot.status}» in the DB, paused on GGSel → «{status}»')
                                    lot.status = status
                                    await db.commit()
                                    report.db_hidden.append(f'{tag} → {status}')
                            except Exception as e:
                                    await db.rollback()
                                    logger.warning(f'[StatusReconcile] {tag} failed: {e}', exc_info=True)
                                    report.errors.append(f'{tag}: {e}')
    @staticmethod
    async def _pause_on_ggsel(db: Any, client: Any, todo: List[Any], apply: bool, report: ReconcileReport) -> None:
        # irreducible cflow, using cdg fallback
        # ***<module>.GGselStatusReconcile._pause_on_ggsel: Failure: Compilation Error
        for oid, rows, tag in todo:
                if not apply:
                    report.ggsel_paused.append(tag)
                    continue
                    offer = await client.get_offer(oid)
                    if offer is None:
                        report.errors.append(tr('{tag}: оффер не прочитан, пропущен', tag=tag))
                            continue
                        if offer.get('status') != 'active':
                            continue
                            now = datetime.now(timezone.utc)
                            for r in rows:
                                await db.refresh(r, ['status', 'updated_at'])
                            if any((r.status in SELLABLE_STATUSES or not _settled(r, now) for r in rows)):
                                continue
                                logger.warning(f'[StatusReconcile] {tag}: hidden in the DB («{rows[0].status}»), active on GGSel → pause')
                                done = await client.toggle_offers([int(oid)], activate=False)
                                reason = done.get(int(oid))
                                if reason == '':
                                    report.ggsel_paused.append(tag)
                                else:
                                    report.failed.append(f'{tag}: {reason}')
                            except Exception as e:
                                    await db.rollback()
                                    logger.warning(f'[StatusReconcile] {tag} failed: {e}', exc_info=True)
                                    report.errors.append(f'{tag}: {e}')
                                        pass
    @classmethod
    async def _notify(cls, report: ReconcileReport) -> None:
        if not report.db_hidden and (not report.ggsel_paused) and (not report.failed) and (not report.refused):
            return
        else:
            from app.services.telegram_notifier import TelegramNotifier
            lines = [tr('🔁 <b>Статусы GGSel ↔ панель</b>')]
            if report.refused:
                lines.append(f'⚠️ {report.refused}')
            for title, items in [(tr('Скрыты на GGSel, в панели были «в продаже»: с поставщиком — «нет в наличии», вернутся сами, когда товар появится и цена пройдёт проверку; без поставщика — «скрыт», вернуть можно в «Лотах»'), report.db_hidden), (tr('Скрыты в панели, но продавались на GGSel — выключены'), report.ggsel_paused), (tr('Скрыты на GGSel, в панели «в продаже» — найдено, не изменено'), report.found_db_hidden), (tr('Скрыты в панели, но продаются на GGSel — найдено, не изменено'), report.found_ggsel_paused), (tr('GGSel не выключил'), report.failed), (tr('Ошибки'), report.errors)]:
                if items:
                    lines.append(f'\n{title}: {len(items)}')
                    lines += [f'• {x}' for x in items[:15]]
            try:
                await TelegramNotifier.send_message('\n'.join(lines))
            except Exception as e:
                logger.warning(f'[StatusReconcile] Telegram alert failed: {e}', exc_info=True)
    @classmethod
    async def _loop(cls) -> None:
        # irreducible cflow, using cdg fallback
        # ***<module>.GGselStatusReconcile._loop: Failure: Compilation Error
        await asyncio.sleep(FIRST_PASS_DELAY_SECONDS)
            try:
                await cls.run_once()
            except Exception as e:
                logger.error(f'[StatusReconcile] Pass failed: {e}', exc_info=True)
                await asyncio.sleep(RECONCILE_INTERVAL_SECONDS)
    @classmethod
    async def start(cls) -> None:
        if cls._task is None or cls._task.done():
            cls._task = spawn(cls._loop(), name='ggsel_status_reconcile')
    @classmethod
    async def stop(cls) -> None:
        # ***<module>.GGselStatusReconcile.stop: Failure: Different control flow
        if cls._task and (not cls._task.done()):
            cls._task.cancel()
            try:
                await cls._task
            except asyncio.CancelledError:
                cls._task = None
            except Exception as e:
                logger.warning(f'[StatusReconcile] Stopped with an error: {e}', exc_info=True)
                return
            cls._task = None