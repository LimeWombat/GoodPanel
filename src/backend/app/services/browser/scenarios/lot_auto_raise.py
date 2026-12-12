# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/browser/scenarios/lot_auto_raise.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import logging
import time
from typing import Any, Dict, Optional
from app.services.browser.base_scenario import BaseScenario, ScenarioResult, StepLog
logger = logging.getLogger(__name__)
class FunPayAutoRaiseScenario(BaseScenario):
    name = 'funpay_auto_raise'
    description = 'Autonomous browser scenario to raise FunPay lots'
    def execute_sync(self, context: Any, page: Any, params: Optional[Dict[str, Any]]=None) -> ScenarioResult:
        steps = []
        try:
            steps.append(StepLog(step_name='open_lots', status='started', message='Opening FunPay lots page'))
            page.goto('https://funpay.com/lots/raise', wait_until='domcontentloaded', timeout=20000)
            steps[(-1)].status = 'completed'
            steps.append(StepLog(step_name='click_raise', status='started', message='Checking raise lots buttons'))
            raise_btn = page.locator('button.js-lot-raise, button:has-text(\'Поднять лоты\')')
            raised_count = 0
            if raise_btn.count() > 0:
                for i in range(raise_btn.count()):
                    try:
                        btn = raise_btn.nth(i)
                        if btn.is_enabled():
                            btn.click()
                            raised_count += 1
                            time.sleep(0.5)
                    except Exception:
                        pass
                    else:
                        pass
            steps[(-1)].status = 'completed'
            return ScenarioResult(success=True, scenario_name=self.name, data={'raised_categories_count': raised_count}, steps=steps)
        except Exception as e:
            logger.error(f'FunPay auto-raise failed: {e}')
            return ScenarioResult(success=False, scenario_name=self.name, error=str(e), steps=steps)