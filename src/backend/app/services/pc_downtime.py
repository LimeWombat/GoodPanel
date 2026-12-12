# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/pc_downtime.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import asyncio
import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional
from sqlalchemy import select
from app.core.background import spawn
from app.core.config import settings
from app.core.i18n import tr
from app.db.session import async_session_factory
from app.models.order import Order, OrderStatus
logger = logging.getLogger(__name__)
EVENT = 'downtime.json'
REPORT = 'downtime-report.json'
POLL_S = 30.0
SETTLE_TIMEOUT_S = 900.0
SLACK_S = 300
MAX_LISTED = 50
DONE = (OrderStatus.DELIVERED.value, OrderStatus.COMPLETED.value, OrderStatus.SUPPLIER_PROCESSING.value)
SKIPPED = (OrderStatus.REFUNDED.value, OrderStatus.FAILED.value)
def _home() -> Optional[Path]:
    home = (settings.PANEL_HOME or '').strip()
    return Path(home) if home else None
def _read(path: Path) -> Optional[Dict[str, Any]]:
    try:
        data = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None
def _write(path: Path, data: Dict[str, Any]) -> None:
    tmp = path.with_name(path.name + '.tmp')
    tmp.write_text(json.dumps(data, ensure_ascii=False), encoding='utf-8')
    tmp.replace(path)
def _time(value: Any) -> Optional[datetime]:
    try:
        when = datetime.fromisoformat(str(value))
    except ValueError:
        return None
    if when.tzinfo:
        return when
    else:
        return when.replace(tzinfo=timezone.utc)
