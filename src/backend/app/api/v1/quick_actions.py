# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/api/v1/quick_actions.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from typing import Any, Dict, Optional
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from app.core.i18n import tr
from app.db.session import async_session_factory
from app.services import quick_actions as qa
from app.services import quick_jobs, supplier_modules
router = APIRouter(tags=['quick-actions'])
def _kinds() -> dict[str, str]:
    kinds = {'hide_category': tr('Скрыть категорию'), 'restore_category': tr('Вернуть категорию'), 'reprice': tr('Пересчитать цены'), 'check': tr('Проверить лоты'), 'restore_loss': tr('Вернуть лоты «убыток»')}
    if supplier_modules.available():
        kinds['sync_variants'] = tr('Синхронизировать варианты')
    return kinds
NEEDS_CATEGORY = ('hide_category', 'restore_category')
class QuickActionIn(BaseModel):
    category: Optional[str] = None
    dry_run: bool = True
    preview_job_id: Optional[str] = None
@router.get('/marketplaces/quick-actions/meta')
async def quick_actions_meta() -> Dict[str, Any]:
    return {'kinds': _kinds(), 'categories': qa.category_labels()}
@router.post('/marketplaces/accounts/{account_id}/quick/{kind}')
async def start_quick_action(account_id: int, kind: str, body: QuickActionIn) -> Dict[str, Any]:
    if kind not in _kinds():
        raise HTTPException(status_code=404, detail=tr('Неизвестное быстрое действие'))
    else:
        category = body.category if body.category and body.category != 'all' else None
        if kind in NEEDS_CATEGORY and category not in qa.CATEGORY_LABELS:
            raise HTTPException(status_code=422, detail=tr('Выберите категорию'))
        else:
            if category is not None and category not in qa.CATEGORY_LABELS:
                raise HTTPException(status_code=422, detail=tr('Неизвестная категория'))
            else:
                if kind in ['check', 'restore_loss']:
                    category = None if kind == 'check' else category
                async with async_session_factory() as db:
                    try:
                        await qa.load_ggsel(db, account_id)
                    except LookupError as e:
                        raise HTTPException(status_code=404, detail=str(e)) from e
                    except ValueError as e:
                        raise HTTPException(status_code=400, detail=str(e)) from e
                if not body.dry_run and (not quick_jobs.valid_preview(body.preview_job_id, account_id, kind, category)):
                    raise HTTPException(status_code=409, detail=tr('Сначала запустите «только посмотреть» с теми же настройками и подтвердите его результат (не старше 30 минут).'))
                else:
                    busy = quick_jobs.running_for(account_id)
                    if busy:
                        raise HTTPException(status_code=409, detail=tr('Уже идёт «{v1}», дождитесь окончания.', v1=_kinds().get(busy.kind, busy.kind)))
                    else:
                        apply = not body.dry_run
                        async def work(progress: quick_jobs.Progress) -> Dict[str, Any]:
                            # irreducible cflow, using cdg fallback
                            # ***<module>.start_quick_action.work: Failure: Different control flow
                            async with async_session_factory() as db:
                                if kind == 'hide_category':
                                    return await qa.hide_category(db, account_id, category or '', apply, progress)
                                    if kind == 'restore_category':
                                        return await qa.restore_lots(db, account_id, category, qa.RESTORE_STATUSES, apply, progress, tr('Вернуть «{v1}»', v1=qa.category_labels()[category or '']))
                                        if kind == 'restore_loss':
                                            return await qa.restore_lots(db, account_id, category, qa.LOSS_STATUSES, apply, progress, tr('Вернуть лоты «убыток»'))
                                            if kind == 'sync_variants':
                                                return await qa.sync_variants_now(db, account_id, category, apply, progress)
                                                if kind == 'reprice':
                                                    return await qa.reprice_now(db, account_id, category, apply, progress)
                                                    return await qa.check_now(db, account_id, apply, progress)
                        job = quick_jobs.start(account_id, kind, category, body.dry_run, work)
                        return job.as_dict()
@router.get('/marketplaces/quick-jobs/{job_id}')
async def quick_job_status(job_id: str) -> Dict[str, Any]:
    job = quick_jobs.get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail=tr('Задача не найдена (после перезапуска сервера список сбрасывается)'))
    else:
        return job.as_dict()