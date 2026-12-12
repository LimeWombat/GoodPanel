# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/browser/scenarios/subscription_checkout.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

import logging
import time
from typing import Any, Dict, Optional
from app.services.browser.base_scenario import BaseScenario, ScenarioResult, StepLog
logger = logging.getLogger(__name__)
class SubscriptionCheckoutScenario(BaseScenario):
    name = 'subscription_checkout'
    description = 'Automated multi-step subscription purchase and card payment workflow'
    def execute_sync(self, context: Any, page: Any, params: Optional[Dict[str, Any]]=None) -> ScenarioResult:
        params = params or {}
        service_url = params.get('target_url', 'https://example.com/checkout')
        plan_id = params.get('plan_id', 'pro_monthly')
        promo_code = params.get('promo_code')
        card_number = params.get('card_number')
        card_exp = params.get('card_exp')
        card_cvv = params.get('card_cvv')
        steps = []
        try:
            steps.append(StepLog(step_name='navigate_checkout', status='started', message=f'Opening {service_url}'))
            page.goto(service_url, wait_until='domcontentloaded', timeout=30000)
            steps[(-1)].status = 'completed'
            steps.append(StepLog(step_name='select_plan', status='started', message=f'Selecting plan {plan_id}'))
            plan_selector = f'[data-plan=\'{plan_id}\'], input[value=\'{plan_id}\'], button:has-text(\'{plan_id}\')'
            if page.locator(plan_selector).count() > 0:
                page.locator(plan_selector).first.click()
            steps[(-1)].status = 'completed'
            if promo_code:
                steps.append(StepLog(step_name='apply_promo', status='started', message=f'Applying promo {promo_code}'))
                promo_input = page.locator('input[name*=\'promo\'], input[name*=\'coupon\'], #coupon_code')
                if promo_input.count() > 0:
                    promo_input.first.fill(promo_code)
                    apply_btn = page.locator('button:has-text(\'Применить\'), button:has-text(\'Apply\')')
                    if apply_btn.count() > 0:
                        apply_btn.first.click()
                        time.sleep(1.0)
                steps[(-1)].status = 'completed'
            if card_number:
                steps.append(StepLog(step_name='fill_card', status='started', message='Filling card details'))
                if page.locator('input[name*=\'card\'], input[name*=\'number\']').count() > 0:
                    page.locator('input[name*=\'card\'], input[name*=\'number\']').first.fill(card_number)
                if card_exp and page.locator('input[name*=\'exp\'], input[name*=\'date\']').count() > 0:
                        page.locator('input[name*=\'exp\'], input[name*=\'date\']').first.fill(card_exp)
                if card_cvv and page.locator('input[name*=\'cvv\'], input[name*=\'cvc\']').count() > 0:
                        page.locator('input[name*=\'cvv\'], input[name*=\'cvc\']').first.fill(card_cvv)
                steps[(-1)].status = 'completed'
            steps.append(StepLog(step_name='submit_payment', status='started', message='Submitting order'))
            submit_btn = page.locator('button[type=\'submit\'], button:has-text(\'Оплатить\'), button:has-text(\'Pay\')')
            if submit_btn.count() > 0 and params.get('auto_submit', False):
                    submit_btn.first.click()
                    time.sleep(2.0)
            steps[(-1)].status = 'completed'
            return ScenarioResult(success=True, scenario_name=self.name, data={'service_url': service_url, 'plan_id': plan_id, 'promo_applied': bool(promo_code), 'status': 'ready_or_completed'}, steps=steps)
        except Exception as e:
            logger.error(f'Subscription checkout scenario failed: {e}')
            screenshot_file = f'error_{int(time.time())}.png'
            try:
                page.screenshot(path=screenshot_file)
            except Exception:
                screenshot_file = None
            else:
                pass
            return ScenarioResult(success=False, scenario_name=self.name, error=str(e), screenshot_path=screenshot_file, steps=steps)