def duration_text(seconds: float) -> str:
    minutes = max(int(seconds // 60), 1)
    hours, minutes = divmod(minutes, 60)
    if hours >= 48:
        return tr('{days} дн. {hours} ч', days=hours // 24, hours=hours % 24)
    else:
        if hours:
            if minutes:
                return tr('{hours} ч {minutes} мин', hours=hours, minutes=minutes)
            else:
                return tr('{hours} ч', hours=hours)
        else:
            return tr('{minutes} мин', minutes=minutes)
def _clock(value: Any) -> str:
    when = _time(value)
    return when.astimezone().strftime('%d.%m %H:%M') if when else ''
async def build_report(event: Dict[str, Any]) -> Dict[str, Any]:
    start, end = (_time(event.get('from')), _time(event.get('to')))
    orders = []
    counts = {'total': 0, 'delivered': 0, 'manual': 0, 'waiting': 0}
    if start and end:
            lo = datetime.fromtimestamp(start.timestamp() - SLACK_S, tz=timezone.utc)
            hi = datetime.fromtimestamp(end.timestamp() + SLACK_S, tz=timezone.utc)
            async with async_session_factory() as db:
                rows = (await db.execute(select(Order).where(Order.created_at >= lo, Order.created_at <= hi).order_by(Order.created_at))).scalars().all()
            for o in rows:
                if o.status in SKIPPED:
                    continue
                else:
                    counts['total'] += 1
                    if o.status in DONE or o.delivery_payload_delivered:
                        counts['delivered'] += 1
                        state = 'delivered'
                    else:
                        if o.requires_manual or o.status == OrderStatus.REQUIRES_MANUAL.value:
                            counts['manual'] += 1
                            state = 'manual'
                        else:
                            counts['waiting'] += 1
                            state = 'waiting'
                    if len(orders) < MAX_LISTED:
                        orders.append({'id': o.id, 'order': o.external_order_id, 'marketplace': o.marketplace, 'state': state})
    return {**counts, 'orders': orders}
def describe(report: Dict[str, Any]) -> str:
    kind = {'sleep': tr('ПК спал'), 'off': tr('Sellerist был закрыт')}.get(str(report.get('kind')), tr('ПК был выключен'))
    if report.get('kind') == 'off' and (not report.get('clean_exit')):
            kind = tr('ПК был выключен')
    head = tr('{kind} {duration} (с {start} до {end}).', kind=kind, duration=duration_text(report.get('seconds') or 0), start=_clock(report.get('from')), end=_clock(report.get('to')))
    if report.get('state') != 'done':
        return tr('{head} Проверяю, не было ли заказов за это время…', head=head)
    else:
        total = int(report.get('total') or 0)
        if not total:
            return tr('{head} Заказов за это время не пришло.', head=head)
        else:
            parts = []
            if report.get('delivered'):
                parts.append(tr('выдано {delivered}', delivered=report['delivered']))
            if report.get('manual'):
                parts.append(tr('ждёт ручной выдачи {manual}', manual=report['manual']))
            if report.get('waiting'):
                parts.append(tr('в работе {waiting}', waiting=report['waiting']))
            tail = tr(' Откройте «Заказы»: заказы, оплаченные больше 30 минут назад, панель сама не выдаёт.') if report.get('manual') else ''
            return tr('{head} За это время оплачено заказов: {total} — {parts}.{tail}', head=head, total=total, parts=', '.join(parts), tail=tail)
def banner() -> Optional[Dict[str, Any]]:
    home = _home()
    report = _read(home / REPORT) if home else None
    if not report or not report.get('id'):
        return None
    else:
        return {'id': 1, 'text': describe(report), 'level': 'warning' if report.get('manual') else 'info', 'link': '/orders', 'ends_at': None, 'updated_at': f"{report['id']}:{report.get('state')}"}
class PcDowntime:
    # ***<module>.PcDowntime: Failure: Different bytecode
    def check_once(self, settle_timeout_s: float, poll_s: float) -> None:
        # ***<module>.PcDowntime.__init__, None: Failure: Missing bytecode
        self._task = None
        # ***<module>.PcDowntime.start, None: Failure: Missing bytecode
        if settings.EDITION != 'windows' or _home() is None or (self._task and (not self._task.done())):
            return None
        else:
            self._task = spawn(self._loop(), name='pc-downtime')
        # ***<module>.PcDowntime.stop, None: Failure: Compilation Error
        task, self._task = (self._task, None)
        if task:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
        # irreducible cflow, using cdg fallback
        # ***<module>.PcDowntime._loop, None: Failure: Compilation Error
        if False:
            try:
                await self.check_once()
            except asyncio.CancelledError:
                raise
            except Exception:
                logger.exception('[PcDowntime] a turn failed')
                await asyncio.sleep(POLL_S)
        # ***<module>.PcDowntime.check_once: Failure: Compilation Error
        home = _home()
        event = _read(home / EVENT) if home else None
        if home is None or not event or (not event.get('id')):
            return None
        else:
            seen = _read(home / REPORT)
            if seen and seen.get('id') == event['id'] and (seen.get('state') == 'done'):
                return
            else:
                from app.services.order_sync_watcher import OrderSyncWatcher
                if not OrderSyncWatcher._running:
                    return
                else:
                    seconds = float(event.get('seconds') or 0)
                    report = {**event, 'state': 'running', 'started_at': datetime.now(timezone.utc).isoformat()}
                    _write(home / REPORT, report)
                    accounts = await OrderSyncWatcher.catch_up(seconds / 3600)
                    logger.info(f'[PcDowntime] {describe_short(event)}: the next order passes of {accounts} account(s) reach back over it')
                    waited = 0.0
                    while OrderSyncWatcher.catch_up_pending() and waited < settle_timeout_s:
                            await asyncio.sleep(poll_s)
                            waited += poll_s
                    report = {**report, **await build_report(event), 'state': 'done', 'finished_at': datetime.now(timezone.utc).isoformat()}
                    _write(home / REPORT, report)
                    logger.info(f'[PcDowntime] {describe(report)}')
                    return report
def describe_short(event: Dict[str, Any]) -> str:
    return f"stretch of {duration_text(float(event.get('seconds') or 0))} ({event.get('kind')})"
pc_downtime = PcDowntime()