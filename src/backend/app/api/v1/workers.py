# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/api/v1/workers.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import logging
from typing import Any, Dict, Optional
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from app.core.i18n import tr
from app.services.browser.headless_worker import HeadlessWorkerPool
from app.services.browser.scenarios.lot_auto_raise import FunPayAutoRaiseScenario
from app.services.browser.scenarios.subscription_checkout import SubscriptionCheckoutScenario
router = APIRouter(prefix='/workers', tags=['workers'])
logger = logging.getLogger(__name__)
class ScenarioExecutionRequest(BaseModel):
    account_id: int
    scenario_type: str
    params: Optional[Dict[str, Any]] = None
@router.get('/status')
async def get_workers_status():
    return {'status': 'ok', 'workers': HeadlessWorkerPool.get_all_workers_status()}
@router.post('/{account_id}/start')
async def start_worker(account_id: int, proxy: Optional[str]=None):
    worker = HeadlessWorkerPool.get_or_create_worker(account_id=account_id, proxy=proxy)
    worker.is_active = True
    return {'status': 'ok', 'message': tr('Фоновый воркер #{account_id} успешно запущен в 24/7 режиме.', account_id=account_id)}
@router.post('/{account_id}/stop')
async def stop_worker(account_id: int):
    stopped = HeadlessWorkerPool.stop_worker(account_id=account_id)
    if not stopped:
        raise HTTPException(status_code=404, detail=tr('Фоновая задача не найдена или уже остановлена.'))
    else:
        return {'status': 'ok', 'message': tr('Фоновый воркер #{account_id} остановлен.', account_id=account_id)}
@router.post('/execute-scenario')
async def execute_scenario(req: ScenarioExecutionRequest):
    worker = HeadlessWorkerPool.get_or_create_worker(account_id=req.account_id)
    if req.scenario_type == 'subscription_checkout':
        scenario = SubscriptionCheckoutScenario()
    else:
        if req.scenario_type == 'funpay_auto_raise':
            scenario = FunPayAutoRaiseScenario()
        else:
            raise HTTPException(status_code=400, detail=tr('Неизвестный тип сценария: {scenario_type}', scenario_type=req.scenario_type))
    result = await worker.execute_scenario(scenario, req.params)
    return {'status': 'ok' if result.success else 'error', 'result': result.model_dump()}