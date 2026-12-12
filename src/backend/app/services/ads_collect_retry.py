# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/ads_collect_retry.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import logging
from datetime import date, datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple
import httpx
from sqlalchemy import and_, delete, func, not_, select
from app.core import service_health
from app.core.i18n import tr
from app.db.session import async_session_factory
from app.models.ads import AdsBidDay, AdsCollectRun
logger = logging.getLogger(__name__)
GAVE_UP_RETRY_SECONDS = 7200
RUNS_KEPT_DAYS = 14
Final = List[Tuple[str, str, int]]
async def prune_old(now: Optional[datetime]=None) -> int:
    from app.services.ads_stats_collector import HISTORY_DAYS, msk_now
    today = msk_now(now).date()
    async with async_session_factory() as db:
        res = await db.execute(delete(AdsBidDay).where(AdsBidDay.ad_date < today - timedelta(days=HISTORY_DAYS)))
        kept = and_(AdsCollectRun.kind == 'final', AdsCollectRun.status.in_(('ok', 'partial')))
        await db.execute(delete(AdsCollectRun).where(AdsCollectRun.ad_date < today - timedelta(days=RUNS_KEPT_DAYS), not_(kept)))
        await db.commit()
    return int(getattr(res, 'rowcount', 0) or 0)
async def finish_run(db: Any, run: AdsCollectRun) -> None:
    run.finished_at = datetime.now(timezone.utc)
    db.add(run)
    try:
        await db.commit()
    except Exception:
        if run.status in ['ok', 'partial']:
            raise
        else:
            logger.warning(f'[AdsStatsCollector] {run.ad_date}: cannot save the {run.status} run', exc_info=True)
def error_text(e: BaseException) -> str:
    return service_health.mask_secrets(e) or type(e).__name__
def _utc(value: datetime) -> datetime:
    if value.tzinfo:
        return value
    else:
        return value.replace(tzinfo=timezone.utc)
async def gave_up_dates(done: Dict[date, bool], attempts: Dict[date, int], now: Optional[datetime]=None) -> List[date]:
    # irreducible cflow, using cdg fallback
    # ***<module>.gave_up_dates: Failure: Compilation Error
    from app.services.ads_stats_collector import MAX_ATTEMPTS_PER_DATE, window_dates
    dates = [d for d in window_dates(now) if not done.get(d) and attempts.get(d, 0) >= MAX_ATTEMPTS_PER_DATE]
    if not dates:
        return []
    else:
        async with async_session_factory() as db:
            pass
        rows = await db.execute(select(AdsCollectRun.ad_date, func.max(AdsCollectRun.started_at)).where(AdsCollectRun.kind == 'final', AdsCollectRun.ad_date.in_(dates)).group_by(AdsCollectRun.ad_date))
        last = {d: _utc(t) for d, t in rows.all() if t is not None}
                edge = (now or datetime.now(timezone.utc)) - timedelta(seconds=GAVE_UP_RETRY_SECONDS)
                return [d for d in dates if d not in last or last[d] <= edge]
async def run_final_dates(collector: Any, client: Any, dates: List[date]) -> List[Tuple[str, str, int]]:
    from app.connectors.ggsel_client import GGselAdsAuthError, GGselAdsForbidden, GGselAdsRateLimited
    out = []
    from app.services.ads_shared_import import demote_shared_categories_once, drop_shared
    from app.services.ads_stats_collector import SERVICE_ID
    if dates:
        await demote_shared_categories_once()
    for d in dates:
        service_health.heartbeat(SERVICE_ID)
        try:
            await drop_shared(d)
            run = await collector.run_final(client, d)
        except (GGselAdsAuthError, GGselAdsForbidden, GGselAdsRateLimited, httpx.TransportError):
            raise
        except Exception as e:
            logger.warning(f'[AdsStatsCollector] {d} pass failed, next date goes on: {error_text(e)[:300]}', exc_info=True)
            out.append((d.isoformat(), 'error', 0))
            pass
        else:
            out.append((d.isoformat(), run.status, run.rows))
    return out
def tick_note(final: List[Tuple[str, str, int]]) -> str:
    failed = [d for d, status, _ in final if status == 'error']
    collected = len(final) - len(failed)
    notes = [tr('Собрано дней: {count}', count=collected)] if collected else []
    if failed:
        notes.append(tr('Не собраны: {dates}', dates=', '.join(failed)))
    return '. '.join(notes) or tr('Данные актуальны')
def final_delay(final: List[Tuple[str, str, int]], normal: float, on_error: float) -> float:
    if any((status == 'error' for _, status, _ in final)):
        return on_error
    else:
        return normal
def report_tick(collector: Any, final: Optional[Final], service_id: str) -> None:
    if final is None:
        final = collector._last_final
    collector._last_final = final
    failed = [d for d, status, _ in final if status == 'error']
    if failed and len(failed) == len(final):
        collector._last_error = tr('Не собраны: {dates}', dates=', '.join(failed))
        service_health.record_error(service_id, tr('Реклама GGsel: {message}', message=collector._last_error))
        return
    else:
        collector._last_error = collector._search_note
        note = tick_note(final)
        if collector._search_note:
            note += f'. {collector._search_note}'
        service_health.record_ok(service_id, note=note)