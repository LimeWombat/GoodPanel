# Decompiled with PyLingual (https://pylingual.io)
# Internal filename: 'app/services/browser/base_scenario.py'
# Bytecode version: 3.12.0rc2 (3531)
# Source timestamp: 1970-01-01 00:00:00 UTC (0)

from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field
class StepLog(BaseModel):
    step_name: str
    status: str
    message: Optional[str] = None
    timestamp: float = Field(default_factory=lambda: 0.0)
class ScenarioResult(BaseModel):
    success: bool
    scenario_name: str
    data: Optional[Dict[str, Any]] = None
    error: Optional[str] = None
    screenshot_path: Optional[str] = None
    steps: List[StepLog] = Field(default_factory=list)
class BaseScenario(ABC):
    name: str = 'base_scenario'
    description: str = 'Base automation scenario'
    @abstractmethod
    def execute_sync(self, context: Any, page: Any, params: Optional[Dict[str, Any]]=None) -> ScenarioResult:
        return